import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_practice import at, world  # noqa: F401  (a fixture)

from app import main, practice, progress, rules, saving, strategy


@pytest.fixture
def year(world):  # noqa: F811
    world.back = 500
    return world


def rising(from_day, before, after):
    return lambda t: before if t < at(from_day) else after


def test_money_that_arrives_is_not_growth():
    curve = [{"date": f"2026-06-{d}", "value": v} for d, v in ((29, 100), (30, 110), (31, 0))[:2]]
    curve += [{"date": "2026-07-01", "value": 231}]
    paid = [(at("2026-06-29 10:00"), 100), (at("2026-07-01 09:30"), 100)]
    assert list(progress.growth(curve, "value", paid)) == pytest.approx([1, 1.1, 1.21])


def test_the_rule_the_users_trades_and_the_fund_from_the_same_day(year):
    year.price |= {"BBB": rising("2026-06-15 00:00", 50.0, 60.0), "AAA": rising("2026-06-17 00:00", 100.0, 110.0)}
    practice.start(1000)
    practice.place("BBB", "buy", 10, None, None)  # half the money, and up a fifth before the rule starts
    year.now = at("2026-06-15 10:00")
    key = rules.start("AAA", "monthly", 100, 10, 0)
    rules.answer(key, rules.view()["rules"][0]["says"]["id"], True)
    year.now = at("2026-06-18 10:00")
    (found,) = progress.view()
    assert (found["since"], found["days"], found["now"], found["early"], found["past"]) == (
        "2026-06-15", 4, 10.0, True, None,
    )  # fmt: skip
    assert found["curve"][0] == {"date": "2026-06-15", "rule": 100, "fund": 100, "own": 100}
    assert found["curve"][-1] == {"date": "2026-06-18", "rule": 110, "fund": 100, "own": 100}


def test_without_trades_of_ones_own_the_line_is_left_out(year):
    practice.start(1000)
    rules.start("AAA", "monthly", 100, 10, 0)
    (found,) = progress.view()
    assert found["own"] is False and set(found["curve"][0]) == {"date", "rule", "fund"}


def test_it_judges_only_after_three_months(year, monkeypatch):
    daily = pd.Series(1.0, index=pd.bdate_range("2018-01-01", periods=1000))
    monkeypatch.setattr(progress, "_tested", lambda *_: daily)
    rules.start("AAA", "monthly", 100, 10, 0)
    year.now = at("2026-09-09 10:00")
    assert progress.view()[0]["early"] and progress.view()[0]["past"] is None
    year.now = at("2026-09-10 10:01")
    found = progress.view()[0]
    assert not found["early"] and found["judge_from"] == "2026-09-10"
    assert found["past"] == {"low": 0, "usual": 0, "high": 0, "place": "alike"}


def test_every_stretch_of_the_past_counts():
    daily = pd.Series([1.1, 1.0, 1.0, 1 / 1.1, 1.0, 1.0, 1.0, 1.0])
    found = progress.stretches(daily, 2)
    ended = [((daily.iloc[i + 1] * daily.iloc[i + 2]) - 1) * 100 for i in range(6)]
    assert found["low"] == round(np.quantile(ended, 0.1), 1) and found["usual"] == 0
    assert progress.stretches(daily, 5) is None


def test_the_past_of_a_saving_rule_ends_where_its_test_ends(bars):
    """With one payment and no more, growth is the value itself. With more, it follows the share once all is spent."""
    daily = saving.daily_growth(bars, bars, "monthly", 0, None)
    close = bars["Close"].loc[daily.index]
    on = bars["Open"].loc[daily.index]
    quiet = daily.index[1:][daily.index[1:].month == daily.index[:-1].month]
    np.testing.assert_allclose(daily[quiet], (close / close.shift())[quiet])
    assert daily.iloc[0] == pytest.approx(close.iloc[0] / on.iloc[0])


def test_the_past_of_a_trading_rule_is_the_unseen_part(bars, monkeypatch):
    """With the same interest on cash as the test and the practice account."""
    interest = pd.Series(0.0002, index=bars.index)
    monkeypatch.setattr(progress.market, "daily", lambda *_: bars)
    monkeypatch.setattr(progress.past, "interest", lambda days: interest)
    progress._tested.clear()
    daily = progress._tested("ZZZ", "breakout", None)
    result = strategy.run(bars, "breakout", progress.FEE, interest)["result"]["total_return"]
    assert (daily.prod() - 1) * 100 == pytest.approx(result)


def test_the_address(year):
    client = TestClient(main.app)
    assert client.get("/api/practice/rules/progress").json() == []
    rules.start("AAA", "monthly", 100, 10, 0)
    assert client.get("/api/practice/rules/progress").json()[0]["early"] is True
