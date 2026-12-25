from datetime import date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_portfolio import bars, trade, world  # noqa: F401

from app import accounts, backup, market, portfolio, regular
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def today(world, monkeypatch):  # noqa: F811
    """A Tuesday evening after the close. A test can move it."""

    def move(day, hour=20):
        now = datetime.combine(date.fromisoformat(day), datetime.min.time(), market.NY).replace(hour=hour)
        monkeypatch.setattr(regular, "_now", lambda: now)

    move("2026-06-30")
    return move


def plan(**new) -> dict:
    return {"symbol": "AAA", "amount": 200, "every": "month", "since": "2026-01-15"} | new


def look(**new) -> dict:
    out = client.post("/api/portfolio/regular/look", json=plan(**new))
    assert out.status_code == 200, out.text
    return out.json()


def add(days=None, **new):
    days = [t["day"] for t in look(**new)["trades"] if t["add"]] if days is None else days
    return client.post("/api/portfolio/regular", json=plan(**new) | {"days": days})


def waiting() -> list[dict]:
    return client.get("/api/portfolio/regular").json()


def test_each_month_is_bought_at_the_price_of_its_day(world):  # noqa: F811
    frame = bars()
    frame["Close"] = range(100, 100 + len(frame))
    world["AAA"] = frame
    out = look(since="2026-01-31")["trades"]
    # The 31st is a Saturday, February ends on another one, and May on a Sunday.
    assert [t["day"] for t in out] == [
        "2026-02-02",
        "2026-03-02",
        "2026-03-31",
        "2026-04-30",
        "2026-06-01",
        "2026-06-30",
    ]
    for t in out:
        assert t["price"] == frame["Close"][pd.Timestamp(t["day"])]
        assert t["shares"] * t["price"] == pytest.approx(200, abs=0.001)
        assert t["kind"] == "new" and t["add"]
    assert portfolio.saved() == []


def test_weeks_and_fortnights():
    weekly = [t["day"] for t in look(every="week", since="2026-06-02")["trades"]]
    assert weekly == ["2026-06-02", "2026-06-09", "2026-06-16", "2026-06-23", "2026-06-30"]
    assert [t["day"] for t in look(every="fortnight", since="2026-06-02")["trades"]] == weekly[::2]
    assert [t["day"] for t in look(every="week", since="2026-06-02", until="2026-06-15")["trades"]] == weekly[:2]


def test_shares_are_those_of_the_day_when_a_split_came_later(world):  # noqa: F811
    world["AAA"] = bars(25.0, splits={"2026-03-10": 4.0})
    before, *_, after = look(since="2026-01-15")["trades"]
    assert (before["shares"], before["price"]) == (2, 100) and (after["shares"], after["price"]) == (8, 25)
    assert add().status_code == 204
    held = portfolio.view()["holdings"][0]
    assert held["shares"] == pytest.approx(6 * 8) and held["gain"] == pytest.approx(0)


def test_the_price_of_a_day_that_is_not_over_is_not_used(today):
    today("2026-06-30", hour=11)
    assert look(every="week", since="2026-06-02")["trades"][-1]["day"] == "2026-06-23"


def test_nothing_is_bought_before_there_was_a_price(world):  # noqa: F811
    world["AAA"] = bars().loc["2026-04-08":]
    out = look(since="2026-01-15")
    assert [t["day"] for t in out["trades"]] == ["2026-04-15", "2026-05-15", "2026-06-15"]
    assert "no prices before Apr 8, 2026" in out["problems"][0]


def test_purchases_that_are_saved_already_are_not_ticked():
    portfolio.add([trade(day="2026-02-17", shares=1.98, price=101.5), trade(day="2026-03-16", shares=9)])
    kinds = [(t["day"], t["kind"], t["add"]) for t in look()["trades"]]
    assert kinds[1] == ("2026-02-16", "near", False)
    assert kinds[2] == ("2026-03-16", "new", True)  # another amount, so another purchase
    add()
    assert len(portfolio.saved()) == 2 + 5
    again = look()["trades"]
    assert [t["kind"] for t in again] == ["same", "near", "same", "same", "same", "same"]
    assert not any(t["add"] for t in again)


def test_one_saved_purchase_answers_for_one_planned_one():
    portfolio.add([trade(day="2026-06-12", shares=2)])
    assert [t["kind"] for t in look(every="week", since="2026-06-09")["trades"]] == ["near", "new", "new", "new"]


def test_another_account_is_left_alone():
    other = accounts.add("Roth", "", True)
    portfolio.add([trade(day="2026-01-15", shares=2)])
    assert look(account=other)["trades"][0]["kind"] == "new" and look()["trades"][0]["kind"] == "same"
    add(account=other)
    assert {t["account"] for t in portfolio.saved()} == {1, other}


def test_a_plan_that_goes_on_is_asked_about_when_the_next_one_is_due(today):
    today("2026-04-20")
    assert add().status_code == 204
    (one,) = waiting()
    assert one["due"] == [] and one["next"] == "2026-05-15" and len(portfolio.saved()) == 4
    today("2026-06-30")
    (one,) = waiting()
    assert [t["day"] for t in one["due"]] == ["2026-05-15", "2026-06-15"]
    path = f"/api/portfolio/regular/{one['id']}"
    assert client.put(path, json={"until": "2026-05-15", "bought": True}).status_code == 204
    assert [t["day"] for t in waiting()[0]["due"]] == ["2026-06-15"]
    assert client.put(path, json={"until": "2026-06-15", "bought": False}).status_code == 204
    assert waiting()[0]["due"] == [] and len(portfolio.saved()) == 5


def test_a_purchase_that_a_file_brought_is_not_asked_about(today):
    today("2026-05-20")
    add()
    today("2026-06-30")
    assert len(waiting()[0]["due"]) == 1
    portfolio.add([trade(day="2026-06-16", shares=1.99, price=100.4)])
    assert waiting()[0]["due"] == []


def test_a_plan_with_an_end_is_not_remembered():
    assert add(until="2026-03-20").status_code == 204
    assert waiting() == [] and len(portfolio.saved()) == 3
    assert client.post("/api/portfolio/regular", json=plan(until="2026-03-20", days=[])).status_code == 422


def test_a_plan_that_begins_today_waits_for_its_first_price(today):
    today("2026-06-30", hour=11)
    assert look(since="2026-06-30")["trades"] == []
    assert add(since="2026-06-30").status_code == 204
    assert waiting()[0]["due"] == []
    today("2026-06-30")
    assert [t["day"] for t in waiting()[0]["due"]] == ["2026-06-30"]


def test_the_same_plan_twice_is_kept_once():
    add()
    add(since="2026-02-15")
    assert len(waiting()) == 1
    add(amount=50)
    assert len(waiting()) == 2


def test_a_plan_goes_with_its_stock_its_trades_and_its_account(today):
    other = accounts.add("Roth", "", True)
    add()
    add(account=other)
    client.delete("/api/portfolio/stocks/AAA?in=1")
    assert [p["account"] for p in waiting()] == [other]
    accounts.correct("AAA", other, 1)
    assert [p["account"] for p in waiting()] == [1]
    portfolio.delete_all()
    assert waiting() == []
    add([], account=other)
    accounts.delete(other)
    assert regular.saved() == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"amount": 0},
        {"amount": -5},
        {"amount": 1e9},
        {"symbol": "SPAXX"},
        {"symbol": "DOGE-USD"},
        {"since": "2090-01-01"},
        {"until": "2025-01-01"},
        {"account": 77},
        {"every": "day"},
    ],
)
def test_a_plan_that_cannot_be_right_is_refused(wrong):
    assert client.post("/api/portfolio/regular/look", json=plan(**wrong)).status_code == 422
    assert client.post("/api/portfolio/regular", json=plan(days=[], **wrong)).status_code == 422
    assert regular.saved() == [] and portfolio.saved() == []


def test_an_unknown_ticker_and_days_that_were_not_shown():
    assert client.post("/api/portfolio/regular/look", json=plan(symbol="NOPE")).status_code >= 400
    assert add(["2026-01-16"]).status_code == 422 and portfolio.saved() == []
    assert client.put("/api/portfolio/regular/9", json={"until": "2026-01-01", "bought": True}).status_code == 404
    assert client.delete("/api/portfolio/regular/9").status_code == 404


def test_a_plan_without_prices_does_not_hide_the_others(world):  # noqa: F811
    add()
    add(symbol="BBB")
    del world["AAA"]
    assert [p["symbol"] for p in waiting()] == ["AAA", "BBB"]


def test_a_backup_brings_plans_back():
    add()
    kept = backup.content(backup.make("manual", "Test"))
    client.delete(f"/api/portfolio/regular/{waiting()[0]['id']}")
    backup.restore(kept)
    assert len(regular.saved()) == 1
