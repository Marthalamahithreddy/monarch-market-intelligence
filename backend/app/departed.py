"""Companies that left the market, and tickers that belong to another company now.

A company that is bought out disappears from Yahoo together with its whole history, and its ticker is soon used again:
ANSS was Ansys until 2025, and is a small fund today. Without care, somebody's old shares would get the price of the
new owner of the ticker. Nothing here is a list made by hand. What tells is Nasdaq's daily list of everything on a US
exchange, whether Yahoo has a recent price, and whether the prices begin before the user's own trades do.
"""

import logging
from datetime import date, datetime, timedelta

import pandas as pd

from . import feeds, market
from .cache import ttl_cache
from .config import DATA

log = logging.getLogger(__name__)
STALE = timedelta(days=7)  # without a newer price for this long, something no longer trades
LATE = timedelta(days=30)  # prices that begin this much after a trade are not of what was traded
LIST_AGE = 48  # hours. An older list says nothing about today
CONTROL = "SPY"  # if Yahoo has no price of this one either, the source is at fault


def is_stale(price_time: float | None) -> bool:
    return not price_time or market.price_day(price_time).date() < datetime.now(market.NY).date() - STALE


def _priced(symbol: str) -> bool:
    try:
        return not is_stale(market.live(symbol)["price_time"])
    except market.DataUnavailable:
        return False


@ttl_cache(3600, maxsize=512)
def gone(symbol: str) -> bool:
    """Whether nothing with this ticker trades any more. False if that cannot be told for sure right now."""
    path = DATA / "listed.parquet"
    try:
        market.tickers()  # brings the list up to date
        if not market.is_recent(path, LIST_AGE) or symbol in set(feeds.table(path)["symbol"]):
            return False
    except Exception:
        log.warning("The list of what is traded could not be read", exc_info=True)
        return False
    # The list lacks mutual funds and what trades outside the exchanges, so a price counts for more.
    return not _priced(symbol) and _priced(CONTROL)


def begins_late(close: pd.Series, traded: date) -> bool:
    return close.empty or close.index[0].date() - traded > LATE


def nothing() -> dict:
    """A price history without prices."""
    none = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    return dict.fromkeys(("close", "low", "high", "dividends", "splits", "spun"), none)


def from_trades(trades: list[dict]) -> pd.Series:
    """The only prices left: those of the user's own trades, each until the next one."""
    prices = pd.Series({pd.Timestamp(t["day"]): t["price"] for t in trades})
    days = pd.bdate_range(prices.index[0], datetime.now(market.NY).date())
    return prices.reindex(prices.index.union(days)).ffill()
