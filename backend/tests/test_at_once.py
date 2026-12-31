"""Pages that do not wait: a few prices asked for alone, and the last market table while a new one arrives."""

import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import backup, feeds, market, practice, screener, watchlist
from app.main import app


def quote(symbol, price=10.0, **more):
    base = {"symbol": symbol, "longName": f"{symbol} Inc.", "regularMarketPrice": price, "currency": "USD"}
    return base | {"regularMarketTime": time.time(), "quoteType": "EQUITY", "marketCap": 5e9} | more


@pytest.fixture
def yahoo(monkeypatch):
    """What Yahoo has, and every question it got. Nobody may ask for the whole market here."""
    has, asked = {}, []

    def ask(symbols):
        asked.append(symbols)
        return {s: has[s] for s in symbols if s in has}

    monkeypatch.setattr(market, "_ask", ask)
    monkeypatch.setattr(market, "quotes", lambda: 1 / 0)
    monkeypatch.setattr(market, "is_quiet_since", lambda path: False)
    return has, asked


def test_a_page_asks_for_all_its_prices_in_one_request(yahoo):
    has, asked = yahoo
    has |= {s: quote(s) for s in ("AAA", "BBB", "CCC")}
    market.ask_ahead(["BBB", "AAA", "GONE", "AAA"])
    assert [market.quote_now(s) and market.quote_now(s)["symbol"] for s in ("AAA", "BBB", "GONE")] == [
        "AAA",
        "BBB",
        None,
    ]
    assert asked == [["AAA", "BBB", "GONE"]]
    market.quote_now("CCC")
    assert asked[1:] == [["CCC"]]


def test_a_price_is_asked_for_again_after_a_minute(yahoo, monkeypatch):
    has, asked = yahoo
    has["AAA"] = quote("AAA", 10)
    assert market.quote_now("AAA")["regularMarketPrice"] == 10
    has["AAA"] = quote("AAA", 11)
    assert market.quote_now("AAA")["regularMarketPrice"] == 10 and len(asked) == 1
    market._now["AAA"] = (time.monotonic() - market.NEW, market._now["AAA"][1])
    assert market.quote_now("AAA")["regularMarketPrice"] == 11


@pytest.mark.parametrize("more", [{"currency": "EUR"}, {"quoteType": "CRYPTOCURRENCY"}, {"quoteType": "FUTURE"}])
def test_what_is_not_a_us_share_or_fund_goes_the_other_way(yahoo, monkeypatch, more):
    yahoo[0]["ODD"] = quote("ODD", **more)
    monkeypatch.setattr(market, "priced", lambda s: {"name": "from the profile", "symbol": s})
    assert watchlist.latest_quote("ODD")["name"] == "from the profile"


def test_a_fund_is_known_as_one(yahoo):
    yahoo[0]["FUND"] = quote("FUND", quoteType="ETF", marketCap=None)
    yahoo[0]["AAA"] = quote("AAA")
    assert watchlist.latest_quote("FUND")["fund"] and not watchlist.latest_quote("AAA")["fund"]
    assert practice._gap_of("FUND") == practice.GAPS[0][1] < practice._gap_of("AAA")


def test_if_the_small_request_fails_the_list_of_all_is_used(yahoo, monkeypatch):
    asked = []

    def down(symbols):
        asked.append(symbols)
        raise OSError("no answer")

    monkeypatch.setattr(market, "_ask", down)
    monkeypatch.setattr(market, "quotes", lambda: {"AAA": quote("AAA", 7)})
    assert [market.quote_now(s) for s in ("AAA", "BBB")][0]["regularMarketPrice"] == 7
    assert len(asked) == 1  # and it is not asked again at once for every other stock


def test_while_nothing_trades_the_saved_list_is_as_good(yahoo, monkeypatch):
    monkeypatch.setattr(market, "is_quiet_since", lambda path: True)
    monkeypatch.setattr(market, "quotes", lambda: {"AAA": quote("AAA", 7)})
    market.ask_ahead(["AAA"])
    assert market.quote_now("AAA")["regularMarketPrice"] == 7 and yahoo[1] == []


def test_a_company_page_gets_the_price_of_now(yahoo):
    then = time.time() - 500
    about = {"symbol": "AAA", "price": 9.0, "price_time": then, "change_pct": 1.0, "pe": 20.0, "sector": "Toys"}
    about |= {"day_high": None, "price_source": "Yahoo Finance", "old": False, "market_cap": 1e9}
    yahoo[0]["AAA"] = quote("AAA", 10, trailingPE=22.0, regularMarketChangePercent=-2.0, regularMarketDayHigh=11)
    now = market.with_price_now(about)
    assert (now["price"], now["change_pct"], now["pe"], now["market_cap"], now["sector"]) == (10, -2, 22, 5e9, "Toys")
    assert now["day_high"] is None  # what was left out on purpose stays out
    yahoo[0]["BBB"] = quote("BBB", 1, regularMarketTime=then - 60)
    assert market.with_price_now(about | {"symbol": "BBB"})["price"] == 9.0  # never an older one
    assert market.with_price_now(about | {"symbol": "NONE"})["price"] == 9.0


# --- The market table -----------------------------------------------------------------------------


@pytest.fixture
def slow(monkeypatch):
    """A new table that only arrives when the test lets it."""
    go = threading.Event()

    def build():
        assert go.wait(10)
        return {"at": time.time(), "rows": [{"symbol": "NEW"}], "others": []}

    monkeypatch.setattr(screener, "_build", build)
    screener.snapshot.clear()
    yield go
    go.set()
    with screener._coming:
        screener.snapshot.clear()


def keep(version=None, age=timedelta(hours=3)):
    feeds.SAVED.mkdir(parents=True, exist_ok=True)
    at = (datetime.now(UTC) - age).timestamp()
    table = {"at": at, "rows": [{"symbol": "OLD"}], "others": []}
    screener._file().write_text(json.dumps({"version": version or backup.version(), "table": table}))


def test_the_last_table_is_there_at_once_and_says_so(slow):
    keep()
    page = TestClient(app)
    first = page.get("/api/market").json()
    assert first["renewing"] and first["rows"] == [{"symbol": "OLD"}]
    assert page.get("/api/screens").json() == []  # does not wait either
    slow.set()
    newer = page.get("/api/market?wait=true").json()
    assert not newer["renewing"] and newer["rows"] == [{"symbol": "NEW"}]
    assert page.get("/api/market").json()["rows"] == [{"symbol": "NEW"}]
    assert json.loads(screener._file().read_text())["table"]["rows"] == [{"symbol": "NEW"}]


@pytest.mark.parametrize("kept", [{"version": "0.1"}, {"age": timedelta(days=8)}, None])
def test_a_table_that_cannot_be_trusted_is_not_shown(slow, kept):
    if kept:
        keep(**kept)
    slow.set()
    assert screener.at_once()[0]["rows"] == [{"symbol": "NEW"}]


def test_a_damaged_file_is_no_reason_to_fail(slow):
    feeds.SAVED.mkdir(parents=True, exist_ok=True)
    screener._file().write_text('{"version": "2')
    slow.set()
    assert screener.at_once() == (screener.snapshot(), False)
