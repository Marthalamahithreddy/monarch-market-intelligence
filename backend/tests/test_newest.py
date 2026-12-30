"""What the SEC's data lacks is read from the reports themselves."""

from datetime import date
from types import SimpleNamespace

import pytest
from test_financials import fact

from app import newest, pagefacts, parts

PAGE = """<html><body><div>
<xbrli:context id="day"><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:context id="quarter"><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate>
<xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="part"><xbrli:entity><xbrli:segment><xbrldi:explicitMember dimension="us-gaap:Axis">co:Part
</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:instant>2026-09-30</xbrli:instant>
</xbrli:period></xbrli:context>
<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
<xbrli:unit id="each"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure>
</xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator>
</xbrli:divide></xbrli:unit></div>
<ix:nonFraction contextRef="day" unitRef="usd" name="us-gaap:Assets" scale="9" decimals="-8">33.9</ix:nonFraction>
<ix:nonFraction contextRef="day" unitRef="usd" name="us-gaap:Assets" scale="6" decimals="-5">33,948.2</ix:nonFraction>
<ix:nonFraction contextRef="part" unitRef="usd" name="us-gaap:Assets" scale="6" decimals="-5">12</ix:nonFraction>
<ix:nonFraction contextRef="quarter" unitRef="usd" name="us-gaap:NetIncomeLoss" scale="6" sign="-">5</ix:nonFraction>
<ix:nonFraction contextRef="quarter" unitRef="each" name="us-gaap:EarningsPerShareDiluted">0.25</ix:nonFraction>
<ix:nonFraction contextRef="day" unitRef="usd" name="us-gaap:ShortTermBorrowings"
format="ixt:fixed-zero">no</ix:nonFraction>
<ix:nonFraction contextRef="day" unitRef="usd" name="co:OwnName" scale="6">9</ix:nonFraction>
</body></html>"""


def test_a_page_gives_the_figures_the_way_the_secs_data_does():
    found = {(f["concept"], f["unit"], f["start"], f["end"]): f["value"] for f in pagefacts.read(PAGE)["facts"]}
    assert found == {
        ("us-gaap:Assets", "USD", None, "2026-09-30"): 33948.2e6,  # the more exact of the two
        ("us-gaap:NetIncomeLoss", "USD", "2026-07-01", "2026-09-30"): -5e6,
        ("us-gaap:EarningsPerShareDiluted", "USD/shares", "2026-07-01", "2026-09-30"): 0.25,
        ("us-gaap:ShortTermBorrowings", "USD", None, "2026-09-30"): 0.0,
    }


def report(filed, form="10-Q", ended="2026-09-30"):
    return SimpleNamespace(filing_date=filed, form=form, accession_no=f"0-{filed}", period_of_report=ended)


@pytest.fixture
def company(monkeypatch, tmp_path):
    """Evergy: the SEC's data ends with the report of May, and two were filed since."""
    asked = []

    def figures(filing):
        asked.append(filing.filing_date)
        return pagefacts.read(PAGE) | {"own_loans": [{"name": "Loans payable", "amount": 1.0, "date": "2026-09-30"}]}

    monkeypatch.setattr(newest, "SAVED", tmp_path / "changes")
    monkeypatch.setattr(newest.reading, "figures", figures)
    filings = [report("2026-11-05"), report("2026-08-06", ended="2026-06-30"), report("2026-05-07", ended="2026-03-31")]
    recent = SimpleNamespace(head=lambda n: filings[:n])
    return SimpleNamespace(cik=1, asked=asked, filings=filings, get_filings=lambda **_: recent)


def test_reports_that_the_secs_data_lacks_are_read_once(company):
    known = [fact("Assets", 1, date(2026, 3, 31), date(2026, 5, 7), form="10-Q")]
    found = newest.missing(company, known)
    assert company.asked == ["2026-11-05", "2026-08-06"]
    assert {(f.form_type, f.filing_date, f.accession) for f in found} == {
        ("10-Q", date(2026, 11, 5), "0-2026-11-05"),
        ("10-Q", date(2026, 8, 6), "0-2026-08-06"),
    }
    newest.missing(company, known)
    assert len(company.asked) == 2  # saved


def test_nothing_is_read_if_the_secs_data_is_complete(company):
    # Something else that was filed later, such as a proxy statement, does not make it complete.
    late = fact("Assets", 1, date(2026, 9, 30), date(2026, 12, 1), form="8-K")
    assert newest.missing(company, [late]) == []
    assert newest.missing(company, [late, fact("Assets", 1, date(2026, 9, 30), date(2026, 11, 5), form="10-Q")]) == []
    assert company.asked == []


def test_a_report_that_cannot_be_read_leaves_the_rest_as_it_is(company, monkeypatch):
    monkeypatch.setattr(newest.reading, "figures", lambda filing: 1 / 0)
    assert newest.missing(company, [fact("Assets", 1, date(2026, 3, 31), date(2026, 5, 7), form="10-Q")]) == []


def test_loans_under_own_names_come_from_the_report_that_says_what_is_due(company):
    annual = {"own_loans": [{"name": "Loans payable", "amount": 2.0, "date": "2025-12-31"}]}
    now = {"quarterly": True, "date": "2026-09-27"}  # the Sunday before the end of the month
    assert [x["amount"] for x in parts._own_loans(company, annual, now)] == [1.0]
    assert [x["amount"] for x in parts._own_loans(company, annual, {**now, "quarterly": False})] == [2.0]
    company.filings.clear()
    assert [x["amount"] for x in parts._own_loans(company, annual, now)] == [2.0]
