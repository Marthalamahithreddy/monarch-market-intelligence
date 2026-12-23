from datetime import date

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
        year("WeightedAverageNumberOfDilutedSharesOutstanding", 100, 2020),
        year("EarningsPerShareDiluted", 5.0, 2020),
    ]
    (row,) = fin.annual_from_facts(facts, 1, splits)
    assert row["shares"] == 1000
    assert row["eps"] == 0.5


def balance(**tags):
    end, filed = date(2020, 12, 31), date(2021, 2, 1)
    facts = [year("NetIncomeLoss", 1, 2020), *(fact(t, v, end, filed) for t, v in tags.items())]
    return fin.annual_from_facts(facts, 1, NO_SPLITS)[0]


def test_debt_includes_short_term_borrowing():
    assert balance(LongTermDebt=78, LongTermDebtNoncurrent=68, LongTermDebtCurrent=10, CommercialPaper=2)["debt"] == 80
    # DebtCurrent already covers commercial paper, so it must not be added twice.
    assert balance(LongTermDebtNoncurrent=68, DebtCurrent=12, CommercialPaper=2)["debt"] == 80


def test_part_of_the_debt_is_never_shown_as_all_of_it():
    row = balance(LongTermDebtCurrent=5)
    assert row["debt"] is None
    assert "debt" not in row["sources"]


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
