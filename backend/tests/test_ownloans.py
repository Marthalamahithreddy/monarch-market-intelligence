"""Loans that a company marks with a name of its own."""

import lxml.html
import pytest

from app import ownloans

OWN = "wtrg:LoansPayableCurrentNotIncludedInCurrentPortionOfLongTermDebt"
ASSETS, END = ("Total assets", "us-gaap:Assets", 900), ("Total current liabilities", "us-gaap:LiabilitiesCurrent", 300)
LOAN = ("Loans payable", OWN, 150)


def read(*lines, notes=()):
    """A balance sheet with this year's and last year's amounts, and amounts in the notes below it."""

    def cell(name, amount, year):
        return f'<td><ix:nonFraction contextRef="c{year}" name="{name}" scale="6">{amount}</ix:nonFraction></td>'

    days = "".join(
        f'<xbrli:context id="c{y}"><xbrli:period><xbrli:instant>{y}-12-31</xbrli:instant></xbrli:period>'
        "</xbrli:context>"
        for y in (2025, 2024)
    )

    def rows(given):
        return "".join(f"<tr><td>{a}</td>{cell(n, v, 2025)}{cell(n, v + 7, 2024)}</tr>" for a, n, v in given)

    page = f"<html><body><div>{days}</div><table>{rows(lines)}</table><table>{rows(notes)}</table></body></html>"
    return [(x["name"], x["amount"], x["date"]) for x in ownloans.own_loans(lxml.html.document_fromstring(page))]


def test_a_loan_that_the_official_names_lack_is_found():
    assert read(ASSETS, LOAN, END) == [("Loans payable", 150e6, "2025-12-31")]


def test_an_official_name_can_say_more_than_the_words_beside_the_amount():
    # OPENLANE
    words = "Obligations collateralized by finance receivables"
    name = "us-gaap:TransfersAccountedForAsSecuredBorrowingsAssociatedLiabilitiesCarryingAmount"
    assert read(ASSETS, (words, name, 150), END) == [(words, 150e6, "2025-12-31")]


def test_a_loan_that_the_notes_give_under_an_official_name_is_known():
    assert read(ASSETS, LOAN, END, notes=[("Short-term debt", "us-gaap:ShortTermBorrowings", 150)]) == []


@pytest.mark.parametrize(
    "line",
    [
        ("Accounts and notes payable", "co:AccountsAndNotesPayable", 50),
        ("Accrued interest on debt", "co:AccruedInterestDebt", 50),
        ("Supplier financing notes", "co:SupplierNotes", 50),
        ("Loans payable", OWN, 0),
        ("Commercial paper", "us-gaap:CommercialPaper", 50),
        ("Dividends payable", "co:DividendsOwed", 50),
    ],
)
def test_what_is_no_loan_or_known_is_left_out(line):
    assert read(ASSETS, line, END) == []


def test_only_what_stands_among_the_current_liabilities_counts():
    # A utility lists its equity and its long-term debt first. Loans to others are among the assets.
    lent = ("Loans to customers", "co:CustomerLoans", 40)
    bonds = ("First mortgage bonds", "co:MortgageBonds", 500)
    equity = ("Total equity", "us-gaap:StockholdersEquity", 200)
    later = ("Term loans", "co:TermLoans", 70)
    long_term = ("Long-term debt, excluding current portion", "co:DebtCarryingAmountNoncurrent", 500)
    assert read(lent, ASSETS, bonds, equity, long_term, LOAN, END, later) == [("Loans payable", 150e6, "2025-12-31")]


def test_a_report_without_current_liabilities_says_nothing():
    assert read(ASSETS, LOAN) == []


def test_the_balance_sheet_decides_where_an_official_name_says_nothing():
    tag = "us-gaap:TransfersAccountedForAsSecuredBorrowingsAssociatedLiabilitiesCarryingAmount"
    note = ("Collateralized note payable", tag, 402)
    paper = ("Commercial paper", "us-gaap:CommercialPaper", 1394)
    assert read(ASSETS, paper, note, END) == [("Collateralized note payable", 402e6, "2025-12-31")]
    # Olin only names it in the notes to its accounts.
    assert read(ASSETS, paper, END, notes=[note]) == []


def test_a_sum_of_what_is_counted_already_is_known():
    # Coca-Cola's loans and notes payable are its commercial paper and its other short-term loans.
    whole = ("Loans and notes payable", "us-gaap:NotesAndLoansPayable", 1551)
    parts = [
        ("Commercial paper", "us-gaap:CommercialPaper", 1495),
        ("Other loans", "us-gaap:OtherShortTermBorrowings", 56),
    ]
    assert read(ASSETS, whole, END, notes=parts) == []
