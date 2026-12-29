"""The figures of all companies at once. The answers here have the SEC's form and made-up numbers."""

import json
import os
import subprocess
from datetime import date
from types import SimpleNamespace

import pytest
import requests

from app import feeds, screener, screens, strength
from app.strength import CASH, DEBT, EPS, PROFIT, SALES, SHARES

TODAY = date(2026, 12, 27)
REVENUE, NET, GROUP = SALES[2], PROFIT[0], PROFIT[1]
OPERATIONS, SPENDING = CASH[0], CASH[2]


def answers(*given):
    """Each is (tag, last day, value), and (…, unit) if it is not in dollars. All are about company 1."""
    out = {}
    for tag, day, value, *unit in given:
        point = tag in DEBT or tag in strength.OTHER_LOANS
        start = None if point else f"{int(day[:4]) - 1}{day[4:]}"
        out.setdefault((tag, *(unit or ["USD"]), day), []).append((1, start, day, value))
    return out


def company(*given, today=TODAY):
    return strength.compute(answers(*given), today).get(1)


def years(tag, *values, last=2025, day="12-31"):
    return [(tag, f"{last - len(values) + 1 + i}-{day}", v) for i, v in enumerate(values)]


GOOD = [
    *years(REVENUE, 100e6, 110e6, 121e6, 133.1e6),
    *years(NET, *[5e6] * 9, 13.31e6),
    *years(OPERATIONS, 20e6),
    *years(SPENDING, 6.69e6),
]


def test_the_figures_of_one_company():
    assert company(*GOOD, *years("LongTermDebt", 30e6)) == {
        "year_end": "2025-12-31",
        "sales_growth": 10.0,
        "sales_growth_3y": 10.0,
        "margin": 10.0,
        "profit_run": 10,
        "cash_margin": 10.0,
        "debt_years": 1.5,
    }


def test_profit_is_the_part_of_the_shareholders():
    """The SEC's answer had 912,264 for Virtu, whose shareholders earned 468 million."""
    others = PROFIT[2]
    made = company(*years(REVENUE, 1000e6), (NET, "2025-12-31", 912_264), *years(GROUP, 200e6), *years(others, 80e6))
    assert made["margin"] == 12.0
    same = company(*years(REVENUE, 1000e6), *years(NET, 200e6), *years(GROUP, 200e6), *years(others, 200e6))
    assert same["margin"] == 20.0  # Keurig Dr Pepper: the others did not get all of it


def test_a_profit_in_the_wrong_unit_is_repaired_with_the_profit_per_share():
    def with_profit(value, per_share):
        shares = [(EPS, "2025-12-31", per_share, "USD-per-shares"), (SHARES, "2025-12-31", 1000e6, "shares")]
        return company(*years(REVENUE, 9000e6), (NET, "2025-12-31", value), *shares)

    assert with_profit(2700, 2.75)["margin"] == 30.0  # Arista
    lost = with_profit(2_700_000, -2.75)  # BlackSky's lost its minus sign as well
    assert (lost["margin"], lost["profit_run"]) == (-30.0, 0)


def test_years_of_profit_end_at_a_loss_or_a_missing_year():
    assert company(*years(NET, 5, -1, 5, 5, 5))["profit_run"] == 3
    assert company(*years(NET, 5, 5, last=2022), *years(NET, 5, 5))["profit_run"] == 2
    assert company(*years(NET, 5, 5, -5))["profit_run"] == 0
    assert company(*years(NET, *[5] * 12))["profit_run"] == 10


def test_a_new_year_end_does_not_end_the_years_of_profit():
    """L3Harris moved its year end from June to December."""
    assert company(*years(NET, 5, 5, last=2022, day="06-30"), *years(NET, 5, 5, 5))["profit_run"] == 5


def test_twelve_months_to_a_quarter_are_not_a_year():
    """Amazon gives them in each quarterly report."""
    assert company(*GOOD, (NET, "2026-09-30", 20e6))["year_end"] == "2025-12-31"


def test_a_quarters_sales_are_not_taken_for_the_years():
    odd = company(*years(REVENUE, 100e6, 110e6, 25e6), *years(NET, 10e6, 12e6))
    assert odd["sales_growth"] is odd["margin"] is odd["cash_margin"] is None and odd["profit_run"] == 2
    fell = company(*years(REVENUE, 100e6, 110e6, 25e6), *years(NET, 10e6, 2e6))
    assert fell["sales_growth"] == -77.3 and fell["margin"] == 8.0
    assert company(*years(REVENUE, 28e3), *years(NET, 1e6))["margin"] is None  # sales in thousands


def test_debt_comes_from_the_newest_report():
    before = years("LongTermDebtNoncurrent", 40e6)
    assert company(*GOOD, *before)["debt_years"] == 2.0
    assert company(*GOOD, *before, ("LongTermDebtNoncurrent", "2026-09-30", 60e6))["debt_years"] == 3.0
    part = company(*GOOD, *before, ("LongTermDebtNoncurrent", "2026-09-30", 1e6))
    assert part["debt_years"] == 2.0  # it may name only a part


def test_no_debt_needs_more_than_a_missing_figure():
    assert company(*GOOD)["debt_years"] == 0
    assert company(*GOOD, *years("InterestPaidNet", 100))["debt_years"] == 0  # for a loan that is ready, not used
    assert company(*GOOD, *years("InterestPaidNet", 5e6))["debt_years"] is None
    assert company(*GOOD, *years("ConvertibleDebtNoncurrent", 5e6))["debt_years"] is None
    assert company(*GOOD, *years("LongTermDebt", 0), ("SeniorNotes", "2026-09-30", 9e6))["debt_years"] is None
    assert company(*years(NET, 5e6), *years(OPERATIONS, 9e6))["debt_years"] is None  # no sales to compare with


def test_a_little_debt_is_not_none_and_a_part_is_not_all():
    assert company(*GOOD, *years("LongTermDebt", 1000))["debt_years"] == 0.1
    assert company(*GOOD, *years("LongTermDebt", 4e6), *years("NotesPayable", 160e6))["debt_years"] is None


def test_a_business_that_brings_in_no_cash_has_no_figure_for_its_debt():
    assert company(*years(REVENUE, 9e6), *years(OPERATIONS, -1e6), *years("LongTermDebt", 5e6))["debt_years"] is None


def test_who_is_left_out():
    assert company(*years(NET, 5, 5, last=2024)) is None  # stopped reporting
    assert company(*GOOD, (NET, "2025-12-31", 90e6, "CNY")) is None  # dollars are only a rough help there
    assert company((NET, "2025-12-31", 5), today=date(2027, 4, 1))["profit_run"] == 1


def test_a_new_sec_number_keeps_the_earlier_reports():
    exxon, before = next(iter(strength.MOVED.items()))
    old = {key: [(before, *rest) for _, *rest in rows] for key, rows in answers(*GOOD).items()}
    assert strength.compute(old, TODAY)[exxon]["profit_run"] == 10


def test_every_line_the_company_page_needs_is_asked_for():
    from app.financials import CONCEPTS, FEES, INTEREST, UTILITY, WHOLE

    asked = {tag for tag, _, _ in strength.wanted(TODAY)}
    assert {INTEREST, FEES, UTILITY} <= asked  # what all sales are worked out from
    for line in ("net_income", "operating_cash_flow", "capex"):
        assert set(CONCEPTS[line]) <= asked
    assert {t for name, tags in CONCEPTS.items() if "term" in name or name == "_all_due" for t in tags} == set(DEBT)
    # The rest of the tags for sales ended in 2018.
    assert set(CONCEPTS["revenue"]) - asked - {WHOLE} == {
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "SalesRevenueServicesNet",
        "RealEstateRevenueNet",
        "FoodAndBeverageRevenue",
    }


def test_the_periods_follow_the_date():
    periods = {(tag, p) for tag, _, p in strength.wanted(date(2027, 1, 2))}
    assert {p for t, p in periods if t == NET} == {f"CY{y}" for y in range(2016, 2028)}
    assert sorted(p for t, p in periods if t == "LongTermDebt")[-2:] == ["CY2026Q4I", "CY2027Q1I"]
    assert len(strength.wanted(date(2027, 1, 2))) < 400


class Sec:
    """Stands in for the SEC. `broken` answers fail, and everyone has the same figures."""

    def __init__(self, companies, broken=0):
        self.headers, self.companies, self.broken, self.asked = {}, companies, broken, 0

    def get(self, url, timeout):
        self.asked += 1
        if url == strength.TICKERS:
            listed = {str(n): {"cik_str": n, "ticker": f"T{n}"} for n in range(self.companies)}
            return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: listed)
        if self.broken:
            self.broken -= 1
            raise requests.ConnectionError("no answer")
        found = f"/{NET}/USD/CY2025." in url
        data = [
            {"cik": n, "start": "2025-01-01", "end": "2025-12-31", "val": 5, "accn": "-"} for n in range(self.companies)
        ]
        return SimpleNamespace(
            status_code=200 if found else 404, raise_for_status=lambda: None, json=lambda: {"data": data}
        )


@pytest.fixture
def sec(monkeypatch):
    def put(*args, **kw):
        made = Sec(*args, **kw)
        monkeypatch.setattr(strength.requests, "Session", lambda: made)
        return made

    monkeypatch.setattr(strength.time, "sleep", lambda _: None)
    monkeypatch.setattr(strength, "sec_identity", lambda: "Test test@example.org")
    return put


def test_a_table_is_made_from_the_answers(sec):
    asked = sec(2500, broken=2)
    made = strength.build(TODAY)
    assert len(made["companies"]) == 2500 and made["companies"]["T7"]["profit_run"] == 1
    assert asked.headers["User-Agent"] == "Test test@example.org"


def test_a_gap_or_too_few_companies_make_no_table(sec):
    sec(2500, broken=10_000)
    with pytest.raises(requests.ConnectionError):
        strength.build(TODAY)
    sec(50)
    with pytest.raises(ValueError, match="only 50"):
        strength.build(TODAY)


def save(companies):
    strength.SAVED.parent.mkdir(parents=True, exist_ok=True)
    strength.SAVED.write_text(json.dumps({"made": "2026-12-27", "companies": companies}))


@pytest.fixture
def helper(monkeypatch):
    runs = []

    def run(command, **kw):
        runs.append(kw["env"]["SEC_IDENTITY"])
        if helper_result["code"] == 0:
            save({"AAA": {"margin": 12.0}})
        return subprocess.CompletedProcess(command, helper_result["code"], "", "Traceback\nValueError: no luck\n")

    helper_result = {"code": 0}
    monkeypatch.setattr(strength.subprocess, "run", run)
    monkeypatch.setattr(strength, "sec_identity", lambda: "Test test@example.org")
    return SimpleNamespace(runs=runs, result=helper_result)


def test_the_table_is_renewed_after_a_week(helper):
    assert strength.state()["state"] == "coming"
    assert strength.keep_current() and not strength.keep_current()
    assert strength.state() == {"state": "ready", "made": "2026-12-27"}
    old = strength.time.time() - strength.WEEK - 1
    os.utime(strength.SAVED, (old, old))
    assert not strength.keep_current()  # it was tried a moment ago
    strength._tried = 0.0
    assert strength.keep_current() and len(helper.runs) == 2


def test_a_failure_is_noted_and_the_last_table_stays(helper):
    helper.result["code"] = 1
    with pytest.raises(RuntimeError, match="no luck"):
        strength.keep_current()
    assert strength.state()["state"] == "failed" and "no luck" in feeds.status()[0]["error"]
    assert not strength.keep_current() and len(helper.runs) == 1  # not again at once
    save({"AAA": {"margin": 12.0}})
    assert strength.state()["state"] == "ready"


def test_nothing_is_asked_without_an_sec_contact(helper, monkeypatch):
    monkeypatch.setattr(strength, "sec_identity", lambda: None)
    assert not strength.keep_current() and not helper.runs
    assert strength.state()["state"] == "contact"


def row(symbol, sector="Industrials", industry="Machinery"):
    return {"symbol": symbol, "sector": sector, "industry": industry, "sp500": True}


def test_banks_get_no_figures_for_cash_and_debt():
    save({s: {"margin": 30.0, "cash_margin": 9.0, "debt_years": 2.0} for s in ("AAA", "BNK", "PAY", "INS")})
    rows = [
        row("AAA"),
        row("BNK", "Financials", "Diversified Banks"),
        row("INS", "Financials", "Life & Health Insurance"),
        row("PAY", "Financials", "Transaction & Payment Processing Services"),
        row("NEW"),
    ]
    strength.add(rows)
    assert [r["margin"] for r in rows] == [30.0, 30.0, 30.0, 30.0, None]
    assert [r["debt_years"] for r in rows] == [2.0, None, None, 2.0, None]
    assert screener.apply_filters(rows, {"ranges": {"cash_margin": {"min": 5}}}) == ["AAA", "PAY"]


def test_saved_screens_wait_for_the_figures(tmp_path):
    """Without them every company would seem to have left."""
    save({"AAA": {"margin": 30.0}})
    rows = [row("AAA"), row("BBB")]
    strength.add(rows)
    screens.save("Strong", {"ranges": {"margin": {"min": 10}}}, rows)
    strength.SAVED.unlink()
    strength.add(rows)
    assert screens.refresh(rows)[0]["matches"] == ["AAA"]
    save({"BBB": {"margin": 30.0}})
    strength.add(rows)
    assert screens.refresh(rows)[0]["entered"] == ["BBB"]
