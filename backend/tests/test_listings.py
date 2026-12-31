import gzip
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

from app import feeds, listings, market

NO_MARKET = "Prior to this offering, there has been no public market for our common stock. "
IPO = (
    NO_MARKET + "The initial public offering price is $17.00 per share. Per share Total Initial public offering price "
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (IPO + "$ 17.00 $ 446,250,000 Underwriting", ("company", 17, 446_250_000)),
        # The words and the table disagree, so neither is trusted.
        (IPO + "$ 16.00 $ 446,250,000 Underwriting", ("company", None, None)),
        (
            "The initial public offering price of our ADSs will be US$5.60 per ADS. Total Public offering price "
            "US$ 5.60 US$ 3,500,000.00",
            ("company", 5.6, 3_500_000),
        ),
        (
            NO_MARKET
            + "The initial public offering price per share is $83.00 . Per share Total Initial public offering "
            "price $ 83.00 $ 81,340,000,000",
            ("company", 83, 81_340_000_000),
        ),
        # Existing owners' shares begin to trade, and none are sold.
        ("This prospectus relates to the resale of shares. " + NO_MARKET, ("company", None, None)),
        ("Public offering price $ 10.00 $ 200,000,000 Sales load(2) $ 0.70 " + NO_MARKET, ("fund", None, None)),
        ("The last reported sale price of our Common Stock was $7.00.", ("other", None, None)),
    ],
)
def test_what_a_prospectus_says(text, expected):
    assert tuple(listings.read(text).values()) == expected


def table(*rows: tuple) -> pd.DataFrame:
    columns = ["cik", "company", "form", "filing_date", "accession_number"]
    lines = [(c, f"Company {c}", form, day, f"{c}-{i}") for i, (c, form, day) in enumerate(rows)]
    return pd.DataFrame(lines, columns=columns)


def test_a_new_company_has_both_filings():
    found = listings.candidates(
        table(
            (1, "8-A12B", "2026-11-01"),
            (1, "424B4", "2026-11-03"),
            (1, "424B4", "2026-12-01"),  # a later sale of more shares
            (2, "424B4", "2026-11-04"),  # already on an exchange
            (3, "8-A12B", "2026-11-05"),  # a new kind of security, without a prospectus
            (4, "8-A12B", "2026-09-20"),
            (4, "424B1", "2026-11-09"),
            (5, "8-A12B", "2026-08-01"),
            (5, "424B4", "2026-08-02"),  # too long ago
            (5, "424B4", "2026-11-20"),
        ),
        date(2026, 10, 1),
    )
    assert [(c["cik"], c["filed"]) for c in found] == [(4, "2026-11-09"), (1, "2026-11-03")]


INDEX = b"""Description:           Master Index of EDGAR Dissemination Feed by Form Type

Form Type   Company Name                                                  CIK         Date Filed  File Name
---------------------------------------------------------------------------------------------------------------
10-K        Old Co                                                        11          2026-10-02  edgar/data/11/0000000011-26-000001.txt
424B4       New  Co, Inc.                                                 12          2026-10-05  edgar/data/12/0000000012-26-000002.txt
424B4/A     Fixed Co                                                      13          2026-10-05  edgar/data/13/0000000013-26-000003.txt
424B45      Odd Co                                                        14          2026-10-05  edgar/data/14/0000000014-26-000004.txt
8-A12B      Caf\xe9 Co                                                       15          2026-10-06  edgar/data/15/0000000015-26-000005.txt
8-A12B/A    Late Co                                                       16          2026-10-06  edgar/data/16/0000000016-26-000006.txt
"""  # noqa: E501


def test_only_the_wanted_lines_of_the_long_list_are_kept():
    rows = listings.read_index(gzip.compress(INDEX), ("424B4", "8-A12B"))
    assert rows.to_numpy().tolist() == [
        ["424B4", "New Co, Inc.", 12, "2026-10-05", "0000000012-26-000002"],
        ["8-A12B", "Caf\xe9 Co", 15, "2026-10-06", "0000000015-26-000005"],
    ]


@pytest.mark.parametrize("answer", [b"", gzip.compress(b""), b"not a packed file"])
def test_a_list_that_cannot_be_read_is_asked_for_the_other_way(monkeypatch, answer):
    import edgar
    from edgar import httprequests

    table = pd.DataFrame({"form": ["424B4"], "cik": [1]})
    monkeypatch.setattr(httprequests, "get_with_retry", lambda _: SimpleNamespace(status_code=200, content=answer))
    monkeypatch.setattr(httprequests, "inspect_response", lambda _: None)

    class Found:
        data = SimpleNamespace(to_pandas=lambda: table)

        def __len__(self):
            return 1

    monkeypatch.setattr(edgar, "get_filings", lambda **_: Found())
    listings._quarter.clear()
    assert listings._quarter(2026, 4) is table
    monkeypatch.setattr(edgar, "get_filings", lambda **_: None)
    listings._quarter.clear()
    assert listings._quarter(2026, 4).empty
    listings._quarter.clear()


@pytest.mark.parametrize(
    ("words", "short"),
    [
        ("Services-Prepackaged Software", "Prepackaged Software"),
        ("Biological Products, (No Diagnostic Substances)", "Biological Products"),
        ("", None),
        (None, None),
    ],
)
def test_the_industry_in_plain_words(words, short):
    assert listings.industry(words) == short


def prices(close: list, splits: list | None = None, start: str = "2026-11-03") -> pd.DataFrame:
    days = pd.bdate_range(start, periods=len(close))
    return pd.DataFrame({("Close", "NEW"): close, ("Stock Splits", "NEW"): splits or [0.0] * len(close)}, index=days)


def test_the_change_since_the_first_price():
    got = listings.follow(prices([20.0, 25.0]), "NEW", 20, "2026-11-03")
    assert got == {"started": "2026-11-03", "now": 25, "change": 25}
    assert listings.follow(prices([20.0, 25.0]), "NEW", None, "2026-11-03")["change"] is None
    assert listings.follow(prices([20.0]), "OTHER", 20, "2026-11-03")["now"] is None


def test_a_split_since_then_is_no_gain_or_loss():
    # One share became a tenth of one, so $4 before is $40 now.
    got = listings.follow(prices([40.0, 40.0], [0.0, 0.1]), "NEW", 4, "2026-11-03")
    assert got["change"] == pytest.approx(0)


def test_an_older_user_of_the_ticker_is_not_the_new_company():
    assert listings.follow(prices([3.0] * 60, start="2026-08-03"), "NEW", 20, "2026-11-03")["now"] is None


def test_the_day_it_joined():
    sold, unsold = {"filed": "2026-10-01", "price": 18.0}, {"filed": "2026-09-28", "price": None}
    assert listings.joined(sold, "2026-10-06") == "2026-10-01"  # Yahoo's prices began late
    assert listings.joined(sold, "2026-09-30") == "2026-09-30"
    assert listings.joined(unsold, "2026-09-30") == "2026-09-30"
    assert listings.joined(sold, None) == "2026-10-01"


@pytest.fixture
def sec(monkeypatch):
    """Four candidates, one of each kind. `asked` lists the ones that were read."""
    day = date.today().isoformat()
    kinds = {"A": "company", "B": "shell", "C": "traded", "D": "company"}
    asked = []
    rest = {"industry": None, "price": 10.0, "raised": 1e8, "url": "u"}

    def judge(c):
        asked.append(c["id"])
        if c["id"] == "D":
            raise OSError("no network")
        return {**c, "kind": kinds[c["id"]], "symbol": c["id"] * 3, **rest}

    monkeypatch.setattr(listings, "sec_identity", lambda: "a@b.c")
    monkeypatch.setattr(listings, "filings", lambda *_: None)
    monkeypatch.setattr(listings, "candidates", lambda *_: [{"id": i, "name": f"CO {i}", "filed": day} for i in kinds])
    monkeypatch.setattr(listings, "_judge", judge)
    monkeypatch.setattr(listings, "_prices", lambda _: None)
    monkeypatch.setattr(market, "tickers", lambda: pd.DataFrame({"symbol": [], "name": []}))
    monkeypatch.setattr("edgar.set_identity", lambda _: None)
    listings._companies.clear()
    yield asked
    listings._companies.clear()


def test_only_real_companies_are_shown_and_the_rest_is_said(sec):
    got = listings.view()
    assert [(i["symbol"], i["name"], i["price"], i["now"]) for i in got["items"]] == [("AAA", "Co A", 10, None)]
    assert (got["shells"], got["unread"], got["priced"]) == (1, ["CO D"], False)


def test_a_prospectus_is_read_once_and_a_failed_one_again(sec):
    listings.view()
    listings._companies.clear()
    listings.view()
    assert sorted(sec) == ["A", "B", "C", "D", "D"]


def test_when_the_sec_fails_the_saved_list_stays(sec, monkeypatch):
    listings.view()
    listings._companies.clear()

    def down(*_):
        raise OSError("no network")

    monkeypatch.setattr(listings, "filings", down)
    assert len(listings.view()["items"]) == 1
    assert not next(f for f in feeds.status() if f["name"] == listings.FEED)["working"]


def test_without_an_sec_contact_it_says_what_to_do(monkeypatch):
    monkeypatch.setattr(listings, "sec_identity", lambda: None)
    with pytest.raises(market.DataUnavailable, match="Settings"):
        listings.view()
