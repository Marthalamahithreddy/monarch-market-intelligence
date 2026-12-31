"""Companies that will be listed: who is close, who only asked, and who does not belong on the list."""

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from app import feeds, listings, market, soon

TODAY = date(2026, 12, 31)
WANTS = "We have applied to list our common stock on the "


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (WANTS + "Nasdaq Capital Market (“Nasdaq”), under the symbol “EARS.” If", ("Nasdaq", "EARS")),
        (WANTS + "Nasdaq Global Market under the symbol “CNDR . ” We expect", ("Nasdaq", "CNDR")),
        (
            "We intend to apply to have our common stock listed on the NYSE American LLC (“NYSE American”), under the "
            "symbol “SOTR”.",
            ("NYSE American", "SOTR"),
        ),
        (
            "We intend to apply to list our stock on the New York Stock Exchange American (“NYSE American”) and NYSE "
            "Texas, Inc. (“NYSE Texas”) under the symbol “KATX.”",
            ("NYSE American", "KATX"),
        ),
        (WANTS + "New York Stock Exchange under the symbol “CORE.”", ("NYSE", "CORE")),
        (WANTS + "Nasdaq Global Market (“Nasdaq”) under the symbol “[●]”, in reliance on", ("Nasdaq", None)),
        ("Our Common Shares are listed on NYSE American under the symbol “MDRN.”", (None, None)),  # it trades already
        ("we intend to apply for quotation of our Common Stock on the OTCQB under the symbol “AUPH”.", (None, None)),
        ("The Winning ETF. " + WANTS + "Nasdaq under the symbol “WINK.”", (None, None)),
        ("", (None, None)),
    ],
)
def test_the_exchange_and_the_ticker_it_wants(text, expected):
    found = soon.read(text)
    assert (found["exchange"], found["symbol"]) == expected


@pytest.mark.parametrize(
    ("words", "prices"),
    [
        ("We expect a price between $10.00 and $12.00 per share.", (10, 12)),
        ("will be between US$4.00 per ordinary share and US$6.00 per ordinary share", (4, 6)),
        ("will be between $ and $ per share", (None, None)),
        ("between $[●] and $[●]", (None, None)),
        ("options with prices between $1.00 and $250.00", (None, None)),
    ],
)
def test_the_price_it_expects(words, prices):
    found = soon.read(WANTS + "Nasdaq under the symbol “ABC”. " + words)
    assert (found["low"], found["high"]) == prices


def table(*rows: tuple) -> pd.DataFrame:
    lines = [(c, f"Company {c}", form, day, f"{c}-{i}") for i, (c, form, day) in enumerate(rows)]
    return pd.DataFrame(lines, columns=["cik", "company", "form", "filing_date", "accession_number"])


def test_who_is_a_candidate():
    found = soon.candidates(
        table(
            (1, "S-1", "2026-12-01"),
            (1, "S-1/A", "2026-12-20"),
            (2, "F-1", "2026-10-10"),  # long ago, but it registered with an exchange
            (2, "8-A12B", "2026-12-28"),
            (3, "S-1", "2026-10-01"),  # long ago, and nothing since
            (4, "S-1", "2026-12-01"),
            (4, "8-A12B", "2026-12-10"),
            (4, "424B4", "2026-12-12"),  # it sold its shares
            (5, "S-1", "2026-12-01"),
            (5, "RW", "2026-12-15"),  # it took the request back
            (6, "S-1", "2026-12-01"),
            (6, "10-Q", "2026-11-10"),  # it was traded before
            (7, "8-A12B", "2026-12-20"),  # a new kind of security
            (8, "S-1", "2026-11-20"),
            (8, "RW", "2026-11-25"),
            (8, "S-1", "2026-12-20"),  # it asked again
        ),
        TODAY,
    )
    assert [(c["cik"], c["id"], c["first"], c["registered"]) for c in found] == [
        (1, "1-1", "2026-12-01", None),
        (2, "2-2", "2026-10-10", "2026-12-28"),
        (8, "8-15", "2026-11-20", None),
    ]


@pytest.fixture
def sec(monkeypatch):
    """`asked` lists the requests that were read."""
    ago = lambda days: (date.today() - timedelta(days=days)).isoformat()  # noqa: E731
    asked = []
    kinds = {"A": ("company", "Nasdaq"), "B": ("shell", None), "C": ("company", None), "D": ("company", "NYSE")}
    found = [
        {"id": "A", "cik": 1, "name": "ALPHA CO", "first": ago(9), "newest": ago(3), "registered": None},
        {"id": "B", "cik": 2, "name": "Blank", "first": ago(9), "newest": ago(3), "registered": None},
        {"id": "C", "cik": 3, "name": "Outside", "first": ago(9), "newest": ago(3), "registered": None},
        {"id": "D", "cik": 4, "name": "Delta", "first": ago(50), "newest": ago(4), "registered": ago(1)},
        {"id": "D", "cik": 5, "name": "Delta Sub", "first": ago(50), "newest": ago(4), "registered": ago(1)},
        {"id": "E", "cik": 6, "name": "Broken", "first": ago(9), "newest": ago(3), "registered": None},
    ]

    def judge(c):
        asked.append(c["id"])
        if c["id"] == "E":
            raise OSError("no network")
        kind, exchange = kinds[c["id"]]
        rest = {"industry": None, "symbol": None, "low": None, "high": None, "url": "u"}
        return {**c, **rest, "kind": kind, "exchange": exchange}

    monkeypatch.setattr(soon, "sec_identity", lambda: "a@b.c")
    monkeypatch.setattr(soon, "filings", lambda *_: None)
    monkeypatch.setattr(soon, "candidates", lambda *_: found)
    monkeypatch.setattr(soon, "_judge", judge)
    monkeypatch.setattr("edgar.set_identity", lambda _: None)
    soon._companies.clear()
    yield asked, found
    soon._companies.clear()


def test_the_closest_come_first_and_each_request_once(sec):
    got = soon.view()
    assert [(i["name"], i["exchange"], bool(i["registered"])) for i in got["items"]] == [
        ("Delta", "NYSE", True),
        ("Alpha Co", "Nasdaq", False),
    ]
    assert (got["near"], got["unread"]) == (1, 1)


def test_a_request_is_read_once_and_the_next_step_is_still_seen(sec):
    asked, found = sec
    soon.view()
    soon._companies.clear()
    found[0]["registered"] = date.today().isoformat()
    assert soon.view()["near"] == 2 and sorted(set(asked)) == ["A", "B", "C", "D", "E"]
    assert asked.count("A") == 1 and asked.count("E") == 2


def test_an_old_copy_shows_nobody_who_waited_too_long(sec, monkeypatch):
    soon.view()
    soon._companies.clear()
    path = feeds.SAVED / "soon.json"
    saved = json.loads(path.read_text())
    for c in saved["all"]:
        c |= {"first": "2026-01-01", "registered": c["registered"] and "2026-01-05"}
    path.write_text(json.dumps(saved))

    def down(*_):
        raise OSError("no network")

    monkeypatch.setattr(soon, "filings", down)
    assert soon.view()["items"] == []
    assert not next(f for f in feeds.status() if f["name"] == listings.FEED)["working"]


def test_without_an_sec_contact_it_says_what_to_do(monkeypatch):
    monkeypatch.setattr(soon, "sec_identity", lambda: None)
    with pytest.raises(market.DataUnavailable, match="Settings"):
        soon.view()
