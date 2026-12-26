"""What a mix of stocks and funds would have become: put back in line every January, left alone, and next to a fund.

It begins on the first day on which everything in the mix had a price. It is bought at that day's close, and put back
in line at the close of the first trading day of each year. Every purchase and sale costs the fee. What is not in
stocks or funds is cash and earns what Treasury bills paid.
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import accounts, many, market, own, past, portfolio, strategy

MOST = 20
FUND = portfolio.MARKET[0]
LEAST = 252  # trading days
START = 10_000


def follow(prices: np.ndarray, parts: np.ndarray, earned: np.ndarray, fee: float, again: np.ndarray) -> tuple:
    """The value of $1 at each close, and what each part and the cash are worth at the end.

    `parts` are shares of 1, and the rest is cash. `again` says on which days they are put back in line.
    """
    value = np.empty(len(prices))
    held, cash = np.zeros(len(parts)), 1.0
    turns = [0, *np.flatnonzero(again[1:]) + 1]
    for start, stop in zip(turns, [*turns[1:], len(prices) - 1], strict=True):
        total = held.sum() + cash
        # The fee depends on what is traded, which depends on what is left after the fee. A few rounds settle it.
        after = total
        for _ in range(5):
            after = total - fee * np.abs(parts * after - held).sum()
        held, cash = parts * after, (1 - parts.sum()) * after
        days = slice(start, stop + 1)
        each = held * prices[days] / prices[start]
        waiting = cash * np.cumprod(np.r_[1.0, 1 + earned[start + 1 : stop + 1]])
        value[days] = each.sum(axis=1) + waiting
        value[start] = after
        held, cash = each[-1], waiting[-1]
    return value, held, cash


def _summary(value: pd.Series) -> dict:
    top = value.cummax()
    low = (value / top - 1).idxmin()
    high = value[:low].idxmax()
    back = value[low:][value[low:] >= value[high]]
    years = (value.index[-1] - value.index[0]).days / 365.25
    return {
        "value": round(float(value.iloc[-1]) * START, 2),
        "annual_return": round((float(value.iloc[-1]) ** (1 / years) - 1) * 100, 2),
        "fall": round((float(value[low] / value[high]) - 1) * 100, 2),
        "high": high.date().isoformat(),
        "low": low.date().isoformat(),
        "back": back.index[0].date().isoformat() if len(back) else None,
    }


def run(prices: dict[str, pd.DataFrame], parts: dict[str, float], fee: float) -> dict:
    """`parts` are percent by ticker. `prices` holds those and the fund, with dividends put back in."""
    if not parts or min(parts.values()) <= 0:
        raise ValueError("Each part must be more than 0 percent.")
    if sum(parts.values()) > 100 + 1e-6:
        raise ValueError("The parts add up to more than 100 percent.")
    closes = pd.DataFrame({s: df["Close"] for s, df in prices.items()}).dropna()
    youngest = max(prices, key=lambda s: prices[s].index[0])
    if len(closes) < LEAST:
        raise ValueError(f"This mix needs a year of prices for all its parts. {youngest} has the shortest history.")
    interest = past.interest(closes.index)
    earned = np.zeros(len(closes)) if interest is None else interest.to_numpy()
    shares = np.array(list(parts.values())) / 100
    if sum(parts.values()) > 100 - 1e-6:
        shares = shares / shares.sum()
    mine, fund = closes[list(parts)].to_numpy(), closes[[FUND]].to_numpy()
    january = np.r_[False, np.diff(closes.index.year) > 0]
    never = np.zeros(len(closes), dtype=bool)
    mix, _, _ = follow(mine, shares, earned, fee, january)
    alone, held, cash = follow(mine, shares, earned, fee, never)
    lines = pd.DataFrame(
        {"mix": mix, "alone": alone, "fund": follow(fund, np.ones(1), earned, fee, never)[0]}, closes.index
    )
    drawn = market.days_to_draw(lines["mix"])
    now = 100 * np.r_[held, cash] / alone[-1]
    return {
        "parts": [
            {"symbol": s, "percent": p, "now": round(float(n), 1)}
            for (s, p), n in zip(parts.items(), now[:-1], strict=True)
        ],
        "cash": round(100 * (1 - float(shares.sum())), 4),
        "cash_now": round(float(now[-1]), 1),
        "interest": past.a_year(interest),
        "youngest": youngest,
        "fee_pct": fee * 100,
        **{k: _summary(lines[k]) for k in lines},
        "years": strategy.by_year(lines),
        "curve": [
            {"date": d.date().isoformat()} | {k: round(float(v) * START, 2) for k, v in row.items()}
            for d, row in lines.loc[drawn].iterrows()
        ],
    }


def test(parts: dict[str, float], fee: float) -> dict:
    symbols = list(dict.fromkeys([*parts, FUND]))
    with ThreadPoolExecutor(3) as pool:
        prices = dict(zip(symbols, pool.map(lambda s: many.prices(s, True), symbols), strict=True))
    return run(prices, parts, fee)


def mine() -> dict:
    """What the user owns now, as parts of a hundred. A home and other things without a daily price are left out."""
    out = portfolio.overview(portfolio.work_out(accounts.trades("all")))
    if not out["complete"]:
        raise ValueError("A price of something you own is missing right now. Try again in a minute.")
    found = {h["symbol"]: h["value"] for h in out["holdings"] if h["value"] > 0}
    things = own.saved()
    cash = sum(x["value"] for x in things if x["kind"] == "cash")
    for symbol in [s for s in found if portfolio.MONEY_MARKET.fullmatch(s)]:
        cash += found.pop(symbol)
    kept = dict(sorted(found.items(), key=lambda x: -x[1])[:MOST])
    whole = sum(kept.values()) + cash
    out = {"parts": [], "smaller": len(found) - len(kept), "other": any(x["kind"] != "cash" for x in things)}
    if not kept:
        return out
    # In tenths of a percent that add up to exactly 100: the largest remainders are rounded up.
    exact = np.array([*kept.values(), cash]) / whole * 1000
    tenths = np.floor(exact).astype(int)
    tenths[np.argsort(tenths - exact)[: 1000 - tenths.sum()]] += 1
    return out | {"parts": [{"symbol": s, "percent": t / 10} for s, t in zip(kept, tenths.tolist(), strict=False) if t]}
