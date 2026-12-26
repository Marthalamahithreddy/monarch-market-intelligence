"""One rule on many stocks: the same numbers as the tester gives for each, and stocks chosen without a look at them."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import main, many, market, portfolio, saving, strategy, watchlist

client = TestClient(main.app)


@pytest.fixture
def prices(monkeypatch, bars):
    asked = []

    def daily(symbol, years, adjusted):
        asked.append((symbol, adjusted))
        if symbol == "NONE":
            raise market.DataUnavailable("No price history found for NONE.")
        return bars.iloc[:300] if symbol == "NEW" else bars

    fake = lambda *a: daily(*a)  # noqa: E731
    fake.__wrapped__ = daily
    monkeypatch.setattr(market, "daily", fake)
    main._one_of_many.clear()
    main._backtest.clear()
    yield asked
    main._one_of_many.clear()
    main._backtest.clear()


@pytest.mark.parametrize("rule", strategy.STRATEGIES)
def test_each_stock_gets_what_the_tester_says(prices, bars, rule):
    full = strategy.run(bars, rule, 0.0005)
    got = client.post("/api/backtest/one", json={"symbol": "abc", "strategy": rule}).json()
    assert (got["symbol"], got["since"]) == ("ABC", full["windows"][0]["start"])
    assert (got["rule"], got["other"]) == (full["result"]["annual_return"], full["hold"]["annual_return"])
    assert (got["rule_drop"], got["other_drop"]) == (full["result"]["max_drawdown"], full["hold"]["max_drawdown"])


def test_waiting_for_a_fall_too(prices, bars):
    full = saving.run(bars, bars, "fall", 0.0005, 50, 15)
    asked = {"symbol": "ABC", "strategy": "fall", "amount": 50, "fall": 15}
    got = client.post("/api/backtest/one", json=asked).json()
    assert got["rule"] == pytest.approx(full["result"]["value"], abs=0.01)
    assert got["other"] == pytest.approx(full["against"]["value"], abs=0.01)
    assert got["since"] == full["curve"][0]["date"]


def test_what_cannot_be_tested_says_so(prices):
    def status(symbol, rule):
        return client.post("/api/backtest/one", json={"symbol": symbol, "strategy": rule}).status_code

    assert [status("NEW", r) for r in ("trend", "dip", "breakout", "fall")] == [422] * 4
    assert status("ABC", "monthly") == 422 and status("NONE", "trend") == 404


def test_an_answer_is_kept_but_the_prices_are_not_asked_twice(prices):
    for _ in range(2):
        client.post("/api/backtest/one", json={"symbol": "ABC", "strategy": "trend"})
    assert prices == [("ABC", True)]


def test_a_day_old_copy_of_the_prices_is_used(prices, bars):
    path = market.daily_path("OLD", market.ALL_YEARS, True)
    path.parent.mkdir(parents=True, exist_ok=True)
    bars.to_parquet(path)
    try:
        assert len(many.prices("OLD", True)) == len(bars) and prices == []
    finally:
        path.unlink()


def test_the_companies_come_from_every_sector_whatever_the_order(monkeypatch):
    rows = [{"symbol": f"{s}{i:02d}", "sector": s} for s, n in (("A", 250), ("B", 200), ("C", 53)) for i in range(n)]
    table = pd.DataFrame(rows)
    monkeypatch.setattr(market, "members", lambda: table)
    first = many.spread()
    assert len(set(first)) == 30 and [sum(x[0] == s for x in first) for s in "ABC"] == [15, 12, 3]
    monkeypatch.setattr(market, "members", lambda: table.sample(frac=1, random_state=1))
    assert many.spread() == first


def test_mine_is_what_i_own_and_then_what_i_watch(monkeypatch):
    monkeypatch.setattr(portfolio, "held", lambda: ["KO", "SPY"])
    monkeypatch.setattr(watchlist, "saved", lambda: (["AAPL", "KO"], 5))
    assert client.get("/api/backtest/stocks?which=mine").json() == {"symbols": ["KO", "SPY", "AAPL"], "of": 3}
    monkeypatch.setattr(watchlist, "saved", lambda: ([f"S{i}" for i in range(40)], 5))
    out = client.get("/api/backtest/stocks?which=mine").json()
    assert len(out["symbols"]) == 30 and out["of"] == 42
    assert client.get("/api/backtest/stocks?which=best").status_code == 422
