"""A mix of stocks and funds, checked against a walk that goes through it day by day."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_portfolio import world  # noqa: F401  (a fixture)

from app import blend, main, many, market, own, past, portfolio

client = TestClient(main.app)
DAYS = pd.bdate_range("2019-03-04", "2023-06-30")


def made(seed, days=DAYS, drift=0.0004):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"Close": 100 * np.exp(np.cumsum(rng.normal(drift, 0.012, len(days))))}, days)


@pytest.fixture
def rates(monkeypatch):
    months = pd.period_range("2018-01", "2023-06", freq="M").astype(str)
    monkeypatch.setattr(past, "returns", lambda: {m: [1.0, 0.3] for m in months})


def walk(prices, parts, fee, yearly):
    """Shares and dollars, one day at a time."""
    closes = pd.DataFrame({s: prices[s]["Close"] for s in parts}).dropna()
    earned = past.interest(closes.index)
    weights = {s: p / 100 for s, p in parts.items()}
    shares, cash, out, before = dict.fromkeys(parts, 0.0), 10_000.0, [], None
    for day, row in closes.iterrows():
        cash *= 1 + earned[day]
        if before is None or (yearly and day.year != before.year):
            total = cash + sum(shares[s] * row[s] for s in parts)
            low, high = 0.9 * total, total  # what is left once the fee is paid, found by halving
            for _ in range(80):
                after = (low + high) / 2
                cost = fee * sum(abs(weights[s] * after - shares[s] * row[s]) for s in parts)
                low, high = (after, high) if after + cost < total else (low, after)
            shares = {s: weights[s] * after / row[s] for s in parts}
            cash = after * (1 - sum(weights.values()))
        before = day
        out.append(cash + sum(shares[s] * row[s] for s in parts))
    return np.array(out)


@pytest.mark.parametrize("fee", [0, 0.01])
@pytest.mark.parametrize("parts", [{"A": 60, "B": 40}, {"A": 33.3, "B": 20, "SPY": 10}, {"SPY": 100}, {"A": 5}])
def test_it_matches_a_day_by_day_walk(rates, parts, fee):
    prices = {"A": made(1), "B": made(2), "SPY": made(3)}
    out = blend.run(prices, parts, fee)
    mix, alone = walk(prices, parts, fee, True), walk(prices, parts, fee, False)
    assert [p["mix"] for p in out["curve"]] == pytest.approx(list(mix), abs=0.01)
    assert [p["alone"] for p in out["curve"]] == pytest.approx(list(alone), abs=0.01)
    assert out["mix"]["value"] == pytest.approx(mix[-1], abs=0.01)
    assert out["mix"]["fall"] == pytest.approx((mix / np.maximum.accumulate(mix) - 1).min() * 100, abs=0.01)
    assert sum(p["now"] for p in out["parts"]) + out["cash_now"] == pytest.approx(100, abs=0.3)
    assert np.prod([1 + y["mix"] / 100 for y in out["years"]]) == pytest.approx(mix[-1] / 10_000, rel=1e-3)
    assert [y["year"] for y in out["years"]] == [2019, 2020, 2021, 2022, 2023]


def test_all_in_the_fund_is_the_fund(rates):
    out = blend.run({"SPY": made(3)}, {"SPY": 100}, 0.001)
    assert out["mix"] == out["fund"] == out["alone"] and out["cash"] == 0


def test_a_fall_that_was_made_up_for_and_one_that_was_not(rates):
    price = np.r_[np.full(300, 100.0), np.linspace(100, 50, 100), np.linspace(50, 120, 100), np.full(50, 110.0)]
    days = pd.bdate_range("2020-01-01", periods=len(price))
    up = blend.run({"SPY": pd.DataFrame({"Close": price}, days)}, {"SPY": 100}, 0)["mix"]
    assert (up["fall"], up["low"]) == (-50, days[399].date().isoformat()) and up["back"] > up["low"]
    down = blend.run({"SPY": pd.DataFrame({"Close": price[:420]}, days[:420])}, {"SPY": 100}, 0)["mix"]
    assert down["back"] is None


def test_it_begins_with_the_youngest(rates):
    prices = {"A": made(1), "B": made(2, DAYS[300:]), "SPY": made(3)}
    out = blend.run(prices, {"A": 50, "B": 50}, 0)
    assert out["youngest"] == "B" and out["curve"][0]["date"] == DAYS[300].date().isoformat()
    with pytest.raises(ValueError, match="B has the shortest"):
        blend.run(prices | {"B": made(2, DAYS[-100:])}, {"A": 50, "B": 50}, 0)


def test_the_address(monkeypatch, rates):
    asked = []

    def prices(symbol, adjusted):
        asked.append((symbol, adjusted))
        if symbol == "NONE":
            raise market.DataUnavailable("No price history found for NONE.")
        return made(len(symbol))

    monkeypatch.setattr(many, "prices", prices)
    main._mix.clear()

    def ask(*parts):
        return client.post("/api/backtest/mix", json={"parts": [{"symbol": s, "percent": p} for s, p in parts]})

    out = ask(("a", 30), ("brk.b", 20), ("A", 10)).json()
    assert [(p["symbol"], p["percent"]) for p in out["parts"]] == [("A", 40), ("BRK-B", 20)] and out["cash"] == 40
    assert sorted(asked) == [("A", True), ("BRK-B", True), ("SPY", True)] and out["interest"] == pytest.approx(
        3.66, abs=0.05
    )
    assert ask(("A", 60), ("B", 41)).status_code == 422 and ask(("A", 0)).status_code == 422
    assert ask().status_code == 422 and ask(*[(f"A{i}", 1) for i in range(21)]).status_code == 422
    assert ask(("NONE", 50)).status_code == 404
    main._mix.clear()


def test_what_the_user_owns_adds_up_to_a_hundred(monkeypatch, world):  # noqa: F811
    held = [{"symbol": f"S{i}", "value": v} for i, v in enumerate((100.0, 100.0, 90.0))]
    held.append({"symbol": "SPAXX", "value": 10.0})
    monkeypatch.setattr(portfolio, "overview", lambda *_: {"complete": True, "holdings": held})
    assert client.get("/api/backtest/mix/mine").json()["parts"][0] == {"symbol": "S0", "percent": 33.3}
    own.add({"kind": "cash", "name": "", "value": 0.03, "day": date(2026, 1, 2), "account": 1})
    own.add({"kind": "property", "name": "Home", "value": 9e5, "day": date(2026, 1, 2), "account": 1})
    out = blend.mine()
    assert (out["smaller"], out["other"]) == (0, True)
    assert sum(p["percent"] for p in out["parts"]) == pytest.approx(96.66, abs=0.1)  # the money-market fund is cash
    held[:] = [{"symbol": f"S{i}", "value": 30.0 - i} for i in range(25)]
    out = blend.mine()
    assert len(out["parts"]) == 20 and out["smaller"] == 5
    monkeypatch.setattr(portfolio, "overview", lambda *_: {"complete": False, "holdings": held})
    assert client.get("/api/backtest/mix/mine").status_code == 422
