"""When the debt is due: nothing missing may look like nothing owed."""

from datetime import date

import pytest
from test_financials import fact

from app import due

YEAR_END, QUARTER = date(2025, 12, 31), date(2026, 9, 30)


def annual(end=YEAR_END, **lines):
    return [fact(tag, value, end, date(2026, 2, 1)) for tag, value in {"Assets": 1000, **lines}.items()]


def quarter(**lines):
    given = {"Assets": 1000, **lines}
    return [fact(tag, value, QUARTER, date(2026, 11, 1), form="10-Q") for tag, value in given.items()]


def table(*years, later=None):
    found = {tag: v for tag, v in zip(due.BY_YEAR, years, strict=False) if v is not None}
    return found | ({due.LATER: later} if later is not None else {})


def told(facts, spare=50.0, sic=None, end=YEAR_END):
    return due.debt_due(facts, 1, end, spare, sic)


def amounts(found):
    return [y["amount"] for y in found["by_year"]["years"]]


def test_the_newest_report_says_what_is_due_and_the_annual_one_gives_the_years():
    old = annual(**table(10, 20, 30, 40, 50, later=60), LongTermDebt=210, LongTermDebtCurrent=10)
    new = quarter(LongTermDebtCurrent=20, CashAndCashEquivalentsAtCarryingValue=15, ShortTermInvestments=9)
    found = told(old + new)
    assert (found["now"]["due"], found["now"]["cash"], found["now"]["covered"]) == (20, 24, "cash")
    assert found["now"]["quarterly"] and found["now"]["date"] == "2026-09-30"
    assert amounts(found) == [10, 20, 30, 40, 50]
    assert (found["by_year"]["later"], found["by_year"]["rest"], found["by_year"]["date"]) == (60, None, "2025-12-31")
    assert [y["until"][:7] for y in found["by_year"]["years"]] == [f"{y}-12" for y in range(2026, 2031)]


@pytest.mark.parametrize(
    ("cash", "spare", "answer"), [(100, 0, "cash"), (60, 50, "year"), (60, 30, "neither"), (60, None, None)]
)
def test_what_pays_for_it(cash, spare, answer):
    found = told(annual(DebtCurrent=100, CashAndCashEquivalentsAtCarryingValue=cash), spare)
    assert found["now"]["covered"] == answer and found["by_year"] is None


def test_debt_without_a_year_is_pointed_out():
    # Coca-Cola gives five years and nothing for the time after them.
    found = told(annual(**table(10, 10, 10, 10, 10), LongTermDebtNoncurrent=90, LongTermDebtCurrent=10))
    assert (found["by_year"]["later"], found["by_year"]["rest"]) == (None, 50)
    # Fox leaves out the years between.
    found = told(annual(**table(0, later=60), LongTermDebt=100))
    assert amounts(found) == [0, None, None, None, None]
    assert (found["by_year"]["later"], found["by_year"]["rest"]) == (60, 40)


def test_each_year_stands_beside_what_the_report_before_gave_for_it():
    before = annual(date(2024, 12, 31), **table(5, 100, 50, 40, 30, later=75), LongTermDebt=300)
    found = told(before + annual(**table(10, 50, 90, 30, 60, later=60), LongTermDebt=300))["by_year"]
    assert [y["before"] for y in found["years"]] == [100, 50, 40, 30, None]
    # The first year fell and the third rose. The others stayed, or have nothing to stand beside.
    assert [y.get("moved") for y in found["years"]] == [True, False, True, False, None]
    assert found["before"]["date"] == "2024-12-31"


def test_a_small_loan_that_moved_is_not_pointed_out():
    before = annual(date(2024, 12, 31), **table(0, 10, 300, 0, 0, later=690), LongTermDebt=1000)
    found = told(before + annual(**table(1, 300, 0, 0, 0, later=699), LongTermDebt=1000))["by_year"]
    assert [y.get("moved") for y in found["years"]][:4] == [False] * 4


def test_an_old_table_is_not_the_report_before():
    before = annual(date(2020, 12, 31), **table(5, 100, 50, 40, 30, later=75), LongTermDebt=300)
    found = told(before + annual(**table(10, 50, 90, 30, 60, later=60), LongTermDebt=300))["by_year"]
    assert found["before"] is None and "moved" not in found["years"][0]


def test_a_year_left_out_is_nothing_when_the_others_are_all_of_the_debt():
    found = told(annual(**table(5, 5, 88), LongTermDebt=100))
    assert amounts(found) == [5, 5, 88, 0, 0]
    assert (found["by_year"]["later"], found["by_year"]["rest"]) == (0, None)


def test_a_table_that_nothing_confirms_is_left_out():
    assert told(annual(**table(None, 6, 5, 6, 5))) is None  # Berkshire Hathaway
    assert told(annual(**table(500, 500, later=500), LongTermDebt=100, DebtCurrent=5))["by_year"] is None


def test_leases_on_the_balance_sheet_are_not_missing_debt():
    lines = {"LongTermDebt": 100, "LongTermDebtAndCapitalLeaseObligations": 99, "LongTermDebtCurrent": 15}
    assert told(annual(**table(10, 10, 10, 10, 10, later=50), **lines))["by_year"]["rest"] is None  # Target


def test_a_name_for_all_debt_that_holds_only_the_later_part():
    lines = {"LongTermDebt": 90, "LongTermDebtNoncurrent": 90, "LongTermDebtCurrent": 60}
    assert told(annual(**table(60, 20, 0, 0, 0), **lines))["by_year"]["rest"] == 70  # Cintas


def test_a_quarterly_report_that_leaves_something_out_is_not_used():
    # Public Storage gives only its short-term loans between two annual reports.
    old = annual(**table(100, 0, 0, 0, 0), LongTermDebt=100)
    found = told(old + quarter(CommercialPaper=2))
    assert (found["now"]["due"], found["now"]["quarterly"], found["now"]["newer"]) == (100, False, "2026-09-30")
    # T-Mobile has one figure for all of it, in every report.
    found = told(annual(ShortTermBorrowings=50, LongTermDebt=100) + quarter(ShortTermBorrowings=60))
    assert (found["now"]["due"], found["now"]["quarterly"], found["now"]["newer"]) == (60, True, None)


def test_a_reported_zero_is_a_zero():
    old = annual(**table(40, 0, 60, 0, 0), LongTermDebt=100, LongTermDebtCurrent=40)
    assert told(old + quarter(LongTermDebtCurrent=0))["now"]["due"] == 0


def test_short_term_loans_count_once():
    lines = {**table(10, 0, 0, 0, 0, later=90), "LongTermDebt": 100, "LongTermDebtCurrent": 10}
    both = told(annual(**lines, ShortTermBorrowings=30))
    assert (both["now"]["due"], both["by_year"]["short"]) == (40, 30)
    same = told(annual(**lines, ShortTermBorrowings=10))
    assert (same["now"]["due"], same["by_year"]["short"]) == (10, None)  # IBM


def test_loans_counted_as_long_term_are_still_due():
    # Chevron can put them off with a credit line, so its balance sheet has 10 of the 100 that are due.
    lines = {"DebtCurrent": 100, "ShortTermBorrowings": 10, "LongTermDebtCurrent": 20, "LongTermDebtNoncurrent": 370}
    found = told(annual(**table(20, 60, 60, 60, 60, later=60), **lines))
    assert found["now"]["due"] == 100
    assert (found["by_year"]["short"], found["by_year"]["rest"]) == (80, None)


def test_money_set_aside_is_not_cash_for_debt():
    everything = "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
    found = told(annual(DebtCurrent=9, RestrictedCashCurrent=2, RestrictedCashNoncurrent=8, **{everything: 70}))
    assert found["now"]["cash"] == 60


def test_a_lender_is_not_judged_by_its_cash():
    facts = annual(DebtCurrent=100, CashAndCashEquivalentsAtCarryingValue=10)
    assert told(facts, sic="6021")["now"]["covered"] is None and told(facts, sic="6021")["lender"]
    assert not told(facts, sic="7389")["lender"]


def test_the_short_term_loans_of_a_bank_are_not_all_that_is_due():
    assert told(annual(ShortTermBorrowings=60) + quarter(ShortTermBorrowings=70), sic="6021") is None  # JPMorgan
    old = annual(**table(40, 0, 0, 0, 0, later=60), LongTermDebt=100, ShortTermBorrowings=50)
    found = told(old + quarter(ShortTermBorrowings=50), sic="6021")
    assert (found["now"]["due"], found["now"]["quarterly"]) == (90, False)


def test_short_term_loans_alone_are_not_all_that_is_due():
    """Realty Income gives 1.5 billion of commercial paper as data, and 27 billion of notes only in its text."""
    assert told(annual(CommercialPaper=5) + quarter(CommercialPaper=15)) is None


def test_a_year_that_ends_early_in_january_is_the_year_before():
    end = date(2026, 1, 3)
    found = told(annual(end, **table(1, 1, 1, 1, 1, later=5), LongTermDebt=10), end=end)
    assert found["by_year"]["years"][0]["until"][:7] == "2026-12"


def test_no_debt_shows_nothing():
    assert told(annual(CashAndCashEquivalentsAtCarryingValue=10)) is None
    assert told(annual(LongTermDebtCurrent=0)) is None
    assert told([]) is None


def test_convertible_notes_that_are_due_count_even_without_other_debt():
    # Teladoc names no debt but these.
    found = told(annual() + quarter(ConvertibleDebtCurrent=100, CashAndCashEquivalentsAtCarryingValue=80))
    assert (found["now"]["due"], found["now"]["covered"], found["notes"], found["by_year"]) == (100, "year", True, None)


def test_without_a_due_date_the_debt_in_one_figure_is_told():
    found = due.otherwise(annual(LongTermDebt=300, Liabilities=700, CashAndCashEquivalentsAtCarryingValue=50), 1)
    assert (found["debt"], found["kind"], found["owed"], found["cash"]) == (300, "all", 700, 50)
    assert due.otherwise(annual(**{due.WITH_LEASES: 300}), 1)["kind"] == "leases"
    assert due.otherwise(annual(ConvertibleDebtNoncurrent=90), 1)["kind"] == "convertible"


def test_one_loan_under_the_name_for_all_debt_is_not_all_of_it():
    found = due.otherwise(
        annual(LongTermDebt=150, LongTermDebtNoncurrent=1765) + quarter(LongTermDebtNoncurrent=2230), 1
    )
    assert (found["debt"], found["kind"], found["date"]) == (2230, "later", "2026-09-30")  # Tractor Supply


def test_debt_given_only_once_a_year_is_still_told_after_a_quarter():
    found = due.otherwise(annual(LongTermDebt=300) + quarter(Liabilities=700), 1)
    assert (found["debt"], found["date"]) == (300, "2025-12-31")


def test_a_company_that_names_no_debt_shows_all_it_owes():
    found = due.otherwise(quarter(StockholdersEquity=400), 1)
    assert (found["debt"], found["kind"], found["owed"], found["own_pct"]) == (None, None, 600, 40)
    assert due.otherwise(quarter(), 1) is None and due.otherwise([], 1) is None


def test_a_bank_is_known_as_one():
    assert due.otherwise(annual(Liabilities=900, StockholdersEquity=100), 1, 6021)["lender"]


def test_loans_from_banks_for_less_than_a_year_count():
    # TransDigm borrows $873 million against its unpaid bills, under a name of its own.
    found = told(annual(LongTermDebtCurrent=147, ShortTermBankLoansAndNotesPayable=873))
    assert found["now"]["due"] == 1020


def test_a_bitcoin_miner_is_no_bank():
    assert not told(annual(DebtCurrent=10), sic=6199)["lender"]
    assert told(annual(DebtCurrent=10, Deposits=500), sic=6199)["lender"]


def test_a_list_that_starts_a_year_later_is_not_moved_forward():
    balance = {"LongTermDebtCurrent": 590, "LongTermDebtNoncurrent": 1052, "LongTermDebt": 1642}
    found = told(annual(**table(468, 0, 0, 584), **balance))  # ManpowerGroup leaves out 2026
    assert amounts(found) == [590, 468, 0, 0, 584]
    assert (found["now"]["due"], found["by_year"]["later"], found["by_year"]["rest"]) == (590, 0, None)

    found = told(annual(**table(400, 0, 0, 500, 100, later=52), **balance))
    assert amounts(found) == [590, 400, 0, 0, 500] and found["by_year"]["later"] == 152


def test_a_list_that_only_comes_close_is_left_as_it_is():
    balance = {"LongTermDebtCurrent": 1638, "LongTermDebtNoncurrent": 6574}  # Carvana, with other loans in the first
    found = told(annual(**table(105, 76, 553, 29, 608, later=5111), **balance))
    assert amounts(found) == [105, 76, 553, 29, 608]
    # A loan that is due, but that the company can put off, stands among the later ones.
    found = told(annual(**table(500, 300, later=203), LongTermDebtCurrent=3, LongTermDebtNoncurrent=1000))
    assert amounts(found)[:2] == [500, 300]
