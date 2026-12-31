from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import departed, feeds, main, market, watchlist

DAYS = pd.bdate_range(end="2026-06-12", periods=60)
TODAY = pd.Timestamp("2026-06-15")


def quote(change: float) -> dict:
    return {
        "longName": "Test Company",
        "regularMarketPrice": 100 + change,
        "regularMarketTime": datetime(2026, 6, 15, 16, tzinfo=market.NY).timestamp(),
        "regularMarketChangePercent": change,
        "marketCap": 5e9,
    }


@pytest.fixture
def client(monkeypatch, tmp_path):
    def missing(symbol):
        raise market.DataUnavailable(f"No company found for {symbol}.")

    bars = pd.DataFrame({"Close": 100.0}, index=DAYS)
    monkeypatch.setattr(watchlist, "DB", tmp_path / "watchlist.db")
    monkeypatch.setattr(feeds, "DB", tmp_path / "feeds.db")
    monkeypatch.delenv("ALPHA_VANTAGE_KEY", raising=False)
    monkeypatch.setattr(market, "quotes", lambda: {"UPP": quote(6.0), "DWN": quote(-7.0), "FLT": quote(0.5)})
    monkeypatch.setattr(market, "profile", missing)
    monkeypatch.setattr(market, "daily", lambda *_: bars)
    return TestClient(main.app)  # without `with`, so the background refresh does not start


def test_a_company_that_left_the_market_is_told_apart_from_a_missing_quote(client, monkeypatch):
    monkeypatch.setattr(departed, "gone", lambda s: s == "OLD")
    monkeypatch.setattr(market, "live", market.profile)  # nothing answers for them
    with watchlist._connect() as con:  # followed since before it left
        con.executemany("INSERT INTO stocks VALUES (?)", [("OLD",), ("WAIT",)])
    assert {s["symbol"]: s["gone"] for s in watchlist.view()["stocks"]} == {"OLD": True, "WAIT": False}


def test_only_moves_at_or_over_the_threshold_count():
    close = pd.Series(100.0, index=DAYS)
    close.iloc[-3:] = [105.0, 105.0, 101.0]  # +5% on one day, then -3.8%
    moves = watchlist.big_moves(close, TODAY, 101.5, 0.5, 5)
    assert [(m["date"], round(m["change_pct"], 6)) for m in moves] == [(DAYS[-3].date().isoformat(), 5.0)]


def test_a_missing_day_is_not_counted_as_part_of_todays_move():
    close = pd.Series(100.0, index=DAYS[:-1])  # the feed lacks the last close, which was 104
    assert watchlist.big_moves(close, TODAY, 106.0, 1.9, 5) == []


def test_todays_partial_bar_is_not_listed_twice():
    close = pd.Series([*[100.0] * 60, 108.0], index=[*DAYS, TODAY])
    moves = watchlist.big_moves(close, TODAY, 110.0, 10.0, 5)
    assert moves == [{"date": "2026-06-15", "change_pct": 10.0, "close": 110.0}]


def test_moves_older_than_thirty_days_are_left_out():
    close = pd.Series(100.0, index=DAYS)
    close.iloc[-30:] = 120.0
    assert watchlist.big_moves(close, TODAY, 120.0, 0.0, 5) == []
    close = pd.Series(100.0, index=DAYS)
    close.iloc[-29:] = 120.0
    assert len(watchlist.big_moves(close, TODAY, 120.0, 0.0, 5)) == 1


def test_watch_and_unwatch(client):
    for symbol in ("upp", "DWN", "FLT", "UPP"):
        assert client.put(f"/api/watchlist/{symbol}").status_code == 204
    data = client.get("/api/watchlist").json()
    assert {s["symbol"]: s["big"] for s in data["stocks"]} == {"DWN": True, "FLT": False, "UPP": True}
    assert [m["symbol"] for m in data["moves"]] == ["DWN", "UPP"]
    client.delete("/api/watchlist/DWN")
    assert [s["symbol"] for s in client.get("/api/watchlist").json()["stocks"]] == ["FLT", "UPP"]


def test_threshold_is_saved_and_applied(client):
    client.put("/api/watchlist/UPP")
    assert client.put("/api/watchlist", json={"threshold": 10}).status_code == 204
    data = client.get("/api/watchlist").json()
    assert data["threshold"] == 10
    assert data["moves"] == [] and not data["stocks"][0]["big"]
    assert client.put("/api/watchlist", json={"threshold": 0}).status_code == 422


def test_unknown_stock_is_refused(client):
    assert client.put("/api/watchlist/NOPE").status_code == 404
    assert client.get("/api/watchlist").json()["stocks"] == []


def test_a_full_watchlist_says_so(client, monkeypatch):
    monkeypatch.setattr(watchlist, "LIMIT", 1)
    client.put("/api/watchlist/UPP")
    assert client.put("/api/watchlist/UPP").status_code == 204
    refused = client.put("/api/watchlist/DWN")
    assert refused.status_code == 422 and "Remove one" in refused.json()["detail"]


def test_one_failed_stock_does_not_hide_the_others(client, monkeypatch):
    client.put("/api/watchlist/UPP")
    client.put("/api/watchlist/DWN")
    monkeypatch.setattr(market, "quotes", lambda: {"UPP": quote(6.0)})
    stocks = client.get("/api/watchlist").json()["stocks"]
    assert [(s["symbol"], s["price"]) for s in stocks] == [("DWN", None), ("UPP", 106.0)]


def test_groups_hold_some_of_the_watched_stocks(client):
    def groups():
        return {g["name"]: g["symbols"] for g in client.get("/api/watchlist").json()["groups"]}

    client.put("/api/watchlist/UPP")
    tech = client.post("/api/groups", json={"name": "  Tech   stocks "}).json()["id"]
    slow = client.post("/api/groups", json={"name": "Dividends"}).json()["id"]
    assert client.post("/api/groups", json={"name": "tech STOCKS"}).status_code == 422
    assert client.post("/api/groups", json={"name": "  "}).status_code == 422
    client.put(f"/api/groups/{tech}/UPP")
    client.put(f"/api/groups/{tech}/dwn")  # not watched yet, so it is now
    client.put(f"/api/groups/{slow}/UPP")
    assert groups() == {"Dividends": ["UPP"], "Tech stocks": ["DWN", "UPP"]}
    assert watchlist.saved()[0] == ["DWN", "UPP"]
    assert client.put(f"/api/groups/{tech}/NOPE").status_code == 404 and watchlist.saved()[0] == ["DWN", "UPP"]
    client.delete(f"/api/groups/{tech}/UPP")
    assert groups()["Tech stocks"] == ["DWN"] and "UPP" in watchlist.saved()[0]
    client.delete("/api/watchlist/UPP")  # and out of every group
    assert groups()["Dividends"] == []
    assert client.put(f"/api/groups/{tech}", json={"name": "TECH stocks"}).status_code == 204
    assert client.put(f"/api/groups/{tech}", json={"name": "Dividends"}).status_code == 422
    assert client.delete(f"/api/groups/{tech}").status_code == 204
    assert groups() == {"Dividends": []} and watchlist.saved()[0] == ["DWN"]
    for gone in (client.delete, client.put):
        extra = {"json": {"name": "New"}} if gone == client.put else {}
        assert gone(f"/api/groups/{tech}", **extra).status_code == 404
    assert client.put(f"/api/groups/{tech}/DWN").status_code == 404
