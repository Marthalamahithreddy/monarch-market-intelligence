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


def reports(*given, cash=100):
    """Annual reports, newest first. Each is what it says is due in the years after, or None if it says nothing."""
    facts = []
    for ago, years in enumerate(given):
        end, filed = date(2025 - ago, 12, 31), date(2026 - ago, 2, 1)
        lines = {"Assets": 1000, "CashAndCashEquivalentsAtCarryingValue": cash} | (
            table(*years, later=0) if years else {}
        )
        facts += [fact(tag, value, end, filed) for tag, value in lines.items()]
    return facts


def test_what_was_due_in_each_report_with_the_cash_of_that_day():
    found = told(reports([50, 9, 9, 9, 9], [150, 9, 9, 9, 9], None, [70, 9, 9, 9, 9]))["over_years"]
    assert [(r["date"][:4], r["due"], r.get("cash")) for r in found["reports"]] == [
        ("2025", 50, 100),
        ("2024", 150, 100),
        ("2023", None, 100),  # a report that does not say it is not left out
        ("2022", 70, 100),
    ]


def test_investments_for_sale_and_held_to_the_end_are_added_unless_there_is_a_total():
    for_sale = {"AvailableForSaleSecuritiesDebtSecuritiesCurrent": 20}
    held = {"DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossCurrent": 30}
    lines = {**table(50, 9, 9, 9, 9, later=0), "CashAndCashEquivalentsAtCarryingValue": 100, **for_sale, **held}
    assert told(annual(**lines))["now"]["cash"] == 150
    assert told(annual(**lines, ShortTermInvestments=55))["now"]["cash"] == 155


def test_too_few_reports_show_no_course():
    assert told(reports([50, 9, 9, 9, 9], [150, 9, 9, 9, 9]))["over_years"] is None
    known = [9, 9, 9, 9, 9]
    assert told(reports(known, None, None, None, known, known))["over_years"] is None  # as many gaps as figures


def test_a_year_that_rose_from_report_to_report_is_pointed_out():
    # Due in 2027: 3, then 5, then 9 billion, as at Enbridge.
    found = told(reports([5, 9, 5, 5, 5], [5, 5, 5, 5, 5], [5, 5, 5, 3, 5]))["over_years"]["rising"]
    assert [(y["until"][:4], [(r["date"][:4], r["amount"]) for r in y["reports"]]) for y in found] == [
        ("2027", [("2023", 3), ("2024", 5), ("2025", 9)])
    ]


def test_a_year_that_stayed_and_then_rose_once_did_not_keep_rising():
    assert told(reports([5, 90, 5, 5, 5], [5, 5, 50, 5, 5], [5, 5, 5, 49, 5]))["over_years"]["rising"] == []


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


def test_short_term_loans_in_the_first_year_of_the_table_are_not_added_again():
    # LyondellBasell: 588 of long-term debt and 226 of short-term loans, and 816 in the table.
    lines = {**table(816, 893, 2, 2, 644, later=10842), "LongTermDebtCurrent": 588, "ShortTermBorrowings": 226}
    found = told(annual(**lines, LongTermDebtNoncurrent=12124))
    assert found["now"]["due"] == 816 and found["by_year"]["short"] is None
    # A table without them still gets them on top.
    lines = {**table(588, 893, 2, 2, 644, later=10842), "LongTermDebtCurrent": 588, "ShortTermBorrowings": 226}
    found = told(annual(**lines, LongTermDebtNoncurrent=12124))
    assert found["now"]["due"] == 814 and found["by_year"]["short"] == 226


def test_investments_that_are_in_the_cash_already_do_not_count_again():
    # Target: the investments, its stock and the cash are more than all that it can turn into money within a year.
    lines = {"DebtCurrent": 10, "CashAndCashEquivalentsAtCarryingValue": 500, "ShortTermInvestments": 450}
    assert told(annual(**lines, AssetsCurrent=1900, InventoryNet=1200))["now"]["cash"] == 500
    assert told(annual(**lines, AssetsCurrent=2300, InventoryNet=1200))["now"]["cash"] == 950
    assert told(annual(**lines))["now"]["cash"] == 950


def test_the_funds_that_lyondellbasell_marks_twice_count_once():
    lines = {"DebtCurrent": 10, "CashAndCashEquivalentsAtCarryingValue": 500, "MarketableSecuritiesCurrent": 450}
    assert due.debt_due(annual(**lines), 1489393, YEAR_END, None)["now"]["cash"] == 500
    assert due.debt_due(annual(**lines), 1, YEAR_END, None)["now"]["cash"] == 950


def test_other_loans_come_on_top_where_no_figure_has_all_of_them():
    lines = {"LongTermDebtCurrent": 100, "OtherShortTermBorrowings": 30, "LiabilitiesCurrent": 900}
    # Charter has nothing else, and NextEra has commercial paper too.
    assert told(annual(**lines))["now"]["due"] == 130
    assert told(annual(**lines, CommercialPaper=50))["now"]["due"] == 180
    # Delta's fuel card
    assert (
        told(annual(LongTermDebtCurrent=2981, ShortTermNonBankLoansAndNotesPayable=1100, LiabilitiesCurrent=33575))[
            "now"
        ]["due"]
        == 4081
    )
    # Linde's total has them already, and so has Pfizer's.
    assert told(annual(**lines, CommercialPaper=50, ShortTermBorrowings=80))["now"]["due"] == 180
    assert told(annual(**lines, CommercialPaper=50, DebtCurrent=180))["now"]["due"] == 180
    # Apple gave the same commercial paper under both names.
    assert told(annual(**lines, CommercialPaper=30))["now"]["due"] == 130


def test_a_line_of_credit_counts_only_if_it_is_in_every_report():
    # IDEXX repeats what it borrowed. Others name the size of a credit line once.
    now = annual(LongTermDebtCurrent=75, LinesOfCreditCurrent=398, LiabilitiesCurrent=1149)
    assert told(now)["now"]["due"] == 75
    before = [fact("LinesOfCreditCurrent", 250, date(y, 12, 31), date(y + 1, 2, 1)) for y in range(2020, 2025)]
    assert told(before + now)["now"]["due"] == 473


def test_a_loan_against_customers_bills_is_not_taken_for_one_due_soon():
    # The name says nothing about when it is due. At Olin that is in two years.
    tag = "TransfersAccountedForAsSecuredBorrowingsAssociatedLiabilitiesCarryingAmount"
    assert told(annual(LongTermDebtCurrent=110, LiabilitiesCurrent=900, **{tag: 340}))["now"]["due"] == 110


def test_a_loan_that_may_be_due_soon_is_named_and_the_cash_is_not_said_to_cover_the_debt():
    unsure, cash = {due.UNSURE[0]: 340}, {"CashAndCashEquivalentsAtCarryingValue": 200}
    lines = {"LongTermDebtCurrent": 110, "LiabilitiesCurrent": 900, **unsure, **cash}

    def said(**more):
        now = told(annual(**(lines | more)), 50)["now"]
        return now["due"], now["perhaps"], now["covered"]

    assert said() == (110, 340, None)
    # OPENLANE gives a zero for its short-term loans, which says nothing about this one.
    assert said(ShortTermBorrowings=0) == (110, 340, None)
    # At American Electric Power the short-term loans have it.
    assert said(ShortTermBorrowings=400) == (510, None, "neither")
    # What the cash does not cover without it stays so.
    assert said(CashAndCashEquivalentsAtCarryingValue=20) == (110, 340, "neither")
    # MetLife names no current liabilities, and means what it owes for the shares it lent.
    insurer = {t: v for t, v in lines.items() if t != "LiabilitiesCurrent"}
    assert told(annual(**insurer), 50)["now"]["perhaps"] is None
    # Olin's table has it in its third year.
    assert said(**table(110, 0, 340, 0, 0, later=500)) == (110, None, "cash")


def test_a_bank_loan_given_as_a_line_of_credit_counts_with_the_convertible_notes():
    # Dropbox
    before = [fact("LinesOfCreditCurrent", 10, date(y, 12, 31), date(y + 1, 2, 1)) for y in range(2020, 2025)]
    lines = {"LinesOfCreditCurrent": 15, "LongTermLineOfCredit": 1434, "LiabilitiesCurrent": 1900}
    found = told(before + annual(**lines, ConvertibleDebtCurrent=695))
    assert (found["now"]["due"], found["notes"]) == (710, False)
    # Without a part that is due soon, all of the debt has both loans.
    known = due.otherwise(annual(LongTermLineOfCredit=1434, ConvertibleDebtNoncurrent=690), 1)
    assert (known["debt"], known["kind"]) == (2124, "all")


def test_the_next_annual_report_is_not_called_a_quarterly_one():
    newer = [fact(t, v, date(2026, 12, 31), date(2027, 2, 1)) for t, v in {"Assets": 1000, "DebtCurrent": 7}.items()]
    found = told(annual(DebtCurrent=5) + newer)["now"]
    assert (found["due"], found["quarterly"]) == (7, False)


def test_short_term_loans_count_beside_a_zero_for_all_debt():
    assert told(annual(DebtCurrent=0, ShortTermBankLoansAndNotesPayable=4))["now"]["due"] == 4  # Domo
    # NXP gives the size of its programme as commercial paper, so that does not count.
    assert told(annual(DebtCurrent=50, CommercialPaper=200))["now"]["due"] == 50


def test_a_larger_figure_for_other_loans_is_the_sum_of_all():
    # The Tennessee Valley Authority: 1,022 of bonds and 73 of notes make the 1,095 under the other name.
    lines = {"LongTermDebtCurrent": 1022, "ShortTermBorrowings": 73, "OtherShortTermBorrowings": 1095}
    assert told(annual(**lines, Assets=60000))["now"]["due"] == 1095


def test_short_term_notes_count_beside_convertible_ones():
    # Datavault
    lines = {"ConvertibleNotesPayableCurrent": 0, "ShortTermBorrowings": 1.5, "LiabilitiesCurrent": 40}
    assert told(annual(**lines))["now"]["due"] == 1.5


def yearly(changed=None):
    """Five annual reports. Each also gives the year before, where `changed` can say something else."""
    facts = []
    for year in range(2021, 2026):
        own = {"Assets": 1000, "LongTermDebtCurrent": year - 2000, "CashAndCashEquivalentsAtCarryingValue": 50}
        again = own | {"LongTermDebtCurrent": year - 2001} | (changed or {}).get(year - 1, {})
        for end, lines in ((year, own | (changed or {}).get(("first", year), {})), (year - 1, again)):
            own_name = {"accession": f"0000000001-{year - 1999}-000001"}
            facts += [fact(t, v, date(end, 12, 31), date(year + 1, 2, 1), **own_name) for t, v in lines.items()]
    return facts


def back(changed):
    return {r["date"][:4]: (r["due"], r["cash"]) for r in told(yearly(changed))["over_years"]["reports"]}


def test_a_year_is_told_as_its_own_report_gave_it():
    # PPL sold a business in 2021, and its next report left the debt of that business out for the year before.
    sold = back({2022: {"LongTermDebtCurrent": 9, "CashAndCashEquivalentsAtCarryingValue": 30}})
    assert sold["2022"] == (22, 50) and sold["2024"] == (24, 50)


def test_a_mistake_in_a_first_report_is_not_kept():
    unit = back({("first", 2022): {"LongTermDebtCurrent": 22000}})
    assert unit["2022"] == (22, 50)  # Vertex had it in another unit
    zero = back({("first", 2022): {"LongTermDebtCurrent": 0}, 2022: {"LongTermDebtCurrent": 22}})
    assert zero["2022"] == (22, 50)  # Morgan Stanley filled it in a year later


def test_debt_that_a_later_report_has_under_two_names_is_not_added_up():
    # Howmet
    first, later = {"LongTermDebtCurrent": 1003}, {"LongTermDebtCurrent": 1034}
    both = {"ShortTermBorrowings": 1034}
    assert back({("first", 2022): first | both, 2022: later | both})["2022"] == (1034, 50)


def renamed(before=30, now=45, tag="NotesPayableCurrent", **more):
    """A quarterly report repeats the balance of the year's end, here under another official name."""
    filed = date(2026, 11, 1)
    old = fact(tag, before, YEAR_END, filed, form="10-Q")
    return [old, *quarter(**{tag: now}, CashAndCashEquivalentsAtCarryingValue=99, **more)]


def test_debt_due_that_got_another_official_name():
    year = annual(**table(30, 20, 30, 40, 50, later=60), DebtCurrent=30)
    now = told(year + renamed())["now"]  # Oracle
    assert (now["due"], now["date"], now["quarterly"], now["newer"]) == (45, "2026-09-30", True, None)
    # Another amount on the same day is another line, and so is a name that says nothing of loans.
    for other in (renamed(before=29), renamed(tag="OtherLiabilitiesCurrent"), renamed(tag="LongTermNotesNoncurrent")):
        now = told(year + other)["now"]
        assert (now["due"], now["date"], now["newer"]) == (30, "2025-12-31", "2026-09-30")


def test_two_lines_that_were_empty_are_only_the_same_if_nothing_else_is_due():
    year = annual(**table(0, 20, 30, 40, 50, later=60), DebtCurrent=0)
    assert told(year + renamed(before=0, now=40, tag="SecuredDebtCurrent"))["now"]["due"] == 40  # Biogen
    more = renamed(before=0, now=40, tag="SecuredDebtCurrent", CommercialPaper=5)
    assert told(year + more)["now"]["date"] == "2025-12-31"
    two = renamed(before=0, now=40, tag="SecuredDebtCurrent") + renamed(before=0, now=7, tag="OtherNotesPayableCurrent")
    assert told(year + two)["now"]["date"] == "2025-12-31"


def test_a_figure_under_the_usual_name_comes_first():
    year = annual(**table(30, 20, 30, 40, 50, later=60), DebtCurrent=30)
    assert told(year + renamed(DebtCurrent=50))["now"]["due"] == 50
