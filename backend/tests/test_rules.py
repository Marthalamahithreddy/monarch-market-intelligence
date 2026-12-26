from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from test_practice import at, world  # noqa: F401  (a fixture)

from app import backup, main, market, portfolio, practice, rules, strategy
from app.portfolio import BadTrade


@pytest.fixture
def year(world):  # noqa: F811
    world.back = 500
    return world


def one():
    (rule,) = rules.view()["rules"]
    return rule


def agree(rule):
    return rules.answer(rule["id"], rule["says"]["id"], True)


def test_monthly_asks_once_a_month_and_only_buys_when_told(year):
    key = rules.start("AAA", "monthly", 100, 10, 0)
    rule = one()
    assert (rule["says"]["side"], rule["says"]["dollars"], rules.waiting()) == ("buy", 100, 1)
    assert practice.orders(rule=key) == []  # asking is not ordering
    assert agree(rule)["status"] == "filled"
    rule = one()
    assert rule["says"] is None and "Jul 1" in rule["note"] and rules.waiting() == 0
    year.now = at("2026-07-01 09:00")  # before the opening
    assert one()["says"] is None
    year.now = at("2026-07-01 10:00")
    assert one()["says"]["dollars"] == 100
    agree(one())
    account = one()["account"]
    assert account["holdings"][0]["shares"] == pytest.approx(2)
    assert (account["start"], account["cash"], account["total"]["gain"]) == (200, pytest.approx(0), pytest.approx(0))


def test_money_that_was_not_spent_is_offered_with_the_next(year):
    rules.start("AAA", "monthly", 100, 10, 0)
    rule = one()
    assert rules.answer(rule["id"], rule["says"]["id"], False) is None
    rule = one()
    assert rule["says"] is None and "passed" in rule["note"] and rules.waiting() == 0
    year.now = at("2026-07-02 10:00")
    assert one()["says"]["dollars"] == 200


def test_the_fund_gets_the_same_payments(year):
    year.price["SPY"] = lambda t: 500.0 if t < at("2026-07-01 00:00") else 1000.0
    rules.start("AAA", "monthly", 100, 10, 0)
    year.now = at("2026-07-06 10:00")
    account = one()["account"]
    assert account["market"]["value"] == pytest.approx(300)  # the first $100 doubled, the second did not
    assert account["total"]["value"] == pytest.approx(200)
    values = {p["date"]: (p["value"], p["market"]) for p in account["curve"]}
    assert values["2026-06-30"] == (100, 100) and values["2026-07-01"] == (200, 300)


def test_a_fall_counts_from_the_close_and_not_during_the_day(year):
    year.price["AAA"] = lambda t: 100.0 if t < at("2026-06-11 12:00") else 88.0
    rules.start("AAA", "fall", 100, 12, 0)
    assert one()["says"] is None and "waits for 12%" in one()["note"]
    for early in ("2026-06-11 13:00", "2026-06-11 16:10"):
        year.now = at(early)
        assert one()["says"] is None
    year.now = at("2026-06-11 20:00")
    rule = one()
    assert "12.0% below" in rule["says"]["why"]
    order = agree(rule)
    assert order["status"] == "waiting" and one()["note"] == "Your order is waiting to trade."
    year.now = at("2026-06-12 10:00")
    assert one()["account"]["trades"][0]["day"] == "2026-06-12"
    assert one()["says"] is None  # this month's money is spent, though the price is still low
    year.now = at("2026-07-01 11:00")
    assert one()["says"]["dollars"] == 100


def test_a_late_closing_price_stops_the_rule_from_speaking(year, monkeypatch):
    rules.start("AAA", "fall", 100, 10, 0)
    old = year.daily("AAA", 10, False)
    year.now += timedelta(days=5)
    monkeypatch.setattr(market, "daily", lambda *_: old)
    rule = one()
    assert rule["says"] is None and "has not arrived" in rule["error"]


@pytest.mark.parametrize(("away", "goal"), [(2.5, 6.0), (0.4, 0.6)], ids=["wide", "often reached on the first day"])
@pytest.mark.parametrize("name", strategy.STRATEGIES)
def test_following_a_rule_ends_where_the_tester_ends(bars, name, away, goal):
    """Stop the clock on many days. The rule must own the stock exactly when the tester's own trade is open."""
    prep = strategy.prepare(bars, name)
    n = strategy.STRATEGIES[name]["settings"][1]
    first, combo = 1000, (n, away, goal)
    trades = strategy.trades_of(strategy.simulate(prep, first, len(bars), [combo], 0))
    rule = {"strategy": name, "setting": n, "stop": away, "target": goal}
    days = [d.date() for d in bars.index]
    seen = set()
    for i in range(first + 1, len(bars) - 1, 3):
        holds, said = rules.follow(bars.iloc[: i + 1], rule, days[first])
        # What is decided at the close of day i shows in the tester on the day after.
        inside = any(t["entry_date"] <= days[i].isoformat() < t["exit_date"] for t in trades)
        if said != days[i]:
            assert holds == inside, days[i]
            seen.add(holds)
        elif holds:
            assert any(t["entry_date"] == days[i + 1].isoformat() for t in trades), days[i]
    at_once = [t for t in trades if t["entry_date"] == t["exit_date"]]
    assert len(trades) > 1 and (at_once if goal < 1 else seen == {True, False})


def test_a_trading_rule_buys_with_everything_and_sells_everything(year, monkeypatch):
    says = {"now": (True, at("2026-06-09 16:00").date())}
    monkeypatch.setattr(rules, "follow", lambda *_: says["now"])
    monkeypatch.setattr(strategy, "best", lambda *_: (20, 2.5, None))
    monkeypatch.setattr(strategy, "prepare", lambda *_: None)
    year.back = 1600
    rules.start("AAA", "breakout", 10_000, 10, 0)
    rule = one()
    assert (rule["says"]["side"], rule["says"]["dollars"]) == ("buy", 10_000)
    agree(rule)
    assert "keeps AAA" in one()["note"]
    says["now"] = (False, year.now.date())
    rule = one()
    assert (rule["says"]["side"], rule["says"]["shares"]) == ("sell", 100)
    agree(rule)
    assert one()["account"]["cash"] == pytest.approx(10_000) and "waits for a sign" in one()["note"]


def test_three_rules_apart_from_each_other_and_from_the_users_own_account(year):
    practice.start(5000)
    practice.place("AAA", "buy", 1, None, None)
    before = practice.view()
    a = rules.start("AAA", "monthly", 100, 10, 0)
    with pytest.raises(BadTrade, match="already"):
        rules.start("AAA", "monthly", 50, 10, 0)
    b = rules.start("AAA", "fall", 100, 10, 0)
    rules.start("AAA", "fall", 100, 20, 0)
    with pytest.raises(BadTrade, match="up to 3"):
        rules.start("SPY", "monthly", 100, 10, 0)
    rules.answer(a, rules.view()["rules"][0]["says"]["id"], True)
    assert len(practice.orders(rule=a)) == 1 and practice.orders(rule=b) == []
    assert practice.view() == before
    assert portfolio.saved() == []
    order = practice.orders(rule=a)[0]["id"]
    assert practice.cancel(order, b) is False
    assert rules.stop(a) and not rules.stop(a)
    assert practice.orders(rule=a) == [] and practice.view() == before


def test_an_answer_to_something_the_rule_no_longer_says_is_refused(year):
    key = rules.start("AAA", "monthly", 100, 10, 0)
    said = one()["says"]["id"]
    rules.answer(key, said, True)
    with pytest.raises(BadTrade, match="no longer says"):
        rules.answer(key, said, True)
    assert len(practice.orders(rule=key)) == 1


def test_started_on_a_holiday_the_next_money_comes_next_month(year):
    year.now = at("2026-05-02 12:00")  # a Saturday, before May's first trading day
    rules.start("AAA", "monthly", 100, 10, 0)
    assert agree(one())["status"] == "waiting"
    year.now = at("2026-05-04 10:00")
    assert "Jun 1" in one()["note"] and one()["account"]["start"] == 100


def test_the_addresses_and_a_backup(year):
    client = TestClient(main.app)
    assert client.get("/api/practice/rules").json() == {"most": 3, "rules": []}
    body = {"symbol": "aaa", "strategy": "monthly", "amount": 100}
    key = client.post("/api/practice/rules", json=body).json()["id"]
    assert client.post("/api/practice/rules", json=body).status_code == 422
    assert client.get("/api/practice/rules/waiting").json() == {"count": 1}
    said = client.get("/api/practice/rules").json()["rules"][0]["says"]["id"]
    done = client.post(f"/api/practice/rules/{key}/answer", json={"said": said, "agree": True})
    assert done.json()["order"]["status"] == "filled"
    assert client.delete(f"/api/practice/rules/{key}").status_code == 204
    assert client.delete(f"/api/practice/rules/{key}").status_code == 404
    copy = next(c for c in backup.copies() if c["counts"]["rules"])
    backup.restore(backup.content(copy["name"]))
    assert len(practice.orders(rule=key)) == 1 and one()["symbol"] == "AAA"
