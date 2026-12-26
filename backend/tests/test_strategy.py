import numpy as np
import pandas as pd
import pytest

from app import strategy
from app.strategy import STRATEGIES, TEST_DAYS, TRAIN_DAYS, WARMUP

FEE = 0.001


@pytest.mark.parametrize("name", STRATEGIES)
def test_signals_never_change_when_future_bars_arrive(bars, name):
    for n in STRATEGIES[name]["settings"]:
        full = strategy.signals(bars, name, n)
        for cut in (300, 777, 1234):
            early = strategy.signals(bars.iloc[:cut], name, n)
            for a, b in zip(early, full, strict=True):
                pd.testing.assert_series_equal(a, b.iloc[:cut])


@pytest.mark.parametrize("name", STRATEGIES)
def test_future_prices_cannot_change_past_results(bars, name):
    """Replace everything after the first unseen window. That window must not move."""
    cut = WARMUP + TRAIN_DAYS + TEST_DAYS
    changed = bars.copy()
    changed.iloc[cut:] *= np.linspace(1, 5, len(bars) - cut)[:, None]
    one, _, w1 = strategy.walk_forward(strategy.prepare(bars, name), FEE)
    two, _, w2 = strategy.walk_forward(strategy.prepare(changed, name), FEE)
    assert w1[0] == w2[0]
    np.testing.assert_allclose(one.iloc[:TEST_DAYS], two.iloc[:TEST_DAYS])


def reference(prep, start, stop, combo, fee, earned=None):
    """A plain loop that applies the same trading rules, one combination at a time."""
    n, stop_atr, target_atr = combo
    df = prep["df"].iloc[start:stop]
    entries, exits = prep["entries"][n].iloc[start:stop], prep["exits"][n].iloc[start:stop]
    risk = prep["atr_pct"].iloc[start:stop]
    cash, shares, curve, sl, tp = 1.0, 0.0, [], 0.0, np.inf
    last = len(df) - 1
    for i, (o, h, low, c) in enumerate(df[["Open", "High", "Low", "Close"]].to_numpy()):
        if earned is not None:
            cash += cash * earned.iloc[start + i]
        if shares:
            fill = None
            if low <= sl:
                fill = min(o, sl)
            elif h >= tp:
                fill = max(o, tp)
            elif i == last:
                fill = c
            elif exits.iloc[i]:
                fill = o
            if fill is not None:
                cash, shares = shares * fill * (1 - fee), 0.0
        elif entries.iloc[i] and not exits.iloc[i] and i != last:
            shares, cash = cash / (o * (1 + fee)), 0.0
            sl = o * (1 - stop_atr * risk.iloc[i])
            tp = o * (1 + target_atr * risk.iloc[i]) if target_atr else np.inf
            if low <= sl or h >= tp:  # reached on the day it was bought
                cash, shares = shares * (sl if low <= sl else tp) * (1 - fee), 0.0
        curve.append(cash + shares * c)
    return np.array(curve)


@pytest.mark.parametrize("pays", [False, True])
@pytest.mark.parametrize("name", STRATEGIES)
def test_the_tester_matches_an_independent_simulator(bars, name, pays):
    earned = pd.Series(np.linspace(0, 0.0004, len(bars)), bars.index) if pays else None
    prep = strategy.prepare(bars, name, earned)
    ours = strategy.simulate(prep, WARMUP, len(bars), prep["combos"], FEE).value.to_numpy() / strategy.CASH
    for column, combo in enumerate(prep["combos"]):
        np.testing.assert_allclose(
            ours[:, column], reference(prep, WARMUP, len(bars), combo, FEE, earned), rtol=1e-6, err_msg=str(combo)
        )


def test_run_reports_consistent_numbers(bars):
    out = strategy.run(bars, "breakout", FEE)
    curve = out["curve"]
    assert curve[0]["strategy"] == curve[0]["hold"] == 10_000
    assert curve[-1]["strategy"] == pytest.approx(10_000 * (1 + out["result"]["total_return"] / 100))
    compounded = np.prod([1 + t["return_pct"] / 100 for t in out["trades"]])
    assert curve[-1]["strategy"] / 10_000 == pytest.approx(compounded, rel=0.002)
    first = WARMUP + TRAIN_DAYS
    paid = bars["Open"].iloc[first] * (1 + FEE)
    assert curve[-1]["hold"] / 10_000 == pytest.approx(bars["Close"].iloc[-1] * (1 - FEE) / paid)
    assert len(curve) == len(bars) - first + 1


def test_windows_join_up_without_overlap(bars):
    windows = strategy.run(bars, "trend", 0)["windows"]
    for a, b in zip(windows, windows[1:], strict=False):
        assert a["end"] < b["start"]


def test_short_history_is_refused(bars):
    with pytest.raises(ValueError, match="4.5 years"):
        strategy.run(bars.iloc[:500], "trend", 0)


def test_random_prices_give_no_strategy_an_edge():
    """With no trend and no fees there is nothing to find, so the average result should be near zero."""
    n, results = 1700, []
    for seed in range(12):
        rng = np.random.default_rng(seed)
        close = 100 * np.exp(np.cumsum(rng.normal(-(0.016**2) / 2, 0.016, n)))
        open_ = np.r_[100, close[:-1]]
        spread = np.abs(rng.normal(0, 0.004, (2, n)))
        df = pd.DataFrame(
            {
                "Open": open_,
                "High": np.maximum(open_, close) * (1 + spread[0]),
                "Low": np.minimum(open_, close) * (1 - spread[1]),
                "Close": close,
            },
            index=pd.bdate_range("2018-01-01", periods=n),
        )
        results += [strategy.run(df, name, 0)["result"]["annual_return"] for name in STRATEGIES]
    error = np.std(results) / np.sqrt(len(results))
    assert abs(np.mean(results)) < 3 * error + 0.5


def one_trade(low: float, high: float) -> list[dict]:
    """Bought at 100 on the second day, with a stop at 90 and a target at 120."""
    days = pd.bdate_range("2026-01-05", periods=4)
    df = pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0}, days)
    df.loc[days[1], ["Low", "High"]] = low, high
    buy = pd.DataFrame({20: [False, True, False, False]}, days)
    prep = {"df": df, "entries": buy, "exits": buy & False, "atr_pct": pd.Series(0.1, days), "interest": np.zeros(4)}
    return strategy.simulate(prep, 0, 4, [(20, 1.0, 2.0)], 0).trades


@pytest.mark.parametrize(
    ("low", "high", "price"), [(89, 101, 90), (99, 121, 120), (89, 121, 90)], ids=["stop", "target", "both"]
)
def test_a_stop_or_target_counts_on_the_day_of_the_purchase(low, high, price):
    (trade,) = one_trade(low, high)
    assert (trade["entry"], trade["exit"]) == (1, 1) and trade["exit_price"] == pytest.approx(price)


def test_a_quiet_first_day_sells_nothing():
    assert one_trade(95, 110)[0]["exit"] == 3


def test_interest_is_not_taken_for_skill():
    """A rule that never trades earns the interest, scores zero, and is not chosen for it."""
    days = pd.bdate_range("2018-01-01", periods=1500)
    still = pd.DataFrame({"Open": 50.0, "High": 50.5, "Low": 49.5, "Close": 50.0}, days)
    earned = pd.Series(np.linspace(0.0001, 0.0002, 1500), days)
    out = strategy.run(still, "breakout", 0.001, earned)
    assert out["trades"] == [] and out["result"]["sharpe"] == 0
    unseen = earned.iloc[WARMUP + TRAIN_DAYS :]
    assert out["result"]["total_return"] == pytest.approx(((1 + unseen).prod() - 1) * 100, abs=0.01)
    assert out["hold"]["total_return"] == pytest.approx(-0.2, abs=0.01)  # the shares paid nothing, only the fees
    assert set(np.ravel(out["heatmap"]["sharpe"])) == {0}


def test_without_rates_nothing_is_earned(bars):
    plain, zero = strategy.run(bars, "dip", FEE), strategy.run(bars, "dip", FEE, pd.Series(0.0, bars.index))
    assert plain.pop("interest") is None and zero.pop("interest") == 0 and plain == zero


def test_the_years_multiply_to_the_whole(bars):
    out = strategy.run(bars, "breakout", FEE)
    for line, whole in (("rule", out["result"]), ("other", out["hold"])):
        made = np.prod([1 + y[line] / 100 for y in out["years"]])
        assert made == pytest.approx(1 + whole["total_return"] / 100, rel=1e-3)
    assert [y["year"] for y in out["years"]] == sorted(
        {int(w[k][:4]) for w in out["windows"] for k in ("start", "end")}
    )


def test_a_year_begins_where_the_last_one_ended():
    days = pd.DatetimeIndex(["2023-12-29", "2024-01-02", "2024-12-31", "2025-06-30"])
    got = strategy.by_year(pd.DataFrame({"rule": [1.0, 1.1, 1.2, 0.9]}, days))
    assert [(y["year"], round(y["rule"], 6)) for y in got] == [(2024, 20.0), (2025, -25.0)]
