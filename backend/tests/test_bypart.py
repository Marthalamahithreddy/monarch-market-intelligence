"""The debt of companies that give it only for their parts, such as Ford and GM with their lenders."""

from datetime import date
from types import SimpleNamespace

import pytest
from test_financials import fact

from app import bypart, newest, pagefacts

CARS, BANK = "f:CompanyExcludingFordCreditMember", "f:FordCreditMember"
SPLIT, KIND = "us-gaap:StatementBusinessSegmentsAxis", "us-gaap:LongtermDebtTypeAxis"
SHEET = [("us-gaap:Assets", None, 289_160), ("us-gaap:DebtCurrent", CARS, 5_550), ("us-gaap:DebtCurrent", BANK, 51_752)]
END = ("us-gaap:LiabilitiesCurrent", None, 114_890)
DUE = "us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipal"
WHEN = ("InNextTwelveMonths", "InYearTwo", "InYearThree", "InYearFour", "InYearFive", "AfterYearFive")
YEARS = {CARS: (5_553, 1_184, 823, 460, 685, 13_500), BANK: (51_806, 30_760, 23_761, 13_194, 11_073, 11_310)}
TABLE = [(DUE + when, part, v) for part, given in YEARS.items() for when, v in zip(WHEN, given, strict=True)]
LATER = [("us-gaap:LongTermDebtNoncurrent", CARS, 16_369), ("us-gaap:LongTermDebtNoncurrent", BANK, 89_665)]


def page(sheet, notes=(), day="2025-12-31", split=SPLIT):
    """A report with its balance sheet and its notes. Each line has a name, the part it is about, and the millions."""
    parts = dict.fromkeys(part for _, part, _ in (*sheet, *notes))
    marks = "".join(
        f'<xbrli:context id="c{i}">'
        + (f'<xbrldi:explicitMember dimension="{split}">{part}</xbrldi:explicitMember>' if part else "")
        + f"<xbrli:instant>{day}</xbrli:instant></xbrli:context>"
        for i, part in enumerate(parts)
    )
    ids = {part: i for i, part in enumerate(parts)}

    def table(lines):
        cells = (
            f'<tr><td><ix:nonFraction contextRef="c{ids[p]}" unitRef="usd" name="{n}" scale="6">{v}</ix:nonFraction>'
            for n, p, v in lines
        )
        return f"<table>{''.join(cells)}</table>"

    usd = '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
    words = "<p>Company excluding Ford Credit and Ford Credit. COMPANY EXCLUDING FORD CREDIT. Ford Credit lends.</p>"
    return f"<html><body><div>{marks}{usd}</div>{words}{table(sheet)}{table(notes)}</body></html>"


ANNUAL = page([*SHEET, END], [*TABLE, *LATER])
QUARTER = page(
    [
        ("us-gaap:Assets", None, 292_484),
        ("us-gaap:CashAndCashEquivalentsAtCarryingValue", None, 22_275),
        ("us-gaap:DebtCurrent", CARS, 4_154),
        ("us-gaap:DebtCurrent", BANK, 49_159),
        ("us-gaap:LiabilitiesCurrent", None, 111_967),
    ],
    day="2026-09-30",
)
REPORTS = {"10-K": ("2026-02-11", ANNUAL), "10-Q": ("2026-10-29", QUARTER)}
YEAR_END = date(2025, 12, 31)
PAID = fact("RepaymentsOfLongTermDebt", 50_303e6, YEAR_END, date(2026, 2, 11), start=date(2025, 1, 1))


@pytest.fixture
def ford(monkeypatch, tmp_path):
    """Ford, with the SEC's data about the whole company. `reports` can be changed, and `asked` has what was opened."""
    company = SimpleNamespace(cik=37996, sic="3711", reports=dict(REPORTS), asked=[])

    def figures(filing):
        company.asked.append(filing.form)
        return pagefacts.read(company.reports[filing.form][1])

    def filings(**_):
        found = [
            SimpleNamespace(filing_date=filed, form=form, accession_no=f"0000037996-26-{form}", period_of_report=None)
            for form, (filed, _) in reversed(company.reports.items())
        ]
        return SimpleNamespace(head=lambda n: found[:n])

    def debt(spare=None, paid=PAID):
        facts = [paid]
        for filing in filings().head(4):
            told = (filing.form, date.fromisoformat(filing.filing_date), filing.accession_no)
            facts += pagefacts.as_facts(pagefacts.read(company.reports[filing.form][1])["facts"], *told)
        return newest.debt_by_part(company, facts, YEAR_END, spare)

    monkeypatch.setattr(newest, "SAVED", tmp_path / "changes")
    monkeypatch.setattr(newest.reading, "figures", figures)
    company.get_filings, company.debt = filings, debt
    return company


def test_the_debt_of_both_parts_is_added_up(ford):
    found = ford.debt()
    now = found["now"]
    assert (now["due"], now["date"], now["quarterly"], now["cash"]) == (53_313e6, "2026-09-30", True, 22_275e6)
    assert [(y["until"][:4], y["amount"]) for y in found["by_year"]["years"]] == [
        ("2026", 57_359e6),
        ("2027", 31_944e6),
        ("2028", 24_584e6),
        ("2029", 13_654e6),
        ("2030", 11_758e6),
    ]
    assert (found["by_year"]["later"], found["by_year"]["rest"], found["by_year"]["date"]) == (
        24_810e6,
        None,
        "2025-12-31",
    )
    assert [(p["name"], p["lends"], p["due"], p["years"][1], p["later"]) for p in found["parts"]] == [
        ("Company excluding Ford Credit", False, 4_154e6, 1_184e6, 13_500e6),
        ("Ford Credit", True, 49_159e6, 30_760e6, 11_310e6),
    ]


def test_a_lenders_debt_is_not_held_against_the_cash(ford):
    assert ford.debt(spare=99e9)["now"]["covered"] is None


def test_two_parts_that_do_not_lend_are_like_any_other_company(ford):
    for form, (filed, text) in REPORTS.items():
        ford.reports[form] = (filed, text.replace(BANK, "f:BoatsMember").replace(CARS, "f:CarsMember"))
    found = ford.debt(spare=40e9)
    assert [(p["name"], p["lends"]) for p in found["parts"]] == [("Cars", False), ("Boats", False)]
    assert found["now"]["covered"] == "year"


def test_a_table_under_own_names_counts_as_the_official_one(ford):
    # GM
    own = "gm:LongtermDebtandFinanceLeaseObligationsMaturitiesRepaymentsofPrincipal"
    text = ANNUAL.replace(f"{DUE}InNext", "gm:LongtermDebtandFinanceLeaseObligationsRepaymentsofPrincipalinNext")
    ford.reports["10-K"] = ("2026-02-11", text.replace(f"{DUE}In", f"{own}in").replace(f"{DUE}After", f"{own}after"))
    assert [y["amount"] for y in ford.debt()["by_year"]["years"]][:2] == [57_359e6, 31_944e6]


def test_the_annual_report_answers_if_the_company_is_split_in_another_way_since(ford):
    ford.reports["10-Q"] = ("2026-10-29", QUARTER.replace(BANK, "f:FordBankMember"))
    now = ford.debt()["now"]
    assert (now["due"], now["date"], now["newer"]) == (57_359e6, "2025-12-31", "2026-09-30")


def test_without_a_table_for_each_part_only_what_is_due_soon_is_told(ford):
    ford.reports["10-K"] = ("2026-02-11", page([*SHEET, END], [line for line in TABLE if line[1] == BANK] + LATER))
    found = ford.debt()
    assert found["now"]["due"] == 53_313e6
    assert found["by_year"] is None
    assert [p["years"] for p in found["parts"]] == [None, None]


def read(text):
    return [p["name"] for p in pagefacts.read(text)["parts"]]


def test_only_parts_on_the_balance_sheet_count():
    assert read(ANNUAL) == ["Company excluding Ford Credit", "Ford Credit"]
    assert read(page([SHEET[0], END], [*SHEET[1:], *TABLE])) == []  # a note can leave a part out
    assert read(page([*SHEET[:2], END], TABLE)) == []  # one part alone is not the whole company
    assert read(page([*SHEET[:1], END, *SHEET[1:]], TABLE)) == []  # not among what is due within a year
    assert read(page([*SHEET, END], TABLE, split=KIND)) == []  # bonds and notes are no parts of a company
    assert read(ANNUAL.replace(BANK, "us-gaap:VariableInterestEntityPrimaryBeneficiaryMember")) == []


def test_a_sum_that_cannot_be_right_is_not_shown(ford):
    ford.reports["10-Q"] = ("2026-10-29", QUARTER.replace(">111967<", ">40000<"))
    assert ford.debt() is None


def test_a_loan_of_the_whole_company_would_be_missing_from_the_sum_of_its_parts(ford):
    more = ("us-gaap:ShortTermBorrowings", None, 900)
    ford.reports["10-Q"] = ("2026-10-29", page([*SHEET, more, END], day="2026-09-30"))
    assert ford.debt() is None


def test_no_report_is_opened_for_a_company_that_pays_back_no_debt(ford):
    little = fact("RepaymentsOfLongTermDebt", 1e6, YEAR_END, date(2026, 2, 11), start=date(2025, 1, 1))
    assert ford.debt(paid=little) is None
    ford.sic = "6022"  # a bank
    assert ford.debt() is None
    assert ford.asked == []


def test_a_company_without_parts_has_only_its_newest_report_opened(ford):
    ford.reports["10-Q"] = ("2026-10-29", page([SHEET[0], END], day="2026-09-30"))
    assert ford.debt() is None
    assert ford.asked == ["10-Q"]


def test_a_report_that_cannot_be_read_leaves_the_rest_as_it_is(ford, monkeypatch):
    monkeypatch.setattr(newest.reading, "figures", lambda filing: 1 / 0)
    assert ford.debt() is None


@pytest.mark.parametrize(
    ("part", "text", "name"),
    [
        ("gm:GmFinancialMember", "GM Financial is GM Financial, not Gm financial", "GM Financial"),
        ("gm:AutomotiveMember", "automotive and automotive", "Automotive"),
        ("f:FordCreditMember", "FORD CREDIT, FORD CREDIT and Ford Credit", "Ford Credit"),
        ("co:USLLCMember", "USLLC", "USLLC"),
        ("co:FinancialServicesMember", "", "Financial Services"),
    ],
)
def test_a_part_is_named_as_the_report_writes_it(part, text, name):
    assert bypart._name(part, text) == name
