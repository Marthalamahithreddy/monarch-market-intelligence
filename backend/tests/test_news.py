from datetime import datetime, timedelta

import pytest

from app import alerts, events, insiders, market, news, portfolio, signs, watchlist

TODAY = datetime.now(market.NY)
DAY = TODAY.date().isoformat()
OLD = (TODAY - timedelta(days=news.DAYS + 3)).date().isoformat()


def move(symbol: str, date: str) -> dict:
    return {"symbol": symbol, "name": symbol, "date": date, "change_pct": -6.0, "close": 94.0}


def filing(id: str, form="8-K", important=True, day=DAY) -> dict:
    return {"id": id, "form": form, "events": ["E"], "important": important, "accepted": f"{day}T17:00:00", "url": "u"}


@pytest.fixture(autouse=True)
def sources(monkeypatch):
    watched = {"threshold": 5, "stocks": [{"symbol": "AAA"}], "moves": [move("AAA", DAY), move("AAA", OLD)]}
    monkeypatch.setattr(watchlist, "view", lambda: watched)
    monkeypatch.setattr(watchlist, "_stock", lambda s, _: ({}, [move(s, DAY)]))
    monkeypatch.setattr(portfolio, "held", lambda: ["AAA", "OWN"])
    monkeypatch.setattr(portfolio, "symbols", lambda: ["AAA", "OWN", "SOLD"])
    listed = [filing("r", "10-Q"), filing("e"), filing("routine", important=False), filing("old", day=OLD)]
    monkeypatch.setattr(events, "safe_filings", lambda s: listed if s == "AAA" else [])
    buy = {"id": "b", "name": "Ann", "role": "CEO", "value": 2_000_000, "filed": DAY, "url": "u"}
    monkeypatch.setattr(insiders, "alerts_for", lambda s, _: [buy] if s == "OWN" else [])
    monkeypatch.setattr(signs, "since", lambda *_: [])
    wrong = {"id": "journal", "symbol": "AAA", "at": f"{OLD}T09:00:00", "words": "Debt grew"}
    monkeypatch.setattr(alerts, "proved_wrong", lambda _: [wrong])


def test_followed_and_owned_companies_share_one_list_with_your_own_reasons_first():
    got = news.view()
    assert got["complete"]
    assert got["items"][0]["kind"] == "reason"
    assert {i["id"] for i in got["items"]} == {
        "journal",
        "r",
        "e",
        "insider b",
        f"AAA {DAY} down",
        f"OWN {DAY} down",
    }
    assert {i["id"]: i["kind"] for i in got["items"]}["r"] == "report"
    assert "Ann (CEO) bought $2.0 million of its shares" in [i["text"] for i in got["items"]]


def test_a_source_that_failed_is_reported(monkeypatch):
    monkeypatch.setattr(events, "safe_filings", lambda _: None)
    assert not news.view()["complete"]


def test_a_stock_that_was_sold_is_left_out():
    assert "SOLD" not in {i["symbol"] for i in news.view()["items"]}
