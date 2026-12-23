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


def reference(prep, start, stop, combo, fee):
    """A plain loop that applies the same trading rules, written without vectorbt."""
    n, stop_atr, target_atr = combo
    df = prep["df"].iloc[start:stop]
    entries, exits = prep["entries"][n].iloc[start:stop], prep["exits"][n].iloc[start:stop]
    risk = prep["atr_pct"].iloc[start:stop]
    cash, shares, curve, sl, tp = 1.0, 0.0, [], 0.0, np.inf
    last = len(df) - 1
    for i, (o, h, low, c) in enumerate(df[["Open", "High", "Low", "Close"]].to_numpy()):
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
        curve.append(cash + shares * c)
    return np.array(curve)


@pytest.mark.parametrize("name", STRATEGIES)
def test_vectorbt_matches_an_independent_simulator(bars, name):
    prep = strategy.prepare(bars, name)
    pf = strategy.simulate(prep, WARMUP, len(bars), prep["combos"], FEE)
    ours = pf.value().to_numpy() / 10_000
    for column, combo in enumerate(prep["combos"]):
        np.testing.assert_allclose(
            ours[:, column], reference(prep, WARMUP, len(bars), combo, FEE), rtol=1e-6, err_msg=str(combo)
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
