"""The watchlist: stocks the user follows, and the days they made a big move."""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime

import pandas as pd

from . import market
from .config import DATA
from .screener import clean

log = logging.getLogger(__name__)
DB = DATA / "watchlist.db"
LIMIT = 50
DAYS = 30
MONTH = 21


class WatchlistFull(Exception):
    pass


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS stocks (symbol TEXT PRIMARY KEY)")
    con.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), threshold REAL NOT NULL)")
    con.execute("INSERT OR IGNORE INTO settings VALUES (1, 5)")
    return con


def saved() -> tuple[list[str], float]:
    with closing(_connect()) as con, con:
        symbols = [s for (s,) in con.execute("SELECT symbol FROM stocks ORDER BY symbol")]
        return symbols, con.execute("SELECT threshold FROM settings").fetchone()[0]


def add(symbol: str) -> None:
    latest_quote(symbol)  # raises if there is no such stock
    symbols, _ = saved()
    if symbol not in symbols and len(symbols) >= LIMIT:
        raise WatchlistFull(f"The watchlist holds up to {LIMIT} stocks. Remove one first.")
    with closing(_connect()) as con, con:
        con.execute("INSERT OR IGNORE INTO stocks VALUES (?)", (symbol,))


def remove(symbol: str) -> None:
    with closing(_connect()) as con, con:
        con.execute("DELETE FROM stocks WHERE symbol=?", (symbol,))


def set_threshold(value: float) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE settings SET threshold=?", (value,))


def latest_quote(symbol: str) -> dict:
    """The quote list covers companies over $1bn. Anything else is looked up on its own."""
    q = market.quotes().get(symbol)
    if q and q.get("regularMarketPrice") and q.get("regularMarketTime"):
        quote = {
            "name": q.get("longName") or q.get("shortName") or symbol,
            "price": q["regularMarketPrice"],
            "price_time": q["regularMarketTime"],
            "change_pct": q.get("regularMarketChangePercent"),
            "market_cap": q.get("marketCap"),
            "price_source": market.YAHOO,
        }
        return market.freshest(quote, symbol)
    return market.profile(symbol)


def big_moves(close: pd.Series, day: pd.Timestamp, price: float, change: float | None, threshold: float) -> list[dict]:
    """Days in the last 30 when the close moved by `threshold` percent or more, newest first.

    The quote's own day uses the quote's change. The daily feed can lack the day before, and
    working it out from the closes would then report two days of movement as one.
    """
    past = close[close.index < day]
    moves = [
        {"date": d.date().isoformat(), "change_pct": float(c), "close": float(past[d])}
        for d, c in (past.pct_change() * 100).iloc[-(DAYS - 1) :].items()
        if abs(c) >= threshold
    ]
    if change is not None and abs(change) >= threshold:
        moves.append({"date": day.date().isoformat(), "change_pct": float(change), "close": float(price)})
    return moves[::-1]


def _stock(symbol: str, threshold: float) -> tuple[dict, list[dict]]:
    empty = {"symbol": symbol, "name": symbol, "price": None, "change_pct": None, "month_pct": None, "month": []}
    empty |= {"market_cap": None, "day": None, "big": False, "price_time": None, "price_source": None, "old": False}
    empty["fund"] = False
    try:
        q = latest_quote(symbol)
        day = pd.Timestamp(datetime.fromtimestamp(q["price_time"], market.NY).date())
        change = clean(q["change_pct"])
        row = empty | {
            "name": q["name"],
            "price": clean(q["price"]),
            "change_pct": change,
            "market_cap": clean(q["market_cap"]),
            "day": day.date().isoformat(),
            "price_time": q["price_time"],
            "price_source": q["price_source"],
            "old": q["old"],
            "fund": bool(q.get("fund")),
            "big": change is not None and abs(change) >= threshold,
        }
    except Exception:
        log.warning("No quote for %s", symbol, exc_info=True)
        return empty, []
    try:
        close = market.daily(symbol, 5, False)["Close"]
    except Exception:
        log.warning("No history for %s", symbol, exc_info=True)
        close = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    past = close[close.index < day]
    if len(past) >= MONTH:
        row["month_pct"] = clean(float((q["price"] / past.iloc[-MONTH] - 1) * 100))
        row["month"] = [round(float(c), 4) for c in past.iloc[-MONTH:]] + [q["price"]]
    moves = big_moves(close, day, q["price"], change, threshold)
    return row, [{"symbol": symbol, "name": row["name"], **m} for m in moves]


def view() -> dict:
    symbols, threshold = saved()
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda s: _stock(s, threshold), symbols))
    moves = [m for _, stock_moves in found for m in stock_moves]
    return {
        "threshold": threshold,
        "stocks": [row for row, _ in found],
        "moves": sorted(moves, key=lambda m: (m["date"], abs(m["change_pct"])), reverse=True),
    }
