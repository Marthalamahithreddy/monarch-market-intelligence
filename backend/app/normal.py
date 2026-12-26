"""Puts a company's headline numbers in proportion: next to its own past, and to similar companies.

It says "high for Apple", never "too high". Nothing here is advice.
"""

import logging
from statistics import median, quantiles

import pandas as pd

from . import market, screener
from .cache import ttl_cache
from .financials import financials, last_years

log = logging.getLogger(__name__)
WEEKS = 150  # about three years. With less, there is no telling what is usual
PEERS = 8
OFF = 0.1  # how far our own P/E may be from the one shown before its history cannot be trusted
BIG = 0.95  # a move larger than on 95% of days
YEAR = 252
YEARS = 5
SHALLOW = 0.05  # a smaller drop from the high is an ordinary day or two


def against_past(pe: float, history: list[float | None], weeks: int) -> dict | None:
    """The middle half of a company's past values, and which side of it the latest one is on."""
    known = [v for v in history if v is not None]
    if len(known) < WEEKS or abs(known[-1] / pe - 1) > OFF:
        return None
    low, _, high = quantiles(known, n=4)
    return {
        "low": low,
        "high": high,
        "place": "low" if pe < low else "high" if pe > high else "usual",
        "above": 100 * sum(v < pe for v in known) / len(known),
        "years": round(weeks / 52),
        "gaps": len(known) < 0.95 * weeks,  # it made losses for part of the time
    }


def similar(symbol: str, rows: list[dict], sector: str | None) -> dict | None:
    """The typical P/E of the S&P 500 companies in the same business, or failing that in the same sector."""
    me = next((r for r in rows if r["symbol"] == symbol), None)
    others = [r for r in rows if r["symbol"] != symbol and r["pe"] and r["on_map"]]
    groups = [("industry", me["industry"]), ("sector", me["sector"])] if me else [("sector", SECTORS.get(sector))]
    for level, name in groups:
        values = [r["pe"] for r in others if r[level] == name]
        if len(values) >= PEERS:
            return {"name": name, "typical": median(values), "count": len(values)}
    return None


# Yahoo's names for the sectors that the S&P 500 list names differently.
SECTORS = {
    "Technology": "Information Technology",
    "Financial Services": "Financials",
    "Healthcare": "Health Care",
    "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples",
    "Basic Materials": "Materials",
} | {s: s for s in ("Communication Services", "Industrials", "Energy", "Utilities", "Real Estate")}


def daily_move(close: pd.Series, change: float | None) -> dict | None:
    """How far the price usually moves in a day, and whether today's move stands out."""
    moves = (close.pct_change().abs() * 100).dropna().iloc[-YEAR:]
    if len(moves) < YEAR / 2:
        return None
    return {"typical": float(moves.median()), "big": change is not None and abs(change) > float(moves.quantile(BIG))}


def dip(close: pd.Series) -> dict | None:
    """How far below its highest close the price is, and how earlier falls this deep went. None near the high.

    A fall runs from one high to the next. The time counts from the first day it was this deep to a new high.
    """
    below = close / close.cummax() - 1
    now = float(below.iloc[-1])
    if now > -SHALLOW:
        return None
    high = (below == 0).cumsum()  # the same number for every day of one fall
    earlier = below[high < high.iloc[-1]]
    waits = []
    for number, days in earlier.groupby(high):
        deep = days[days <= now]
        if len(deep):
            back = high.index[high == number + 1][0]
            waits.append((back - deep.index[0]).days)
    return {"below": 100 * now, "times": len(waits), "days": median(waits) if waits else None}


def rank(symbol: str, rows: list[dict]) -> int | None:
    """Place by company value within the S&P 500."""
    sized = sorted((r for r in rows if r["market_cap"] and r["on_map"]), key=lambda r: -r["market_cap"])
    return next((i for i, r in enumerate(sized, 1) if r["symbol"] == symbol), None)


@ttl_cache(5 * 60)
def normal(symbol: str) -> dict:
    """Each part is None when it cannot be worked out, so a failed source only hides its own part."""
    profile = market.profile(symbol)
    pe = profile["pe"]
    out = {"past": None, "similar": None, "day": None, "dip": None, "rank": None, "loss": False}
    try:
        rows = screener.snapshot()["rows"]
        out["rank"] = rank(symbol, rows)
        if pe:
            out["similar"] = similar(symbol, rows, profile["sector"])
    except Exception:
        log.warning("No companies to compare %s with", symbol, exc_info=True)
    try:
        # Today's own move must not count towards what is usual.
        close = market.daily(symbol, YEARS, False)["Close"]
        day = pd.Timestamp(market.price_day(profile["price_time"]).date())
        out["day"] = daily_move(close[close.index < day], profile["change_pct"])
        out["dip"] = dip(market.closes_to_now(close, profile["price"], profile["price_time"]))
    except Exception:
        log.warning("No usual move for %s", symbol, exc_info=True)
    if not profile.get("fund"):
        try:
            history = [v["pe"] for v in last_years(financials(symbol)["valuation"], YEARS)]
            if pe:
                out["past"] = against_past(pe, history, len(history))
            else:
                out["loss"] = bool(history) and history[-1] is None
        except Exception:
            log.warning("No P/E history for %s", symbol, exc_info=True)
    return out
