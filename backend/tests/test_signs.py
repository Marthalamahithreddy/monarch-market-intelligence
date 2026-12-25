# ruff: noqa: E501
"""The wording in these tests is shortened from real filings."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app import alerts, events, filed, insiders, market, news, portfolio, signs, watchlist

HEAD = "Item 3.01 Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard; Transfer of Listing. "
CHANGE = "Item 4.01 Changes in Registrant’s Certifying Accountant. "
END = " Item 9.01 Financial Statements and Exhibits."
BELOW = (
    "On May 1, 2026, the Company received a notice from The Nasdaq Stock Market LLC that it is not in compliance with "
    "Listing Rule 5550(a)(2), because its closing bid price was below $1.00 for 30 business days."
)
VOLUNTARY = (
    "On November 19, 2025, the Company notified the New York Stock Exchange of its intention to voluntarily withdraw the "
    "listing of its common stock from the NYSE and transfer the listing to The Nasdaq Stock Market LLC."
)
BOUGHT = (
    "In connection with the consummation of the Merger, the Company requested that Nasdaq suspend trading of the shares "
    "and file a Form 25 to delist them."
)
EXTENDED = (
    "On March 5, 2026, Nasdaq granted the Company an additional 180 days to regain compliance with Listing Rule 5550. If "
    "the price is at least $1.00, Nasdaq will confirm that the Company has regained compliance and the matter will be closed."
)
FIXED = (
    "On May 26, 2026, the Company received notice from Nasdaq that the Company has regained compliance with Listing Rule "
    "5250(c)(1) and that the matter is now closed."
)


@pytest.mark.parametrize(
    ("text", "items", "expected"),
    [
        (BELOW, {"3.01"}, "problem"),
        (VOLUNTARY, {"3.01"}, "moving"),
        (BOUGHT, {"3.01", "5.01"}, "takeover"),
        (EXTENDED, {"3.01"}, "problem"),
        (FIXED, {"3.01"}, "fixed"),
        # Moving down a tier, or leaving an exchange with nowhere to go, is never called ordinary.
        (VOLUNTARY.replace(" and transfer the listing to The Nasdaq Stock Market LLC", ""), {"3.01"}, "unclear"),
        (f"{VOLUNTARY} The Company had received a deficiency letter.", {"3.01"}, "problem"),
        ("The information in Item 8.01 is incorporated by reference into this Item.", {"3.01"}, "unclear"),
    ],
)
def test_a_listing_notice_is_only_harmless_when_the_text_says_so(text, items, expected):
    assert filed.listing(HEAD + text + END, items) == expected


def test_a_notice_that_points_to_the_deal_is_read_with_it():
    pointer = (
        "The information set forth in the Introductory Note is incorporated herein by reference into this Item 3.01."
    )
    text = f"Introductory Note {BOUGHT} {HEAD}{pointer}{END}"
    assert filed.listing(text, {"3.01", "5.01"}) == "takeover"
    assert filed.listing(f"{BELOW} {text}", {"3.01", "5.01"}) == "unclear"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "On October 24, 2024, Ernst & Young LLP sent the Audit Committee a letter of resignation as auditor.",
            "resigned",
        ),
        ("On June 2, 2026, AOGB notified the Audit Committee of its decision to resign as the auditor.", "resigned"),
        ("The auditor for the year ended December 31, 2025 declined to stand for re-election.", "resigned"),
        ("The Audit Committee dismissed KPMG LLP and engaged Deloitte LLP after a competitive process.", "changed"),
        (
            "The Company dismissed CBIZ CPAs. As previously disclosed in a Form 8-K filed in 2025, Marcum LLP resigned.",
            "changed",
        ),
        (
            "The Committee engaged KPMG LLP. The former auditor did not resign or decline to stand for re-election.",
            "changed",
        ),
        (
            "Delap LLP merged with Aprio, LLP. In connection with the merger, Delap has resigned as the auditor.",
            "merged",
        ),
        # The four below are real filings that were once called resignations.
        (
            "The Company dismissed BF Borgers CPA. There were no disagreements up to the date of resignation.",
            "changed",
        ),
        ("Martinelli Mick was dismissed as the accounting firm. Martinelli Mick ceased operations in 2013.", "changed"),
        (
            "Resignation of independent Registered Public Accounting Firm. The Company notified Fruci of its dismissal.",
            "changed",
        ),
        (
            "The Company filed a Current Report on Form 8-K disclosing that MaloneBailey LLP had resigned. The Board "
            "engaged HKCM CPA with the dismissal of PLS.",
            "changed",
        ),
        (
            "Armanino LLP will resign. Its decision was due to its transition away from providing audit services to "
            "public companies.",
            "stopped",
        ),
        (
            "The Committee dismissed Marcum LLP on June 20. On June 30, 2024, the audit practice of Matsuura was "
            "combined in a transaction with GuzmanGray. On July 19, 2024, Matsuura resigned as auditors.",
            "merged",
        ),
        ("The Company was told that Hudgens CPA had ceased operations, so it resigned as the auditor.", "stopped"),
        # The company closing, or losing this one auditor, is not the audit firm closing.
        ("The Company ceased operations in May. KPMG LLP then resigned as the auditor.", "resigned"),
        ("KPMG LLP resigned and will no longer provide audit services to the Company.", "resigned"),
        # A company can mention an earlier dismissal when its newest auditor walks away.
        (
            "Resignation of Independent Registered Public Accounting Firm. Barzily & Co. notified the Company of its "
            "resignation. PwC was dismissed in July.",
            "resigned",
        ),
    ],
)
def test_an_auditor_that_left_is_told_from_one_that_was_replaced(text, expected):
    padding = " There were no disagreements on any matter of accounting principles or practices in either year."
    assert filed.auditor(CHANGE + text + padding + END) == expected


REPORT = "Report of Independent Registered Public Accounting Firm We have audited the balance sheets. {} We have served as the auditor since 2019."


def test_only_the_auditors_own_doubt_counts():
    said = "As discussed in Note 1, the Company has recurring losses that raise substantial doubt about its ability to continue."
    assert filed.concern(REPORT.format(said)) == said
    rule = "Management must evaluate whether conditions raise substantial doubt about the ability to continue."
    assert filed.concern(f"{rule} {REPORT.format('In our opinion they are fair.')} {rule}") is None
    settled = "These conditions raise substantial doubt about its future. Management’s plans alleviated the substantial doubt."
    assert filed.concern(REPORT.format(settled)) is None
    none = "We tested the forecasts used in ascertaining that no substantial doubt exists about its future."
    earlier = (
        "The 2023 statements were audited by other auditors, whose report expressed substantial doubt about its future."
    )
    assert filed.concern(REPORT.format(f"{none} {earlier}")) is None
    assert filed.concern(REPORT.format(f"{earlier} {said}")) == said


def test_a_late_notice_gives_the_reason_and_not_the_forms_own_instruction():
    text = (
        "PART III NARRATIVE State below in reasonable detail why Forms 10-K, 10-Q could not be filed within the prescribed "
        "time period. The Company is unable to file its Form 10-Q for the reasons described below. It found errors in how it "
        "recorded a joint venture. PART IV OTHER INFORMATION"
    )
    assert filed._reason(text) == "It found errors in how it recorded a joint venture."


def made(form: str, day: str, items="", found=None, ended="") -> SimpleNamespace:
    return SimpleNamespace(
        form=form, filing_date=day, accession_no=f"{form}-{day}", items=items, report_date=ended, found=found
    )


def said(**words) -> dict:
    kinds = {k: words.pop(k, None) for k in ("listing", "auditor")}
    return {**kinds, "words": words.pop("words", {})}


@pytest.fixture(autouse=True)
def read(monkeypatch):
    monkeypatch.setattr(signs, "understand", lambda f: f.found)


def kinds(filings) -> list[tuple]:
    return [(s["kind"], s["filed"]) for s in signs.collect(filings, 1)[0]]


def test_a_late_report_is_settled_only_by_the_report_it_was_about():
    notice = made("NT 10-Q", "2026-12-04", found=said(), ended="2026-12-04")
    before = made("10-Q", "2026-08-27", ended="2026-07-26")
    assert signs.collect([notice, before], 1)[0][0]["settled"] is None
    wanted = made("10-Q", "2026-12-09", ended="2026-10-25")
    assert signs.collect([notice, before, wanted], 1)[0][0]["settled"]["date"] == "2026-12-09"


def test_ordinary_changes_are_not_signs_and_unread_filings_are_not_called_ordinary():
    ordinary = [
        made("8-K", "2026-01-05", "3.01", said(listing="moving")),
        made("8-K", "2026-01-06", "3.01,5.01", said(listing="takeover")),
        made("8-K", "2026-01-07", "4.01", said(auditor="changed")),
        made("8-K", "2026-01-08", "2.02", None),
    ]
    assert kinds(ordinary) == []
    unread = signs.collect([made("8-K", "2026-01-05", "3.01", None)], 1)[0]
    assert unread[0]["title"] == "Stock exchange notice: read the filing"


def test_a_correction_does_not_repeat_a_sign():
    first = made("8-K", "2026-01-05", "4.02", said())
    assert kinds([first, made("8-K/A", "2026-01-20", "4.02", said())]) == [("restated", "2026-01-05")]
    assert kinds([first, made("8-K", "2026-01-20", "4.02", said())]) == [
        ("restated", "2026-01-20"),
        ("restated", "2026-01-05"),
    ]


def test_an_auditors_doubt_is_settled_by_a_later_report_without_it():
    doubt = made("10-K", "2025-03-01", found=said(words={"concern": "Doubt."}))
    clean = made("10-K", "2026-03-01", found=said(words={"concern": None}))
    assert signs.collect([doubt, clean], 1)[0][0]["settled"]["date"] == "2026-03-01"
    # A report that could not be read settles nothing, and the page says that it was not checked.
    found, complete = signs.collect([doubt, made("10-K", "2026-03-01")], 1)
    assert found[0]["settled"] is None and not complete


def test_a_filing_is_read_once_and_a_failure_is_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(filed, "DB", tmp_path / "f.db")
    pages = iter(["", f"<p>{HEAD}{BELOW}{END}</p>"])
    filing = SimpleNamespace(accession_no="a", form="8-K", items="3.01", html=lambda: next(pages))
    assert filed.understand(filing) is None
    assert filed.understand(filing)["listing"] == "problem"
    assert filed.understand(filing)["listing"] == "problem"  # no third page to read
    assert filed.events_of(filing) == ["Reported a problem with its stock exchange listing"]


TODAY = date.today().isoformat()


@pytest.fixture
def followed(monkeypatch):
    sign = {
        "id": "sign x restated", "filing": "x", "kind": "restated", "title": "Said past results can no longer be relied on",
        "words": "Do not rely on them.", "filed": TODAY, "good": False, "settled": None, "url": "u",
    }  # fmt: skip
    monkeypatch.setattr(signs, "signs", lambda s: {"signs": [sign] if s == "OWN" else []})
    monkeypatch.setattr(portfolio, "held", lambda: ["OWN"])
    monkeypatch.setattr(watchlist, "saved", lambda: (["OWN"], 5))
    monkeypatch.setattr(watchlist, "view", lambda: {"threshold": 5, "stocks": [{"symbol": "OWN"}], "moves": []})
    monkeypatch.setattr(insiders, "alerts_for", lambda *_: [])
    monkeypatch.setattr(alerts, "proved_wrong", lambda _: [])
    monkeypatch.setattr(alerts, "_results", lambda: [])
    filing = {
        "id": "x",
        "symbol": "OWN",
        "form": "8-K",
        "events": ["E"],
        "important": True,
        "accepted": TODAY,
        "url": "u",
    }
    monkeypatch.setattr(events, "view", lambda _: {"reasons": {}, "filings": [filing]})
    monkeypatch.setattr(events, "safe_filings", lambda _: [filing])


def test_a_sign_is_sent_and_listed_once_instead_of_the_plain_filing(followed):
    sent = alerts.pending()
    assert [a["id"] for a in sent] == ["sign x restated"]
    assert "In its own words: Do not rely on them." in sent[0]["text"]
    assert [(i["kind"], i["id"]) for i in news.view()["items"]] == [("sign", "sign x restated")]


def test_signs_that_could_not_be_checked_are_reported(followed, monkeypatch):
    def fail(_):
        raise market.DataUnavailable("down")

    monkeypatch.setattr(signs, "signs", fail)
    assert not news.view()["complete"]
    assert [a["id"] for a in alerts.pending()] == ["x"]  # the plain filing is still sent


def test_old_signs_are_not_news(followed):
    assert signs.since("OWN", (date.today() + timedelta(days=1)).isoformat()) == []


WRAPPED = b"<DOCUMENT>\n<TYPE>8-K\n<SEQUENCE>1\n<FILENAME>a.htm\n<TEXT>\n%s\n</TEXT>\n</DOCUMENT>\n"


@pytest.mark.parametrize(
    ("name", "answer", "alone"),
    [
        ("a.htm", WRAPPED % (b"<p>Words</p>" * 40), True),
        ("a.htm", b"<p>Words</p>" * 40, True),
        ("a.htm", WRAPPED % b"", False),  # an empty page
        ("a.htm", None, False),  # no answer
        ("a.pdf", b"%PDF" * 200, False),
        (None, b"", False),
    ],
)
def test_the_main_page_is_read_alone_or_else_the_whole_filing(monkeypatch, name, answer, alone):
    from edgar import httprequests

    asked = []

    def get(url):
        asked.append(url)
        if answer is None:
            raise OSError("no network")
        return SimpleNamespace(status_code=200, content=answer)

    monkeypatch.setattr(httprequests, "get_with_retry", get)
    filing = SimpleNamespace(cik=7, accession_no="0000000007-26-000001", primary_document=name, html=lambda: "whole")
    text = filed.page_of(filing)
    assert text.strip() == "<p>Words</p>" * 40 if alone else text == "whole"
    page = "https://www.sec.gov/Archives/edgar/data/7/000000000726000001/a.htm"
    assert asked == ([page] if name == "a.htm" else [])
