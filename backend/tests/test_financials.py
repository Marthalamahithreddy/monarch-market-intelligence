from datetime import date, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest
from edgar.entity.models import FinancialFact

from app import financials as fin


def fact(tag, value, end, filed, start=None, form="10-K", accession="0000000001-20-000001", **extra):
    return FinancialFact(
        concept=f"us-gaap:{tag}",
        taxonomy="us-gaap",
        label=tag,
        value=value,
        numeric_value=value,
        unit="USD",
        period_start=start,
        period_end=end,
        period_type="duration" if start else "instant",
        filing_date=filed,
        form_type=form,
        accession=accession,
        **extra,
    )


def year(tag, value, y, filed=None, **kw):
    return fact(tag, value, date(y, 12, 31), filed or date(y + 1, 2, 1), start=date(y, 1, 1), **kw)


NO_SPLITS = pd.Series(dtype=float)


def test_restated_figure_wins_but_first_publication_date_is_kept():
    facts = [
        year("NetIncomeLoss", 100, 2020, accession="0000000001-21-000001"),
        year("NetIncomeLoss", 90, 2020, filed=date(2022, 2, 1), accession="0000000001-22-000009"),
    ]
    (row,) = fin.annual_from_facts(facts, 42, NO_SPLITS)
    assert row["net_income"] == 90
    assert row["filed"] == "2021-02-01"
    assert row["sources"]["net_income"] == (
        "https://www.sec.gov/Archives/edgar/data/42/000000000122000009/0000000001-22-000009-index.htm"
    )


def test_revenue_survives_a_change_of_tag():
    facts = [
        year("SalesRevenueNet", 50, 2016),
        year("RevenueFromContractWithCustomerExcludingAssessedTax", 60, 2017),
    ]
    assert [r["revenue"] for r in fin.annual_from_facts(facts, 1, NO_SPLITS)] == [50, 60]


def test_profit_is_found_under_its_third_name():
    # Booking Holdings uses no other. Where there is a profit before dividends on preferred shares, that one counts.
    facts = [
        year("NetIncomeLossAvailableToCommonStockholdersBasic", 90, 2020),
        year("NetIncomeLoss", 100, 2021),
        year("NetIncomeLossAvailableToCommonStockholdersBasic", 95, 2021),
    ]
    assert [r["net_income"] for r in fin.annual_from_facts(facts, 1, NO_SPLITS)] == [90, 100]


def test_quarters_segments_and_other_forms_are_ignored():
    facts = [
        year("NetIncomeLoss", 100, 2020),
        fact("NetIncomeLoss", 25, date(2020, 12, 31), date(2021, 3, 1), start=date(2020, 10, 1)),
        year("NetIncomeLoss", 7, 2020, filed=date(2021, 4, 1), dimensions={"segment": "x"}),
        year("NetIncomeLoss", 8, 2020, filed=date(2021, 4, 1), form="8-K"),
    ]
    (row,) = fin.annual_from_facts(facts, 1, NO_SPLITS)
    assert row["net_income"] == 100


def test_only_splits_after_the_filing_are_applied():
    splits = pd.Series([4.0, 10.0], index=pd.to_datetime(["2020-06-01", "2024-06-10"]).tz_localize("America/New_York"))
    facts = [
        year("NetIncomeLoss", 1, 2020),
        year("WeightedAverageNumberOfDilutedSharesOutstanding", 1_000_000, 2020),
        year("EarningsPerShareDiluted", 5.0, 2020),
    ]
    (row,) = fin.annual_from_facts(facts, 1, splits)
    assert row["shares"] == 10_000_000
    assert row["eps"] == 0.5


def balance(**tags):
    end, filed = date(2020, 12, 31), date(2021, 2, 1)
    facts = [year("NetIncomeLoss", 1, 2020), *(fact(t, v, end, filed) for t, v in tags.items())]
    return fin.annual_from_facts(facts, 1, NO_SPLITS)[0]


def test_debt_includes_short_term_borrowing():
    assert balance(LongTermDebt=78, LongTermDebtNoncurrent=68, LongTermDebtCurrent=10, CommercialPaper=2)["debt"] == 80
    # DebtCurrent already covers commercial paper, so it must not be added twice.
    assert balance(LongTermDebtNoncurrent=68, DebtCurrent=12, CommercialPaper=2)["debt"] == 80


def test_equity_that_does_not_balance_gives_way_to_an_earlier_report():
    """HCA's debts are larger than what it owns. A later report lost the minus sign."""
    end = date(2020, 12, 31)
    facts = [
        year("NetIncomeLoss", 1, 2020),
        fact("Assets", 24, end, date(2022, 2, 1)),
        fact("Liabilities", 36, end, date(2022, 2, 1)),
        fact("StockholdersEquity", -12, end, date(2021, 2, 1)),
        fact("StockholdersEquity", 12, end, date(2022, 2, 1)),
    ]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["equity"] == -12
    # Without a figure that fits, the newest one stays.
    assert fin.annual_from_facts(facts[:3] + facts[4:], 1, NO_SPLITS)[0]["equity"] == 12


def test_a_zero_for_one_kind_of_equipment_is_not_all_spending():
    facts = [
        year("NetIncomeLoss", 1, 2020),
        year("PaymentsToAcquirePropertyPlantAndEquipment", 0, 2020),
        year("PaymentsToAcquireProductiveAssets", 3, 2020),
    ]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["capex"] == 3


def test_what_a_utility_builds_counts_as_spending():
    """American Electric Power bought equipment for 15 million and built for 6 billion."""
    bought, built = "PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsForConstructionInProcess"
    facts = [year("NetIncomeLoss", 1, 2020), year(bought, 15, 2020), year(built, 6000, 2020)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["capex"] == 6000
    assert fin.annual_tag(facts, "capex") == built
    facts = [year("NetIncomeLoss", 1, 2020), year(bought, 900, 2020), year(built, 300, 2020)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["capex"] == 900
    # Welltower gives only what it builds. Nothing shows that this is all it spends.
    facts = [year("NetIncomeLoss", 1, 2020), year(built, 300, 2020)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["capex"] is None
    assert fin.annual_tag(facts, "capex") is None


def test_part_of_the_debt_is_never_shown_as_all_of_it():
    row = balance(LongTermDebtCurrent=5)
    assert row["debt"] is None
    assert "debt" not in row["sources"]


def test_one_small_loan_is_not_all_of_the_debt():
    """Marriott gives 23 million as its long-term debt, next to 15 billion that is due later."""
    assert balance(LongTermDebt=23, LongTermDebtNoncurrent=14995, LongTermDebtCurrent=1209)["debt"] == 16204


def test_reclassified_short_term_debt_is_not_counted_twice():
    row = balance(
        LongTermDebtAndCapitalLeaseObligations=40, DebtCurrent=11, ShortTermBorrowings=1, LongTermDebtCurrent=2
    )
    assert row["debt"] == 41
    # Exxon: a small rounding gap between the parts is not a reclassification.
    row = balance(
        LongTermDebtAndCapitalLeaseObligations=3676, DebtCurrent=496, CommercialPaper=0, LongTermDebtCurrent=489
    )
    assert row["debt"] == 4172


def test_equity_leaves_out_other_owners_and_liabilities_are_worked_out():
    whole = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    row = balance(Assets=300, **{whole: 100}, MinorityInterest=6)
    assert (row["equity"], row["liabilities"]) == (94, 200)
    assert row["sources"]["equity"] and row["sources"]["liabilities"]


def test_share_count_filed_in_millions_is_repaired():
    facts = [
        year("NetIncomeLoss", 8.5e9, 2020),
        year("EarningsPerShareDiluted", 11.5, 2020),
        year("WeightedAverageNumberOfDilutedSharesOutstanding", 739.0, 2020),
    ]
    (row,) = fin.annual_from_facts(facts, 1, NO_SPLITS)
    assert row["shares"] == 739e6


@pytest.mark.parametrize("theirs,kept", [(41.0, True), (17.0, False), (None, False)])
def test_worked_out_gross_profit_needs_a_second_source(theirs, kept):
    rows = [blank("2020-12-31", revenue=100.0, cost_of_revenue=60.0)]
    fin.confirm_gross_profit(rows, [blank("2020-12-31", gross_profit=theirs)])
    assert fin.add_ratios(rows)[0]["gross_profit"] == (40 if kept else None)


def test_quarterly_report_fills_a_missing_year_end_balance():
    end = date(2020, 12, 31)
    facts = [
        year("NetIncomeLoss", 1, 2020),
        fact("Assets", 500, end, date(2021, 5, 1), form="10-Q"),
        fact("StockholdersEquity", 200, end, date(2021, 2, 1)),
        fact("StockholdersEquity", 999, end, date(2021, 5, 1), form="10-Q"),
    ]
    (row,) = fin.annual_from_facts(facts, 1, NO_SPLITS)
    assert row["assets"] == 500
    assert row["equity"] == 200  # the annual report wins when it has the figure


def test_debt_is_summed_when_there_is_no_total():
    end, filed = date(2020, 12, 31), date(2021, 2, 1)
    facts = [
        year("NetIncomeLoss", 1, 2020),
        fact("LongTermDebtNoncurrent", 70, end, filed),
        fact("LongTermDebtCurrent", 5, end, filed),
    ]
    (row,) = fin.annual_from_facts(facts, 1, NO_SPLITS)
    assert row["debt"] == 75
    assert row["sources"]["debt"]


def blank(end, **values):
    return {**dict.fromkeys([*fin.YAHOO]), "period_end": end, "filed": end, "sources": {}, **values}


def test_ratios():
    rows = fin.add_ratios(
        [
            blank("2019-12-31", revenue=100.0),
            blank(
                "2020-12-31",
                revenue=125.0,
                cost_of_revenue=50.0,
                operating_income=25.0,
                net_income=20.0,
                equity=80.0,
                operating_cash_flow=30.0,
                capex=12.0,
            ),
        ]
    )
    assert rows[0]["revenue_growth"] is None
    r = rows[1]
    assert (r["revenue_growth"], r["gross_margin"], r["operating_margin"]) == (25, 60, 20)
    assert (r["free_cash_flow"], r["return_on_equity"]) == (18, 25)


def test_ratios_are_blank_when_they_would_mislead():
    rows = fin.add_ratios(
        [blank("2017-12-31", revenue=100.0), blank("2020-12-31", revenue=300.0, net_income=5.0, equity=-10.0)]
    )
    assert rows[1]["revenue_growth"] is None  # three years apart
    assert rows[1]["return_on_equity"] is None  # negative equity


def test_valuation_uses_only_published_figures():
    rows = [
        blank("2019-12-31", eps=1.0, filed="2020-02-01"),
        blank("2020-12-31", eps=2.0, filed="2021-02-10"),
    ]
    close = pd.Series(20.0, index=pd.bdate_range("2020-12-01", "2021-03-05"))
    out = {v["date"]: v["pe"] for v in fin.valuation(rows, close)}
    assert out["2021-02-05"] == 20
    assert out["2021-02-12"] == 10


def test_a_price_in_dollars_is_turned_into_the_money_of_the_books(monkeypatch):
    days = pd.to_datetime(["2024-01-05", "2024-01-12", "2024-01-19"])
    close = pd.Series([60.0, 60.0, 60.0], index=days)
    # No rate before the second day, and none on the third, so the last known one counts.
    rates = {"CADUSD=X": pd.DataFrame({"Close": [0.75]}, index=days[1:2])}
    monkeypatch.setattr(fin.market, "daily", lambda symbol, *_: rates[symbol])
    assert fin.in_own_money(close, "CAD").to_dict() == {days[1]: 80.0, days[2]: 80.0}
    assert fin.in_own_money(close, "USD") is close
    assert fin.in_own_money(close, "EUR").empty  # no rate, so no price to earnings either


def test_the_newest_report_gives_the_money_of_the_books():
    old, new = (
        fact("Assets", 9, date(2020, 12, 31), date(2021, 2, 1)),
        fact("Assets", 9, date(2024, 12, 31), date(2025, 2, 1)),
    )
    new.unit = "CAD"
    assert fin.reports_in([new, old]) == "CAD"
    assert fin.reports_in([old]) == fin.reports_in([]) == "USD"


def test_quarter_is_compared_with_the_same_quarter_a_year_before():
    def quarter(value, y, start, end):
        return fact("NetIncomeLoss", value, date(y, *end), date(y, 11, 1), start=date(y, *start), form="10-Q")

    facts = [quarter(10, 2024, (7, 1), (9, 30)), quarter(15, 2025, (7, 1), (9, 30)), quarter(12, 2025, (4, 1), (6, 30))]
    out = fin.quarter_change(facts, 1)
    assert out["period_end"] == "2025-09-30"
    assert out["lines"] == [{"line": "net_income", "now": 15.0, "year_ago": 10.0}]


def test_sec_identity_rejects_the_placeholder(monkeypatch):
    from app.config import sec_identity

    monkeypatch.setenv("SEC_IDENTITY", "Your Name your.email@example.com")
    assert sec_identity() is None
    monkeypatch.setenv("SEC_IDENTITY", "")
    assert sec_identity() is None


@pytest.mark.parametrize("after,expected", [(date(2024, 6, 9), 10), (date(2024, 6, 10), 1)])
def test_split_factor_boundary(after, expected):
    assert fin.split_factor(pd.Series([10.0], index=pd.to_datetime(["2024-06-10"])), after) == expected


def quarter(tag, value, start, end, **kw):
    return fact(tag, value, end, date(end.year, 11, 1), start=start, form="10-Q", **kw)


JUL, SEP, JAN = (lambda y: date(y, 7, 1)), (lambda y: date(y, 9, 30)), (lambda y: date(y, 1, 1))


def two_quarters(now=130.0):
    return [
        quarter("NetIncomeLoss", 100.0, JUL(2025), SEP(2025)),
        quarter("NetIncomeLoss", now, JUL(2026), SEP(2026)),
    ]


def test_a_quarter_is_worked_out_from_year_to_date_cash_flow():
    cash = "NetCashProvidedByUsedInOperatingActivities"
    facts = two_quarters()
    for y, half, nine in ((2025, 50.0, 90.0), (2026, 60.0, 75.0)):
        facts.append(fact(cash, half, date(y, 6, 30), date(y, 8, 1), start=JAN(y), form="10-Q"))
        facts.append(quarter(cash, nine, JAN(y), SEP(y)))
    before, now = fin.quarters_from_facts(facts, 1, NO_SPLITS)
    assert (before["period_end"], now["period_end"]) == ("2025-09-30", "2026-09-30")
    assert (before["operating_cash_flow"], now["operating_cash_flow"]) == (40, 15)
    # Without the first half, nine months of cash flow must not pass for a quarter.
    alone = [f for f in facts if f.period_end.month != 6]
    assert fin.quarters_from_facts(alone, 1, NO_SPLITS)[1]["operating_cash_flow"] is None


def test_capital_spending_uses_the_annual_reports_tag_or_stays_blank():
    small, whole = "PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"
    facts = two_quarters() + [quarter(small, 2.0, JUL(y), SEP(y)) for y in (2025, 2026)]
    facts.append(year(whole, 500.0, 2025))
    assert fin.quarters_from_facts(facts, 1, NO_SPLITS)[1]["capex"] is None
    facts += [quarter(whole, 120.0, JUL(y), SEP(y)) for y in (2025, 2026)]
    assert fin.quarters_from_facts(facts, 1, NO_SPLITS)[1]["capex"] == 120


def test_the_newest_figures_are_a_quarter_only_until_the_next_annual_report():
    q, y = [{"period_end": e} for e in ("2025-09-30", "2026-09-30")], [{"period_end": "2025-12-31"}]
    assert fin.latest_pair({"quarters": q, "annual": y}) == q
    newer = [*y, {"period_end": "2026-12-31"}]
    assert fin.latest_pair({"quarters": q, "annual": newer}) == newer


def test_a_spin_off_lowers_past_prices_but_not_the_number_of_shares():
    days = pd.to_datetime(["2022-04-07", "2022-04-08", "2022-04-11"])
    frame = pd.DataFrame({"Close": [18.0, 18.5, 19.6], "Stock Splits": [0.0, 0.0, 1.324]}, index=days)
    assert list(fin.as_traded(frame).round(2)) == [23.83, 24.49, 19.6]  # what AT&T traded at
    frame["Stock Splits"] = [0.0, 0.0, 2.0]
    assert list(fin.as_traded(frame)) == [18.0, 18.5, 19.6]  # a real split is already in the prices
    assert list(fin.as_traded(frame[["Close"]])) == [18.0, 18.5, 19.6]


def test_a_part_of_the_sales_is_not_taken_for_all_of_them():
    # Procter & Gamble's report for 2014 gave both.
    facts = [year("Revenues", 29, 2014), year("SalesRevenueNet", 83, 2014)]
    facts += [year("Revenues", 80, 2015), year("SalesRevenueNet", 70, 2015)]
    # DuPont's newer report left out what it had sold since.
    facts += [year("SalesRevenueNet", 62, 2017), year("Revenues", 12, 2017, filed=date(2020, 2, 1))]
    assert [r["revenue"] for r in fin.annual_from_facts(facts, 1, NO_SPLITS)] == [83, 80, 12]


def test_a_year_whose_last_day_is_given_in_two_ways_is_one_year():
    def deere(end, tag, value, filed):
        return fact(tag, value, end, filed, start=end - timedelta(days=364))

    first, later = date(2017, 1, 1), date(2018, 1, 1)
    facts = [
        deere(date(2016, 10, 31), "NetIncomeLoss", 10, first),
        deere(date(2016, 10, 31), "Revenues", 100, first),
        deere(date(2016, 10, 30), "NetIncomeLoss", 11, later),
        deere(date(2017, 10, 29), "NetIncomeLoss", 20, later),
    ]
    one, two = fin.annual_from_facts(facts, 1, NO_SPLITS)
    assert (one["period_end"], one["net_income"], one["revenue"], one["filed"]) == ("2016-10-30", 11, 100, "2017-01-01")
    assert two["net_income"] == 20


def company(number, facts):
    return SimpleNamespace(cik=number, get_facts=lambda: facts)


CONTRACTS = "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_a_part_of_the_sales_next_to_all_contracts_is_left_out():
    """General Mills gave 2 billion as "Revenues" and 20 billion of contracts, and later only the contracts."""
    facts = [year("Revenues", 2, 2020), year(CONTRACTS, 18, 2020), year(CONTRACTS, 20, 2021)]
    assert [r["revenue"] for r in fin.annual_from_facts(facts, 1, NO_SPLITS)] == [18, 20]
    # BlackRock's part is the same as what it gives for its own funds.
    facts = [year("Revenues", 12, 2021), year(CONTRACTS, 19, 2021), year("RevenueFromRelatedParties", 12, 2021)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["revenue"] == 19


def test_all_sales_after_losses_can_be_less_than_the_contracts():
    """EQT's sales of gas less its losses on contracts for the price."""
    facts = [year("Revenues", 3, 2021), year(CONTRACTS, 7, 2021), year("Revenues", 8, 2022), year(CONTRACTS, 9, 2022)]
    assert [r["revenue"] for r in fin.annual_from_facts(facts, 1, NO_SPLITS)] == [3, 8]


def test_sales_of_a_single_kind_are_used_where_nothing_else_is_given():
    """Xcel Energy gives its sales only as those of a utility."""
    facts = [year("RegulatedAndUnregulatedOperatingRevenue", 14, 2024), year("NetIncomeLoss", 2, 2024)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["revenue"] == 14


def test_the_interest_of_a_bank_is_a_part_of_its_sales():
    """Western Alliance gives only its fees from contracts under a name for sales."""
    facts = [year(CONTRACTS, 1, 2024), year(CONTRACTS, 2, 2025), year("NetIncomeLoss", 10, 2025)]
    for y, interest, fees in ((2024, 26, 5), (2025, 29, 7)):
        facts += [year("InterestIncomeExpenseNet", interest, y), year("NoninterestIncome", fees, y)]
    rows = fin.add_ratios(fin.annual_from_facts(facts, 1, NO_SPLITS))
    assert [r["revenue"] for r in rows] == [31, 36]
    assert rows[1]["net_margin"] == pytest.approx(1000 / 36) and rows[1]["sources"]["revenue"]
    # A bank that gives all of its sales is believed.
    facts += [year("Revenues", 40, 2025)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[-1]["revenue"] == 40


def test_all_sales_of_a_utility_are_more_than_its_contracts():
    """Duke Energy also earns from what is not a contract with a customer."""
    facts = [year(CONTRACTS, 30, 2024), year("RegulatedAndUnregulatedOperatingRevenue", 32, 2024)]
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["revenue"] == 32


def test_no_growth_across_a_change_in_what_is_counted():
    """Philip Morris counted the tax on cigarettes as sales until 2015."""
    facts = [
        year("SalesRevenueNet", 74, 2015),
        year("SalesRevenueNet", 75, 2016),
        year(CONTRACTS, 27, 2016),
        year(CONTRACTS, 29, 2017),
    ]
    rows = fin.add_ratios(fin.annual_from_facts(facts, 1, NO_SPLITS))
    assert [r["revenue"] for r in rows] == [74, 27, 29]
    assert rows[1]["revenue_growth"] is None
    assert rows[2]["revenue_growth"] == pytest.approx(200 / 27)


def test_years_under_an_earlier_sec_number_are_added(monkeypatch):
    new = fin.annual_from_facts([year("NetIncomeLoss", y, y) for y in (2018, 2019)], 7, NO_SPLITS)
    old = [year("NetIncomeLoss", y, y) for y in (2016, 2017, 2018)]
    monkeypatch.setattr(fin, "BEFORE", {7: (3,)})
    monkeypatch.setattr("edgar.Company", lambda number: company(number, old))
    found = fin._years_before(company(7, []), new, NO_SPLITS)
    assert [r["net_income"] for r in found] == [2016, 2017]  # 2018 is already there
    assert "/data/3/" in found[0]["sources"]["net_income"]
    assert fin._years_before(company(8, []), new, NO_SPLITS) == []

    other = [year("NetIncomeLoss", -y, y) for y in (2016, 2017, 2018)]  # not the same business
    monkeypatch.setattr("edgar.Company", lambda number: company(number, other))
    assert fin._years_before(company(7, []), new, NO_SPLITS) == []

    def down(number):
        raise OSError

    monkeypatch.setattr("edgar.Company", down)
    assert fin._years_before(company(7, []), new, NO_SPLITS) == []


def test_ten_years_stay_apart_from_the_earlier_ones(monkeypatch):
    rows = fin.annual_from_facts([year("Revenues", 100 + y, y) for y in range(2007, 2026)], 1, NO_SPLITS)
    monkeypatch.setattr(fin, "sec_identity", lambda: "Test test@test.org")
    saved = {"annual": rows, "quarters": [], "quarter": None, "filings": [], "trailing": []}
    monkeypatch.setattr(fin, "_sec", lambda symbol: saved)
    monkeypatch.setattr(fin.market, "daily", lambda *_: pd.DataFrame({"Close": [1.0]}, pd.to_datetime(["2026-06-01"])))
    out = fin.financials("TENYEARS")
    assert [r["period_end"][:4] for r in out["annual"]] == [str(y) for y in range(2016, 2026)]
    assert [r["period_end"][:4] for r in out["earlier"]] == [str(y) for y in range(2007, 2016)]
    assert out["annual"][0]["revenue_growth"] is not None  # the year before it is known now


@pytest.mark.parametrize(("filed", "right"), [(5, 5e6), (5e6, 5e6), (5e9, 5e6), (5e12, 5e6), (77, None)])
def test_share_counts_in_a_wrong_unit_are_repaired_or_left_out(filed, right):
    facts = [year("NetIncomeLoss", 10e6, 2010), year("EarningsPerShareDiluted", 2.0, 2010)]
    facts.append(year("WeightedAverageNumberOfDilutedSharesOutstanding", filed, 2010))
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["shares"] == right


def test_costs_that_look_different_long_ago_are_left_out():
    rows = [{"period_end": f"{y}-12-31", "revenue": 100, "cost_of_revenue": 80} for y in range(2010, 2026)]
    rows[0]["cost_of_revenue"], rows[1]["cost_of_revenue"], rows[-9]["cost_of_revenue"] = 50, 70, 50
    fin.confirm_gross_profit(rows, [{"period_end": "2025-12-31", "gross_profit": 20}])
    assert [r["cost_of_revenue"] for r in (rows[0], rows[1], rows[-9])] == [None, 70, 50]  # the ten years stay


def test_disney_earns_what_is_left_after_all_costs_not_what_its_divisions_add_up_to():
    lines = [("Revenues", 91), ("CostsAndExpenses", 79), ("OperatingIncomeLoss", 15), ("NetIncomeLoss", 5)]
    facts = [year(tag, value, 2024) for tag, value in lines]
    one_off = year("RestructuringSettlementAndImpairmentProvisions", 4, 2024)
    (row,) = fin.annual_from_facts([*facts, one_off], 1744489, NO_SPLITS)
    assert row["operating_income"] == 8 and "operating_income" in row["sources"]
    assert fin.annual_from_facts(facts, 1744489, NO_SPLITS)[0]["operating_income"] == 12
    assert fin.annual_from_facts(facts, 1, NO_SPLITS)[0]["operating_income"] == 15
    unsure = [f for f in facts if f is not facts[1]]
    (row,) = fin.annual_from_facts(unsure, 1744489, NO_SPLITS)
    assert row["operating_income"] is None and "operating_income" not in row["sources"]


def two_companies(sales_before, sales_after):
    """Assets of 400 at the end of 2024 in one report, and of 2,800 for the same day in the next one."""
    old, new = date(2025, 11, 21), date(2026, 3, 19)
    return [
        fact("Assets", 400, date(2024, 12, 31), old),
        year("Revenues", sales_before, 2024, filed=old),
        year("Revenues", 500, 2023, filed=old),
        fact("Assets", 2800, date(2024, 12, 31), new),
        fact("Assets", 3300, date(2025, 12, 31), new),
        year("Revenues", sales_after, 2024, filed=new),
        # Republic's proxy statement still has a figure of Mesa.
        year("Revenues", sales_before, 2024, filed=date(2026, 4, 10), form="DEF 14A"),
    ]


def test_the_years_of_another_company_under_the_same_number_are_left_out():
    kept = fin.of_one_company(two_companies(480, 1470))
    assert {f.filing_date.year for f in kept} == {2026}
    assert fin.taken_over(two_companies(480, 1470)) == date(2026, 3, 19)
    assert fin.taken_over(two_companies(480, 480)) is None


def test_a_company_that_corrected_its_assets_keeps_its_years():
    facts = two_companies(480, 480)
    assert fin.of_one_company(facts) == facts


def test_a_mistake_with_thousands_is_no_other_company():
    facts = [
        fact("Assets", 400, date(2024, 12, 31), date(2025, 2, 1)),
        fact("Assets", 400_000, date(2024, 12, 31), date(2026, 2, 1)),
    ]
    assert fin.of_one_company(facts) == facts
