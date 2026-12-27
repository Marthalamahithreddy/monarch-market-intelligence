"""How practising goes: a rule next to the user's own trades and an S&P 500 fund, and next to the rule's own past.

The accounts hold different amounts and get money on different days, so they are compared by what each $100 became.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np
import pandas as pd

from . import market, past, practice, rules, saving, strategy
from .cache import ttl_cache

log = logging.getLogger(__name__)
SOON = pd.DateOffset(months=3)  # before this, luck says more than the rule
FEE = 0.0005  # as the tester starts with
MIDDLE = (0.1, 0.5, 0.9)  # 8 in 10 stretches of the past end between the outer two


def growth(curve: list[dict], key: str, paid: list[tuple[datetime, float]]) -> pd.Series:
    """What one dollar became by the end of each day. Money that arrives is not a gain."""
    value = pd.Series([p[key] for p in curve], index=pd.DatetimeIndex([p["date"] for p in curve]), dtype=float)
    arrived = np.zeros(len(value))
    arrived[0] = paid[0][1]
    for at, amount in paid[1:]:
        day = pd.Timestamp(at.astimezone(market.NY).date())
        arrived[min(value.index.searchsorted(day), len(value) - 1)] += amount
    return (value / (value.shift(fill_value=0.0) + arrived)).cumprod()


@ttl_cache(24 * 3600)
def _tested(symbol: str, name: str, fall: float | None) -> pd.Series:
    """The rule's daily growth in its test, with interest on cash, as practice accounts pay it."""
    adjusted = market.daily(symbol, market.ALL_YEARS, True)
    interest = past.interest(adjusted.index)
    if name in saving.RULES:
        return saving.daily_growth(adjusted, market.daily(symbol, market.ALL_YEARS, False), name, FEE, fall, interest)
    if len(adjusted) < strategy.WARMUP + strategy.TRAIN_DAYS + strategy.TEST_DAYS:
        raise ValueError("This stock's history is too short for the test.")
    return 1 + strategy.walk_forward(strategy.prepare(adjusted, name, interest), FEE)[0]


def stretches(daily: pd.Series, days: int) -> dict | None:
    """How every stretch of this many trading days ended in the test, in percent. None if the test is too short."""
    if len(daily) < 2 * days:
        return None
    total = np.log(daily).cumsum().to_numpy()
    ended = (np.exp(total[days:] - total[:-days]) - 1) * 100
    low, usual, high = (round(float(v), 1) for v in np.quantile(ended, MIDDLE))
    return {"low": low, "usual": usual, "high": high}


def _past(rule: dict, days: int, now: float) -> dict | None:
    try:
        found = stretches(_tested(rule["symbol"], rule["strategy"], rule["fall"]), days)
    except Exception:
        log.warning("No past to compare rule %s with", rule["id"], exc_info=True)
        return None
    if found is None:
        return None
    place = "worse" if now < found["low"] else "better" if now > found["high"] else "alike"
    return found | {"place": place}


def _own() -> pd.Series | None:
    """The user's own trades. An account that has traded nothing has nothing to compare."""
    account = practice.account()
    if account is None:
        return None
    seen = practice.view()
    return growth(seen["curve"], "value", account["paid"]) if seen["trades"] and seen["curve"] else None


def _one(rule: dict, own: pd.Series | None) -> dict:
    began = pd.Timestamp(rule["started"]).tz_convert(market.NY)
    until = began + SOON
    out = {"id": rule["id"], "early": practice._now() < until, "judge_from": until.date().isoformat()}
    out |= {"days": 0, "since": None, "now": None, "past": None, "own": own is not None, "curve": []}
    try:
        seen, account = practice.view(rule["id"]), practice.account(rule["id"])
    except Exception:
        log.warning("Could not follow rule %s", rule["id"], exc_info=True)
        return out
    if not seen.get("curve"):
        return out
    mine = growth(seen["curve"], "value", account["paid"])
    out |= {"days": len(mine), "now": round(float(mine.iloc[-1] - 1) * 100, 1)}
    if not out["early"]:
        out["past"] = _past(rule, len(mine), out["now"])
    lines = {"rule": mine, "fund": growth(seen["curve"], "market", account["paid"])}
    if own is not None:
        lines["own"] = own
    # From the first day that all of them have, so that none is ahead only because it began earlier.
    together = pd.concat(lines, axis=1).dropna()
    if len(together):
        together = 100 * together / together.iloc[0]
        out["since"] = together.index[0].date().isoformat()
        out["curve"] = [
            {"date": d.date().isoformat()} | {k: round(float(v), 2) for k, v in row.items()}
            for d, row in together.iterrows()
        ]
    return out


def view() -> list[dict]:
    mine = rules.saved()
    if not mine:
        return []
    try:
        own = _own()
    except Exception:
        log.warning("The user's own practice account could not be compared", exc_info=True)
        own = None
    with ThreadPoolExecutor(rules.MOST) as pool:
        return list(pool.map(lambda r: _one(r, own), mine))
