"""Whether a stock has moved with oil, interest rates or the dollar, beyond what the whole market did.

Weekly moves over all the years there are: since 2007, when the oil price starts. With hundreds of stocks, some links
appear by chance, so one counts as clear only if it is strong over the whole time, points the same way in both halves
of it, and shows in most of the big weeks.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np
import pandas as pd

from . import market, portfolio
from .cache import ttl_cache

log = logging.getLogger(__name__)
LEAST = 156  # weeks
STRONG, HALF = 3.0, 1.5  # how many standard errors from zero, overall and in each half
MOST_WEEKS = 0.58  # of the big weeks, those that went the usual way
FEW = 10  # big weeks each way
MONTH = 21  # trading days
# Yahoo's symbol, whether it is a rate (so its moves are in points, not percent), and a big week.
# Brent, because the price of US oil went below zero for a day in 2020.
DRIVERS = {"oil": ("BZ=F", False, 5.0), "rates": ("^TNX", True, 0.15), "dollar": ("DX-Y.NYB", False, 1.0)}
FALL = -3.0  # a bad week for the market


def weekly(close: pd.Series, fridays: pd.DatetimeIndex, points: bool = False) -> pd.Series:
    """The change over each week. A holiday on the Friday uses the day before it."""
    days = close.index.union(fridays)
    at = close.reindex(days).ffill(limit=4).reindex(fridays)
    return at.diff() if points else 100 * at.pct_change(fill_method=None)


def fit(table: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """How much the first column moves with each of the others, all at once, and how sure that is.

    The wildest 1% of weeks each way are pulled in, so that one crash cannot make a link on its own.
    The errors allow for calm and stormy years.
    """
    tame = table.clip(table.quantile(0.01), table.quantile(0.99), axis=1).to_numpy()
    x, y = np.column_stack([np.ones(len(tame)), tame[:, 1:]]), tame[:, 0]
    inverse = np.linalg.pinv(x.T @ x)
    slopes = inverse @ x.T @ y
    left = y - x @ slopes
    errors = np.sqrt(np.diag(inverse @ (x.T * left**2) @ x @ inverse))
    sure = np.divide(slopes, errors, out=np.zeros_like(slopes), where=errors > 1e-12)
    return slopes[1:], sure[1:]


def _side(moves: pd.Series, up: bool) -> dict:
    """What the stock did in the big weeks of one kind, and in how many of them it went the usual way."""
    return {
        "weeks": len(moves),
        "usual": int((moves > 0).sum() if up else (moves < 0).sum()),
        "typical": float(moves.median()),
    }


def link(own: pd.Series, driver: pd.Series, big: float, sure: tuple[float, float, float]) -> dict | None:
    """How a stock's own moves went with a driver's big weeks, or None without a clear link."""
    whole, first, second = sure
    up = bool(whole > 0)
    if abs(whole) < STRONG or any((h > 0) != up or abs(h) < HALF for h in (first, second)):
        return None
    rose, fell = own[driver >= big], own[driver <= -big]
    if min(len(rose), len(fell)) < FEW:
        return None
    out = {"with": up, "rose": _side(rose, up), "fell": _side(fell, not up)}
    usual = out["rose"]["usual"] + out["fell"]["usual"]
    # Both kinds of week must agree, or "moves with oil" would be only half true.
    if usual < MOST_WEEKS * (len(rose) + len(fell)):
        return None
    return out if all(2 * s["usual"] > s["weeks"] for s in (out["rose"], out["fell"])) else None


def links(stock: pd.Series, index: pd.Series, drivers: dict[str, pd.Series]) -> dict:
    """The market's part of a stock's weekly moves, and its link with each driver."""
    table = pd.DataFrame({"stock": stock, "market": index, **drivers}).dropna()
    if len(table) < LEAST:
        return {"years": None, "market": None, "links": {}}
    slopes, sure = fit(table)
    middle = len(table) // 2
    halves = [fit(part)[1] for part in (table.iloc[:middle], table.iloc[middle:])]
    own = table["stock"] - slopes[0] * table["market"]
    bad = table["stock"][table["market"] <= FALL]
    out = {}
    for i, name in enumerate(drivers, 1):
        found = link(own, table[name], DRIVERS[name][2], (sure[i], halves[0][i], halves[1][i]))
        out[name] = found and {**found, "big": DRIVERS[name][2]}
    return {
        "years": round(len(table) / 52),
        "market": {"times": float(slopes[0]), "sure": bool(sure[0] >= STRONG), "fall": -FALL, "bad": _side(bad, False)}
        if len(bad) >= FEW
        else None,
        "links": out,
    }


def reason(driver: str, moves_with: bool, sector: str | None, industry: str | None) -> str | None:
    """A well-known reason for a link, only for businesses where it plainly applies."""
    industry = industry or ""
    if driver == "oil" and moves_with and sector == "Energy":
        return "It earns more when oil costs more."
    if driver == "oil" and not moves_with and industry in ("Airlines", "Travel Services", "Trucking"):
        return "Fuel is one of its largest costs."
    if driver == "rates" and moves_with and ("Bank" in industry or industry in ("Capital Markets", "Credit Services")):
        return "It can earn more on loans and cash when rates are higher."
    if driver == "rates" and not moves_with:
        if sector in ("Utilities", "Real Estate"):
            return "It borrows a lot, and its dividend looks less attractive when savings pay more."
        if industry in ("Residential Construction", "Home Improvement Retail"):
            return "Higher rates make buying a home dearer."
    if driver == "dollar" and not moves_with and industry in ("Gold", "Silver"):
        return "Gold and silver are priced in dollars, and tend to fall when the dollar rises."
    return None


@ttl_cache(3600)
def _factors() -> tuple[pd.DatetimeIndex, pd.Series, dict[str, pd.Series], dict[str, float]]:
    """The market's and each driver's weekly moves, up to the last finished week, and each driver's past month."""
    wanted = [portfolio.MARKET[0], *(symbol for symbol, _, _ in DRIVERS.values())]
    with ThreadPoolExecutor(4) as pool:
        index, *others = pool.map(lambda s: market.daily(s, market.ALL_YEARS, True)["Close"], wanted)
    last = market.last_close_time(datetime.now(market.NY)).date()
    fridays = pd.date_range(index.index[0], last, freq="W-FRI")
    moves, month = {}, {}
    for (name, (_, points, _)), close in zip(DRIVERS.items(), others, strict=True):
        moves[name] = weekly(close, fridays, points)
        now, before = float(close.iloc[-1]), float(close.iloc[-1 - MONTH])
        month[name] = now - before if points else 100 * (now / before - 1)
    return fridays, weekly(index, fridays), moves, month


@ttl_cache(3600)
def drivers(symbol: str) -> dict:
    profile = market.profile(symbol)
    if symbol == portfolio.MARKET[0]:
        return {"years": None, "market": None, "links": {}}  # it is the market
    try:
        fridays, index, moves, month = _factors()
    except Exception as exc:
        log.warning("No oil, rates or dollar history", exc_info=True)
        message = "Prices for oil, interest rates and the dollar did not load. Try again in a minute."
        raise market.DataUnavailable(message) from exc
    found = links(weekly(market.daily(symbol, market.ALL_YEARS, True)["Close"], fridays), index, moves)
    for name, one in found["links"].items():
        if one:
            one["reason"] = reason(name, one["with"], profile["sector"], profile["industry"])
            one["month"] = month[name]
    return found
