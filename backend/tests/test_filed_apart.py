"""Accounts that a company sends as a file of their own, exhibit 13."""

from types import SimpleNamespace

import pytest

from app import filed, footnotes

INDEX = """<table class="tableFile"><tr><th>Seq</th><th>Document</th><th>Type</th></tr>
<tr><td>1</td><td><a href="/ix?doc=/Archives/edgar/data/1/2/main.htm">main.htm</a> iXBRL</td><td>10-K</td></tr>
<tr><td>2</td><td><a href="/Archives/edgar/data/1/2/ex10.htm">ex10.htm</a></td><td>EX-10.1</td></tr>
<tr><td>5</td><td><a href="/ix?doc=/Archives/edgar/data/1/2/accounts.htm">accounts.htm</a></td><td>EX-13</td></tr>
<tr><td>6</td><td><a href="/Archives/edgar/data/1/2/scan.pdf">scan.pdf</a></td><td>EX-13.2</td></tr></table>"""
MAIN = '<html><body><ix:nonNumeric name="dei:DocumentType">10-K</ix:nonNumeric> See exhibit 13.</body></html>'
MARKED = '<ix:nonFraction name="us-gaap:Assets">5</ix:nonFraction>'
ACCOUNTS = f'<html><head></head><body class="a"><p>Cash</p>{MARKED}</body></html>'


@pytest.fixture
def sec(monkeypatch):
    """`asked` has the pages that were downloaded beside the main one."""
    asked = []
    pages = {"index.htm": INDEX, "accounts.htm": ACCOUNTS}

    def read_page(url):
        asked.append(url)
        return next(p for end, p in pages.items() if url.endswith(end))

    monkeypatch.setattr(filed, "read_page", read_page)
    monkeypatch.setattr(filed, "page_of", lambda filing: filing.page)
    return asked


def report(page, form="10-K"):
    return SimpleNamespace(cik=1, accession_no="0000000001-26-000002", form=form, page=page)


def test_accounts_in_exhibit_13_are_read_with_the_report(sec):
    main, exhibit = filed.with_accounts(report(MAIN))
    assert (main, exhibit) == (MAIN, ACCOUNTS) and sec[1].endswith("/000000000126000002/accounts.htm")
    whole = filed.joined(main, exhibit)
    assert whole.count("<body") == whole.count("</body>") == 1
    assert "See exhibit 13." in whole and "us-gaap:Assets" in whole and "<p>Cash</p>" in whole


@pytest.mark.parametrize(
    ("page", "form"),
    [
        (ACCOUNTS, "10-K"),  # it has its accounts, as nearly every report
        (MAIN, "10-Q"),
        ("<html><body>An old report without marks</body></html>", "10-K"),
    ],
)
def test_nothing_more_is_downloaded_for_other_reports(sec, page, form):
    assert filed.with_accounts(report(page, form)) == (page, "") and not sec
    assert filed.joined(page, "") == page


def test_half_a_report_is_never_taken_for_the_whole(sec, monkeypatch):
    def down(url):
        raise OSError("no network")

    monkeypatch.setattr(filed, "read_page", down)
    with pytest.raises(OSError):
        filed.with_accounts(report(MAIN))


def test_what_the_management_says_is_found_without_numbered_items():
    pages = "".join(
        f"<p>Management Discussion</p><p>Sales grew in our part number {i}, and so did costs.</p>" for i in range(3)
    )
    text = footnotes.discussion(
        "<html><body><p>Management Discussion</p><p>Report of Management</p><p>Notes</p>"
        f"{pages}<p>Report of Management</p><p>We keep good books.</p></body></html>"
    )
    assert text.startswith("Management Discussion") and "number 2" in text and "good books" not in text
    assert footnotes.discussion("<html><body><p>Only a table of contents.</p></body></html>") is None
