"""Two rules for people who save a little every month: buy at once, or wait for the price to fall.

* The same money arrives on the first trading day of every month, whichever rule is used.
* A fall is measured to the close of the day before, and the purchase is made at the next day's open.
* Nothing is ever sold. Money that is waiting earns interest when that is given, and nothing otherwise.
"""

import numpy as np
import pandas as pd

from . import market, past, strategy

YEAR = 252  # trading days. A fall is measured from the highest close of this many.
SIZES = [5, 10, 15, 20, 30]
RULES = {
    "monthly": {
        "label": "Buy every month",
        "rule": "Buy for the same amount on the first trading day of every month, whatever the price. Never sell.",
        "saves": True,
    },
    "fall": {
        "label": "Buy after a fall",
        "rule": "Put the same amount aside every month. Buy with all of it once the price is this far below its "
        "highest close of the past year. Never sell.",
        "saves": True,
    },
}


def fallen(close: pd.Series, fall: float) -> np.ndarray:
    """Whether to buy at each day's open, known from the closes before it."""
    below = close <= close.rolling(YEAR).max() * (1 - fall / 100)
    return below.shift(fill_value=False).to_numpy()


def save(
    df: pd.DataFrame, paydays: np.ndarray, buy: np.ndarray, amount: float, fee: float, interest: pd.Series | None = None
) -> dict:
    """Follow one rule day by day. `buy` says on which days waiting money may be spent.

    `interest` is what $1 that waits earned since the day before.
    """
    earned = np.zeros(len(df)) if interest is None else interest[df.index].to_numpy()
    cash = shares = 0.0
    value, spent, idle = np.empty(len(df)), np.zeros(len(df)), np.empty(len(df))
    for i, (opened, close) in enumerate(df[["Open", "Close"]].to_numpy()):
        cash *= 1 + earned[i]
        if paydays[i]:
            cash += amount
        if cash and buy[i]:
            shares += cash / (opened * (1 + fee))
            spent[i], cash = cash, 0.0
        value[i], idle[i] = shares * close + cash, cash
    return {"value": value, "spent": spent, "idle": idle}


def _summary(value: np.ndarray, paid: np.ndarray, buys: int, idle: float = 0.0) -> dict:
    return {
        "value": round(float(value[-1]), 2),
        "gain": round(float(value[-1] - paid[-1]), 2),
        "lowest": round(float(min(0, (value / paid - 1).min() * 100)), 2),
        "buys": buys,
        "waiting": round(idle, 2),
    }


def _tested(adjusted: pd.DataFrame, plain: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int, np.ndarray]:
    """Both kinds of prices on the same days, where the test begins, and the days on which money arrives."""
    days = adjusted.index.intersection(plain.index)
    if len(days) < 3 * YEAR:
        raise ValueError("This stock needs at least 3 years of price history for this test.")
    month = days.year * 12 + days.month
    first = next(i for i in range(YEAR, len(days)) if month[i] != month[i - 1])
    return adjusted.loc[days], plain.loc[days], first, np.r_[True, month[1:] != month[:-1]][first:]


def daily_growth(
    adjusted: pd.DataFrame,
    plain: pd.DataFrame,
    rule: str,
    fee: float,
    fall: float | None,
    interest: pd.Series | None = None,
) -> pd.Series:
    """What each dollar became from one day to the next, so that money that arrives does not count as growth."""
    adjusted, plain, first, paydays = _tested(adjusted, plain)
    buy = paydays if rule == "monthly" else fallen(plain["Close"], fall)[first:]
    value = save(adjusted.iloc[first:], paydays, buy, 1.0, fee, interest)["value"]
    return pd.Series(_growth(value, paydays), index=adjusted.index[first:])


def _growth(value: np.ndarray, arrived: np.ndarray) -> np.ndarray:
    return value / (np.r_[0.0, value[:-1]] + arrived)


def against_monthly(
    adjusted: pd.DataFrame,
    plain: pd.DataFrame,
    fee: float,
    amount: float,
    fall: float,
    interest: pd.Series | None = None,
) -> dict:
    """What waiting for a fall and buying every month ended with, and since when."""
    adjusted, plain, first, paydays = _tested(adjusted, plain)
    df = adjusted.iloc[first:]
    waited = save(df, paydays, fallen(plain["Close"], fall)[first:], amount, fee, interest)
    every = save(df, paydays, paydays, amount, fee)
    return {"since": df.index[0], "rule": float(waited["value"][-1]), "other": float(every["value"][-1])}


def run(
    adjusted: pd.DataFrame,
    plain: pd.DataFrame,
    rule: str,
    fee: float,
    amount: float,
    fall: float,
    interest: pd.Series | None = None,
) -> dict:
    """`adjusted` has dividends put back in, for the results. `plain` has the prices people saw, for the falls."""
    adjusted, plain, first, paydays = _tested(adjusted, plain)
    df, seen = adjusted.iloc[first:], plain.iloc[first:]
    paid = np.cumsum(paydays) * amount
    total = float(paid[-1])

    def waited(size: float) -> dict:
        return save(df, paydays, fallen(plain["Close"], size)[first:], amount, fee, interest)

    every = save(df, paydays, paydays, amount, fee)
    monthly = _summary(every["value"], paid, int(paydays.sum()))
    if rule == "monthly":
        mine, result = every, monthly
        other = total / (df["Open"].iloc[0] * (1 + fee)) * df["Close"].to_numpy()
        arrived = np.r_[total, np.zeros(len(df) - 1)]
        against = _summary(other, np.full(len(df), total), 1)
        sizes = []
    else:
        mine = waited(fall)
        result = _summary(mine["value"], paid, int((mine["spent"] > 0).sum()), float(mine["idle"][-1]))
        other, against = every["value"], monthly
        arrived = paydays * amount
        sizes = []
        for size in sorted({*SIZES, fall}):
            tried = waited(size)
            sizes.append(
                {
                    "fall": size,
                    "value": round(float(tried["value"][-1]), 2),
                    "buys": int((tried["spent"] > 0).sum()),
                    "waiting": round(float(tried["idle"][-1]), 2),
                }
            )
    grown = {"rule": _growth(mine["value"], paydays * amount), "other": _growth(other, arrived)}
    shown = df.index.isin(market.days_to_draw(pd.Series(mine["value"], df.index), df.index[mine["spent"] > 0]))
    dates = [d.date().isoformat() for d in df.index]
    return {
        "strategy": rule,
        "fee_pct": fee * 100,
        "amount": amount,
        "interest": past.a_year(None if interest is None else interest[df.index]),
        "fall": fall if rule == "fall" else None,
        "paid": total,
        "result": result,
        "against": against,
        "curve": [
            {"date": d, "mine": round(float(a), 2), "other": round(float(b), 2), "paid": float(p), "price": float(c)}
            for d, a, b, p, c, drawn in zip(dates, mine["value"], other, paid, seen["Close"], shown, strict=True)
            if drawn
        ],
        "buys": [
            {"date": dates[i], "spent": round(float(mine["spent"][i]), 2), "price": float(seen["Open"].iloc[i])}
            for i in np.flatnonzero(mine["spent"])
        ],
        "sizes": sizes,
        "years": strategy.by_year(pd.DataFrame(grown, df.index).cumprod()),
    }
