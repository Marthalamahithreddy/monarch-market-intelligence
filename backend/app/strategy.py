"""Strategy tester with walk-forward validation.

Rules that keep the result honest:
  * A signal on day t uses prices up to the close of day t and is filled at the next day's open.
  * Settings are chosen on three past years, then traded for the next six months they never saw.
  * Every fill pays a fee, and buy and hold pays the same one.
  * Money outside the market earns interest when that is given, and a rule is only judged by what it made beyond it.
"""

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import market, past
from .indicators import atr, rsi, sma
from .screener import clean

TRAIN_DAYS, TEST_DAYS, WARMUP = 756, 126, 200
CASH = 10_000.0
STOPS = [1.5, 2.5, 4.0]
TARGETS = [3.0, 6.0, None]
STRATEGIES = {
    "breakout": {
        "label": "Breakout",
        "rule": "Buy when the price closes above its highest close of the last N days. "
        "Sell when it closes below its lowest close of the last N/2 days.",
        "settings": [20, 40, 60, 100],
        "setting_label": "N days",
    },
    "trend": {
        "label": "Trend following",
        "rule": "Buy when the N-day average crosses above the 4N-day average. Sell when it crosses back below.",
        "settings": [10, 20, 30, 50],
        "setting_label": "N days",
    },
    "dip": {
        "label": "Dip in an uptrend",
        "rule": "In an uptrend (price above its 200-day average), buy when the 14-day RSI drops below N. "
        "Sell when it recovers above 55.",
        "settings": [30, 35, 40, 45],
        "setting_label": "RSI below N",
    },
}


def signals(df: pd.DataFrame, strategy: str, n: int) -> tuple[pd.Series, pd.Series]:
    """Entry and exit decisions made at each close."""
    close = df["Close"]
    if strategy == "breakout":
        return close > close.shift().rolling(n).max(), close < close.shift().rolling(max(n // 2, 2)).min()
    if strategy == "trend":
        fast, slow = sma(close, n), sma(close, 4 * n)
        above = (fast > slow) & slow.notna()
        was_above = above.shift(fill_value=False)
        # The first day the slow average exists is not a cross.
        return above & ~was_above & slow.shift().notna(), ~above & was_above
    if strategy == "dip":
        strength = rsi(close)
        return (strength < n) & (close > sma(close, 200)), strength > 55
    raise ValueError(f"unknown strategy {strategy}")


def prepare(df: pd.DataFrame, strategy: str, interest: pd.Series | None = None) -> dict:
    """Signals for every setting on the whole history. Safe, because no signal looks ahead.

    `interest` is what $1 of cash earned since the day before. Without it, cash earns nothing.
    """
    settings = STRATEGIES[strategy]["settings"]
    pairs = {n: signals(df, strategy, n) for n in settings}
    return {
        "df": df,
        # Shifted one day: decided at yesterday's close, acted on at today's open.
        "entries": pd.DataFrame({n: p[0] for n, p in pairs.items()}).shift(fill_value=False),
        "exits": pd.DataFrame({n: p[1] for n, p in pairs.items()}).shift(fill_value=False),
        "atr_pct": (atr(df["High"], df["Low"], df["Close"]) / df["Close"]).shift(),
        "interest": np.zeros(len(df)) if interest is None else interest.to_numpy(),
        "combos": list(itertools.product(settings, STOPS, TARGETS)),
    }


@dataclass
class Simulation:
    """Daily values and trades. Every combination of settings has its own column and its own money."""

    value: pd.DataFrame
    trades: list[dict]

    def returns(self) -> pd.DataFrame:
        before = self.value.shift().fillna(CASH)
        return self.value / before - 1


def simulate(prep: dict, start: int, stop: int, combos: list[tuple], fee: float) -> Simulation:
    """Trade bars [start, stop) from cash, closing any position on the last bar.

    A held share is sold at its stop, else at its target, else when the rule says so. A price that opens beyond the
    stop or the target gets the opening price. The day of the purchase counts too, because it was bought at that day's
    first price. If a day touches both, the stop counts: nobody knows which came first. A share is never sold and bought
    again on the same day.
    """
    df = prep["df"].iloc[start:stop]
    names = [c[0] for c in combos]
    entries = prep["entries"].iloc[start:stop][names].to_numpy(copy=True)
    exits = prep["exits"].iloc[start:stop][names].to_numpy(copy=True)
    entries[-1], exits[-1] = False, True
    opened, high, low, close = (df[k].to_numpy(dtype=float) for k in ("Open", "High", "Low", "Close"))
    price = opened.copy()
    price[-1] = close[-1]

    risk = prep["atr_pct"].iloc[start:stop].to_numpy()[:, None]
    # How far away the stop and the target are, as a part of the price paid. No target is NaN, which nothing reaches.
    stops = np.minimum(risk * np.array([c[1] for c in combos]), 0.95)
    targets = risk * np.array([c[2] or np.nan for c in combos])

    earned = prep["interest"][start:stop]
    count = len(combos)
    cash, shares, paid = np.full(count, CASH), np.zeros(count), np.zeros(count)
    floor, goal, since = np.full(count, np.nan), np.full(count, np.nan), np.zeros(count, dtype=int)
    value, trades = np.empty(entries.shape), []

    def sell(j: int, i: int, at: float) -> None:
        cash[j] = shares[j] * at * (1 - fee)
        gained = cash[j] / (shares[j] * paid[j]) - 1 - fee
        trades.append(
            {"column": int(j), "entry": int(since[j]), "exit": i}
            | {"entry_price": paid[j], "exit_price": at, "return": gained}
        )
        shares[j], floor[j], goal[j] = 0, np.nan, np.nan

    for i in range(len(df)):
        cash *= 1 + earned[i]
        held = shares > 0
        fill = np.where(exits[i] & ~entries[i], price[i], np.nan)
        fill = np.where(high[i] >= goal, np.maximum(opened[i], goal), fill)
        fill = np.where(low[i] <= floor, np.minimum(opened[i], floor), fill)
        for j in np.flatnonzero(held & ~np.isnan(fill)):
            sell(j, i, fill[j])
        if price[i] > 0:
            for j in np.flatnonzero(~held & entries[i] & ~exits[i]):
                shares[j], cash[j] = cash[j] / (price[i] * (1 + fee)), 0
                paid[j], since[j] = price[i], i
                floor[j], goal[j] = price[i] * (1 - stops[i, j]), price[i] * (1 + targets[i, j])
                if low[i] <= floor[j]:
                    sell(j, i, floor[j])
                elif high[i] >= goal[j]:
                    sell(j, i, goal[j])
        value[i] = cash + shares * close[i]
    columns = pd.MultiIndex.from_tuples([(n, s, t or 0.0) for n, s, t in combos], names=["setting", "stop", "target"])
    return Simulation(pd.DataFrame(value, index=df.index, columns=columns), trades)


def sharpe(returns: pd.DataFrame, interest: np.ndarray) -> pd.Series:
    """Annualised Sharpe ratio of what was made beyond the interest on cash. No trades scores zero."""
    returns = returns.sub(interest, axis=0)
    spread = returns.std()
    return (returns.mean() / spread.where(spread > 1e-12) * np.sqrt(252)).fillna(0.0)


def _interest(prep: dict, days: pd.DatetimeIndex) -> np.ndarray:
    return pd.Series(prep["interest"], prep["df"].index)[days].to_numpy()


def stats(equity: pd.Series, prep: dict) -> dict:
    """Summary of an equity curve whose first point is the starting money."""
    returns = equity.pct_change().dropna()
    years = max(len(returns) / 252, 1e-9)
    growth = equity.iloc[-1] / equity.iloc[0]
    return {
        "total_return": clean((growth - 1) * 100),
        "annual_return": clean((growth ** (1 / years) - 1) * 100),
        "max_drawdown": clean((equity / equity.cummax() - 1).min() * 100),
        "sharpe": clean(float(sharpe(returns.to_frame(), _interest(prep, returns.index)).iloc[0])),
    }


def trades_of(sim: Simulation) -> list[dict]:
    index = sim.value.index
    return [
        {
            "entry_date": index[t["entry"]].date().isoformat(),
            "exit_date": index[t["exit"]].date().isoformat(),
            "entry": clean(float(t["entry_price"])),
            "exit": clean(float(t["exit_price"])),
            "return_pct": clean(float(t["return"]) * 100),
        }
        for t in sim.trades
    ]


def best(prep: dict, start: int, stop: int, fee: float) -> tuple:
    """The settings with the best return for the risk over bars [start, stop)."""
    train = simulate(prep, start, stop, prep["combos"], fee)
    return prep["combos"][int(np.argmax(sharpe(train.returns(), prep["interest"][start:stop]).to_numpy()))]


def walk_forward(prep: dict, fee: float) -> tuple[pd.Series, list[dict], list[dict]]:
    """Unseen results joined together: returns, trades, and the settings used in each window."""
    df = prep["df"]
    returns, trades, windows = [], [], []
    start = WARMUP + TRAIN_DAYS
    while start + 20 <= len(df):
        stop = min(start + TEST_DAYS, len(df))
        n, s, t = combo = best(prep, start - TRAIN_DAYS, start, fee)
        test = simulate(prep, start, stop, [combo], fee)
        r = test.returns().iloc[:, 0]
        returns.append(r)
        trades += trades_of(test)
        windows.append(
            {
                "start": df.index[start].date().isoformat(),
                "end": df.index[stop - 1].date().isoformat(),
                "setting": n,
                "stop": s,
                "target": t,
                "return_pct": clean(((1 + r).prod() - 1) * 100),
            }
        )
        start = stop
    return pd.concat(returns), trades, windows


def buy_and_hold(df: pd.DataFrame, fee: float) -> pd.Series:
    """Buy at the first open and sell at the last close, paying the fee on both."""
    value = df["Close"] / df["Open"].iloc[0] / (1 + fee)
    value.iloc[-1] *= 1 - fee
    return value


def against_holding(prep: dict, fee: float) -> tuple[pd.Series, pd.Series, list[dict], list[dict]]:
    """What $1 became with the rule and by holding, over the unseen years. Then the trades and the windows."""
    df = prep["df"]
    if len(df) < WARMUP + TRAIN_DAYS + TEST_DAYS:
        raise ValueError("This stock needs at least 4.5 years of price history for an unseen test.")
    returns, trades, windows = walk_forward(prep, fee)

    # Both curves start from the close before the first unseen day.
    first = df.index.get_loc(returns.index[0])
    origin = df.index[first - 1]
    equity = pd.concat([pd.Series({origin: 1.0}), (1 + returns).cumprod()])
    hold = pd.concat([pd.Series({origin: 1.0}), buy_and_hold(df.iloc[first:], fee)])
    return equity, hold, trades, windows


def by_year(lines: pd.DataFrame) -> list[dict]:
    """The gain of each line in each calendar year, in percent. The lines are what $1 became, from 1 on."""
    ends = lines.groupby(lines.index.year).last()
    begins = ends.shift()
    begins.iloc[0] = 1.0
    gains = (ends / begins - 1) * 100
    if lines.index.year[1] > lines.index.year[0]:
        gains = gains.iloc[1:]  # the first day only says where the lines begin
    return [{"year": int(y)} | {k: clean(float(v)) for k, v in row.items()} for y, row in gains.iterrows()]


def run(df: pd.DataFrame, strategy: str, fee: float, interest: pd.Series | None = None) -> dict:
    prep = prepare(df, strategy, interest)
    equity, hold, trades, windows = against_holding(prep, fee)

    everything = simulate(prep, WARMUP, len(df), prep["combos"], fee)
    hindsight = sharpe(everything.returns(), prep["interest"][WARMUP:])
    settings = STRATEGIES[strategy]["settings"]
    grid = [[clean(float(hindsight.xs((n, s), level=("setting", "stop")).median())) for s in STOPS] for n in settings]

    traded = [pd.Timestamp(t[k]) for t in trades for k in ("entry_date", "exit_date")]
    drawn = market.days_to_draw(equity, traded)
    wins = [t for t in trades if t["return_pct"] > 0]
    return {
        "strategy": strategy,
        "fee_pct": fee * 100,
        "interest": past.a_year(None if interest is None else interest[equity.index]),
        "result": stats(equity, prep),
        "hold": stats(hold, prep),
        "years": by_year(pd.DataFrame({"rule": equity, "other": hold})),
        "win_rate": clean(len(wins) / len(trades) * 100) if trades else None,
        "curve": [
            {
                "date": d.date().isoformat(),
                "strategy": clean(a * 10_000),
                "hold": clean(b * 10_000),
                "price": clean(p),
            }
            for d, a, b, p in zip(drawn, equity[drawn], hold[drawn], df["Close"][drawn], strict=True)
        ],
        "trades": trades,
        "windows": windows,
        "heatmap": {"settings": settings, "stops": STOPS, "sharpe": grid},
        "tested": len(prep["combos"]),
    }
