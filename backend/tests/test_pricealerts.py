import os
import sqlite3
from contextlib import closing
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_practice import at, world  # noqa: F401  (a fixture)

from app import alerts, feeds, main, market, notices, portfolio, pricealerts, rules
from app.portfolio import BadTrade

client = TestClient(main.app)


@pytest.fixture
def year(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(alerts, "_since", lambda: "2026-01-01")
    return world


def look() -> list[str]:
    pricealerts.check()
    return [a["title"] for a in pricealerts.reached("2026-01-01")]


def test_it_waits_for_a_rise_or_a_fall_depending_on_the_price_now(year):
    pricealerts.add("AAA", 90)
    pricealerts.add("AAA", 110)
    assert [(a["price"], a["rises"]) for a in pricealerts.waiting()] == [(90, 0), (110, 1)]
    assert look() == []
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-10 11:00") else 111.5
    year.now = at("2026-06-10 11:30")
    assert look() == ["AAA rose to $110.00"]
    (hit,) = pricealerts.reached("2026-01-01")
    assert "rose to $111.50 on Jun 10 at 11:00 AM New York time" in hit["text"]
    assert [a["price"] for a in pricealerts.waiting()] == [90]


def test_a_price_touched_between_two_looks_or_while_the_app_was_off_is_noticed(year):
    pricealerts.add("AAA", 90)
    year.price["AAA"] = lambda t: 88.0 if at("2026-06-11 12:00") <= t < at("2026-06-11 12:05") else 100.0
    year.now = at("2026-06-14 12:00")  # a Sunday
    assert look() == ["AAA fell to $90.00"]
    assert pricealerts.reached("2026-01-01")[0]["at"].startswith("2026-06-11T12:00")


def test_a_touch_weeks_ago_is_still_noticed(year):
    pricealerts.add("AAA", 90)
    year.price["AAA"] = lambda t: 88.0 if t.date() == at("2026-06-22 12:00").date() else 100.0
    year.now = at("2026-07-20 12:00")
    assert look() == ["AAA fell to $90.00"]


def test_a_price_from_before_the_alert_does_not_count(year):
    year.price["AAA"] = lambda t: 80.0 if t < at("2026-06-10 09:55") else 100.0
    pricealerts.add("AAA", 90)
    year.now = at("2026-06-10 10:10")
    assert look() == []


def test_a_split_is_not_a_fall(year):
    pricealerts.add("AAA", 90)
    year.events["AAA"] = {"Stock Splits": {"2026-06-12": 2.0}}
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-12 00:00") else 50.0
    year.now = at("2026-06-15 12:00")
    assert look() == []
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-12 00:00") else 44.0  # $88 before the split
    assert look() == ["AAA fell to $90.00"]


def test_nothing_is_fetched_once_the_closing_price_was_seen(year, monkeypatch):
    pricealerts.add("AAA", 90)
    year.now = at("2026-06-10 16:25")
    assert look() == []
    monkeypatch.setattr(pricealerts, "_reached", lambda *_: pytest.fail("looked again"))
    year.now = at("2026-06-11 08:00")
    assert look() == []


def test_the_last_minutes_of_a_short_day_are_seen_soon(year):
    year.now = at("2026-11-27 12:30")  # the day after Thanksgiving ends at 1 pm
    pricealerts.add("AAA", 90)
    year.now = at("2026-11-27 12:57")
    assert look() == []
    year.price["AAA"] = lambda t: 88.0 if t >= at("2026-11-27 12:58") else 100.0
    year.now = at("2026-11-27 13:03")
    assert look() == ["AAA fell to $90.00"]


def test_a_failed_look_is_repeated_from_the_same_moment(year, monkeypatch):
    pricealerts.add("AAA", 90)
    year.price["AAA"] = lambda t: 88.0 if t < at("2026-06-10 10:06") and t > at("2026-06-10 10:02") else 100.0
    year.now = at("2026-06-10 12:00")
    with monkeypatch.context() as m:
        m.setattr(pricealerts.practice, "prices_after", lambda *_: 1 / 0)
        assert look() == []
    year.now = at("2026-06-10 15:00")
    assert look() == ["AAA fell to $90.00"]


def test_alerts_that_make_no_sense_are_refused(year):
    pricealerts.add("AAA", 90)
    for symbol, price, why in (("AAA", 90, "already"), ("AAA", 100, "is at")):
        with pytest.raises(BadTrade, match=why):
            pricealerts.add(symbol, price)
    assert client.post("/api/alerts/prices", json={"symbol": "NOPE", "price": 5}).status_code == 404
    assert client.post("/api/alerts/prices", json={"symbol": "AAA", "price": -5}).status_code == 422
    year.currency = "EUR"
    with pytest.raises(BadTrade, match="not listed in the US"):
        pricealerts.add("AAA", 80)


def test_it_is_sent_once_and_listed_once(year, monkeypatch):
    box = []
    monkeypatch.setattr(alerts, "channels", lambda: {"Good": lambda subject, text: box.append((subject, text))})
    monkeypatch.setattr(alerts, "pending", alerts._prices)
    assert client.post("/api/alerts/prices", json={"symbol": "aaa", "price": 90}).status_code == 204
    assert alerts.run_prices() == {} and notices.view()["items"] == []
    year.price["AAA"] = lambda t: 85.0
    year.now = at("2026-06-10 10:30")
    for _ in range(2):
        alerts.run_prices()
        alerts.run()
    ((subject, text),) = box
    assert subject == "MMI: AAA fell to $90.00" and "You asked to be told at $90.00." in text


def news(key: str) -> dict:
    return {"id": key, "symbol": "AAA", "title": f"AAA {key}", "text": f"AAA: bought shares: https://x.y/{key}\nMore"}


def test_the_list_starts_without_a_pile_and_then_counts_what_is_new():
    notices.keep([news("old"), news("rule") | {"kind": "rule"}])
    assert [n["id"] for n in notices.unseen()["own"]] == ["rule"] and notices.unseen()["count"] == 1
    notices.keep([news("old"), news("new"), news("twice") | {"covered": True}])
    shown = client.get("/api/alerts").json()
    assert {n["id"] for n in shown["items"]} == {"old", "rule", "new"}
    assert shown["items"][0]["text"] == "AAA: bought shares"
    notices.keep([news("later")])  # arrives while the page is open
    client.put("/api/alerts/seen", json={"last": shown["last"]})
    assert client.get("/api/alerts/unseen").json() == {"count": 1, "own": []}


def test_a_rule_that_wants_an_answer_is_in_the_list_once(year):
    year.back = 500
    key = rules.start("AAA", "monthly", 100, 10, 0)
    (message,) = rules.messages()
    assert message["title"] == "Practice: buy AAA?" and "buy $100 of AAA, with pretend money" in message["text"]
    assert rules.messages()[0]["id"] == message["id"]
    rules.answer(key, rules.view()["rules"][0]["says"]["id"], False)
    assert rules.messages() == []


def own(shares=10.0, price=100.0, day="2026-06-01", side="buy"):
    trade = {"symbol": "AAA", "day": date.fromisoformat(day), "side": side, "shares": shares, "price": price, "fee": 0}
    portfolio.add([portfolio.tidy(trade)])


def test_a_percentage_counts_from_the_price_when_it_was_set(year):
    pricealerts.add("AAA", percent=-10, start="now")
    pricealerts.add("AAA", percent=20, start="now")
    assert [(a["price"], a["rises"], a["words"]) for a in pricealerts.view()] == [
        (90, False, "10% below $100.00"),
        (120, True, "20% above $100.00"),
    ]
    year.price["AAA"] = lambda t: 89.0
    year.now = at("2026-06-10 10:30")
    assert look() == ["AAA fell to $90.00"]
    assert "You asked to be told 10% below $100.00." in pricealerts.reached("2026-01-01")[0]["text"]


def test_an_alert_from_the_cost_follows_a_later_purchase(year):
    own()
    pricealerts.add("AAA", percent=-20, start="cost")
    assert [(a["price"], a["words"]) for a in pricealerts.view()] == [(80, "20% below what you paid")]
    year.now = at("2026-06-11 12:00")
    assert look() == []
    own(price=60.0, day="2026-06-11")  # the average is now $80, so it waits for $64
    assert pricealerts.view()[0]["price"] == 64
    year.price["AAA"] = lambda t: 70.0
    year.now = at("2026-06-11 13:00")
    assert look() == []
    year.price["AAA"] = lambda t: 63.0
    year.now = at("2026-06-11 14:00")
    assert look() == ["AAA fell to $64.00"]
    assert "20% below what you paid" in pricealerts.reached("2026-01-01")[0]["text"]


def test_back_at_the_cost_is_an_alert_too(year):
    own(price=125.0)
    pricealerts.add("AAA", percent=0, start="cost")
    (waiting,) = pricealerts.view()
    assert (waiting["price"], waiting["rises"], waiting["words"]) == (125, True, "at what you paid")


def test_an_alert_from_the_cost_rests_once_everything_is_sold(year):
    own()
    pricealerts.add("AAA", percent=-20, start="cost")
    own(day="2026-06-10", side="sell")
    year.price["AAA"] = lambda t: 50.0
    year.now = at("2026-06-10 12:00")
    assert look() == [] and pricealerts.view()[0]["idle"]
    year.price["AAA"] = lambda t: 100.0
    year.now = at("2026-06-12 12:00")
    own(day="2026-06-12")  # what happened while it was not owned does not count
    assert look() == [] and not pricealerts.view()[0]["idle"]


def test_a_split_moves_the_cost_and_is_not_a_fall(year):
    own()
    pricealerts.add("AAA", percent=-20, start="cost")
    year.events["AAA"] = {"Stock Splits": {"2026-06-12": 2.0}}
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-12 00:00") else 50.0
    year.now = at("2026-06-15 12:00")
    assert look() == [] and pricealerts.view()[0]["price"] == 40
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-12 00:00") else 39.0
    year.now = at("2026-06-15 13:00")
    assert look() == ["AAA fell to $40.00"]


def test_an_alert_can_be_changed_while_it_waits(year):
    pricealerts.add("AAA", 90)
    pricealerts.add("AAA", 80)
    first, second = (a["id"] for a in sorted(pricealerts.waiting(), key=lambda a: a["id"]))
    change = lambda i, **body: client.put(f"/api/alerts/prices/{i}", json={"symbol": "AAA", **body})  # noqa: E731
    assert change(first, price=110).status_code == 204
    assert change(second, price=110).json()["detail"] == "You already have that alert."
    assert change(first, price=110).status_code == 204  # nothing new, and no complaint
    assert change(second, percent=-15, start="now").status_code == 204
    shown = client.get("/api/alerts").json()["prices"]
    assert [(a["id"], a["price"], a["rises"], a["percent"]) for a in shown] == [
        (second, 85, False, -15),
        (first, 110, True, None),
    ]
    year.price["AAA"] = lambda t: 84.0
    year.now = at("2026-06-10 10:30")
    assert look() == ["AAA fell to $85.00"]
    assert change(second, price=70).status_code == 404 and change(99, price=70).status_code == 404


def test_what_came_true_is_kept_and_can_be_removed(year):
    pricealerts.add("AAA", 90)
    year.price["AAA"] = lambda t: 88.0
    year.now = at("2026-06-10 10:30")
    assert client.get("/api/watchlist").json()["alerts"] == {"AAA": ["$90.00"]}
    look()
    shown = client.get("/api/alerts").json()
    assert shown["prices"] == [] and client.get("/api/watchlist").json()["alerts"] == {}
    (past,) = shown["history"]
    assert past["price"] == 90 and past["hit_at"].startswith("2026-06-10")
    assert client.delete(f"/api/alerts/prices/{past['id']}").status_code == 204
    assert client.get("/api/alerts").json()["history"] == []
    assert client.delete(f"/api/alerts/prices/{past['id']}").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"percent": 5},
        {"price": 5, "percent": 5, "start": "now"},
        {"price": 5, "start": "now"},
        {"percent": 0, "start": "now"},
        {"percent": -100, "start": "now"},
        {"percent": -10, "start": "cost"},  # nothing is owned
    ],
)
def test_percentages_that_make_no_sense_are_refused(year, body):
    assert client.post("/api/alerts/prices", json={"symbol": "AAA", **body}).status_code == 422
    assert pricealerts.waiting() == []


def test_alerts_from_before_percentages_still_work(year):
    with closing(sqlite3.connect(pricealerts.watchlist.DB)) as con, con:
        con.execute(
            "CREATE TABLE price_alerts (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, price REAL NOT NULL, "
            "rises INTEGER NOT NULL, made TEXT NOT NULL, checked TEXT NOT NULL, hit_at TEXT, hit_price REAL)"
        )
        then = at("2026-06-10 09:45").isoformat()
        con.execute("INSERT INTO price_alerts VALUES (1, 'AAA', 90, 0, ?, ?, NULL, NULL)", (then, then))
    assert pricealerts.view()[0]["words"] is None
    year.price["AAA"] = lambda t: 88.0
    year.now = at("2026-06-10 10:30")
    assert look() == ["AAA fell to $90.00"]


NASDAQ = "Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\n"
OTHER = "ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\n"


def test_new_companies_are_added_and_warrants_are_not(monkeypatch, tmp_path):
    files = {
        "nasdaqlisted": NASDAQ
        + "NEWCO|New Co, Inc. - Common Stock|Q|N|N|100|N|N\nNEWCW|New Co, Inc. - Warrant|Q|N|N|100|N|N\n"
        "ZTEST|Test - Common Stock|Q|Y|N|100|N|N\nFile Creation Time: 1|||||||\n",
        "otherlisted": OTHER + "BRK.B|Berkshire Hathaway Inc. Common Stock|N|BRK.B|N|100|N|BRK.B\n"
        "BAC$N|Bank Depositary shares|N|BACpN|N|100|N|x\nRITE|Unit Rights ETF|P|RITE|Y|100|N|RITE\n"
        "File Creation Time: 1|||||||\n",
    }

    class Answer:
        def __init__(self, url, **_):
            self.text = files[url.rsplit("/", 1)[1][:-4]]

        def raise_for_status(self):
            pass

    old = pd.DataFrame({"symbol": ["AAPL", "VOO"], "name": ["Apple Inc.", "Vanguard"], "fund": [False, True]})
    monkeypatch.setattr(market, "DATA", tmp_path)
    monkeypatch.setattr(market, "directory", lambda: old)
    monkeypatch.setattr(market, "quotes", lambda: {"AAPL": {"marketCap": 4e12}, "BRK-B": {"marketCap": 1e12}})
    monkeypatch.setattr(market.requests, "get", Answer)
    market.tickers.clear()
    everything = market.browse("", 50)
    assert [i["symbol"] for i in everything["items"]] == ["VOO", "AAPL", "BRK-B", "NEWCO", "RITE"]
    assert everything["items"][3]["name"] == "New Co, Inc." and not everything["more"]
    assert market.browse("", 2)["more"] and market.search("brk.b")[0]["symbol"] == "BRK-B"
    # Without the internet, the last copy is used, however old.
    os.utime(tmp_path / "listed.parquet", (0, 0))
    monkeypatch.setattr(market.requests, "get", lambda *_, **__: 1 / 0)
    market.tickers.clear()
    assert len(market.tickers()) == 5 and not feeds.status()[0]["working"]
    market.tickers.clear()
