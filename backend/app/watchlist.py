"""The watchlist: stocks the user follows, and the days they made a big move."""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime

import pandas as pd

from . import departed, market
from .cache import ttl_cache
from .config import DATA
from .screener import clean

log = logging.getLogger(__name__)
DB = DATA / "watchlist.db"
LIMIT = 50
DAYS = 30
MONTH = 21


GROUPS = 20


class WatchlistFull(Exception):
    pass


class BadGroup(Exception):
    """A group that cannot be made. The message says why."""


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS stocks (symbol TEXT PRIMARY KEY)")
    con.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), threshold REAL NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS members (list INTEGER, symbol TEXT, PRIMARY KEY (list, symbol))")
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
        con.execute("DELETE FROM members WHERE symbol=?", (symbol,))


# --- Groups ---------------------------------------------------------------------------------------


def groups() -> list[dict]:
    """The user's own groups of watched stocks, by name. A stock can be in several, or in none."""
    with closing(_connect()) as con:
        members = con.execute("SELECT list, symbol FROM members ORDER BY symbol").fetchall()
        found = con.execute("SELECT id, name FROM groups ORDER BY name COLLATE NOCASE, id").fetchall()
    return [{"id": i, "name": name, "symbols": [s for of, s in members if of == i]} for i, name in found]


def _name(name: str, but: int | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise BadGroup("Give the group a name.")
    if any(g["name"].casefold() == name.casefold() and g["id"] != but for g in groups()):
        raise BadGroup(f"You already have a group called {name}.")
    return name


def add_group(name: str) -> int:
    name = _name(name)
    if len(groups()) >= GROUPS:
        raise BadGroup(f"You can have up to {GROUPS} groups. Delete one first.")
    with closing(_connect()) as con, con:
        return con.execute("INSERT INTO groups (name) VALUES (?)", (name,)).lastrowid


def add_groups(new: list[dict]) -> None:
    """Several at once, with stocks that are known to exist. All of them, or none if something goes wrong."""
    with closing(_connect()) as con, con:
        for group in new:
            made = con.execute("INSERT INTO groups (name) VALUES (?)", (group["name"],)).lastrowid
            con.executemany("INSERT OR IGNORE INTO stocks VALUES (?)", [(s,) for s in group["symbols"]])
            con.executemany("INSERT INTO members VALUES (?, ?)", [(made, s) for s in group["symbols"]])


def rename_group(group: int, name: str) -> bool:
    name = _name(name, group)
    with closing(_connect()) as con, con:
        return con.execute("UPDATE groups SET name=? WHERE id=?", (name, group)).rowcount > 0


def delete_group(group: int) -> bool:
    """Its stocks stay on the watchlist."""
    with closing(_connect()) as con, con:
        con.execute("DELETE FROM members WHERE list=?", (group,))
        return con.execute("DELETE FROM groups WHERE id=?", (group,)).rowcount > 0


def join(group: int, symbol: str) -> bool:
    """Puts a stock in a group, and on the watchlist if it was not there yet."""
    if all(g["id"] != group for g in groups()):
        return False
    if symbol not in saved()[0]:
        add(symbol)
    with closing(_connect()) as con, con:
        con.execute("INSERT OR IGNORE INTO members VALUES (?, ?)", (group, symbol))
    return True


def leave(group: int, symbol: str) -> None:
    with closing(_connect()) as con, con:
        con.execute("DELETE FROM members WHERE list=? AND symbol=?", (group, symbol))


def set_threshold(value: float) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE settings SET threshold=?", (value,))


def latest_quote(symbol: str) -> dict:
    """The newest price of a stock or fund. Coins, gold and what Yahoo keeps elsewhere are looked up another way."""
    q = market.quote_now(symbol)
    if q and q.get("regularMarketPrice") and q.get("regularMarketTime"):
        quote = {
            "name": q.get("longName") or q.get("shortName") or symbol,
            "price": q["regularMarketPrice"],
            "price_time": q["regularMarketTime"],
            "change_pct": q.get("regularMarketChangePercent"),
            "market_cap": q.get("marketCap"),
            "price_source": market.YAHOO,
            "fund": q.get("quoteType", "EQUITY") != "EQUITY",
        }
        return market.freshest(quote, symbol)
    return market.priced(symbol)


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


@ttl_cache(3600, maxsize=512)
def _left(symbol: str) -> bool:
    """Asked after nobody had a price. Kept, because it takes seconds to find out."""
    return departed.gone(symbol)


def _stock(symbol: str, threshold: float) -> tuple[dict, list[dict]]:
    empty = {"symbol": symbol, "name": symbol, "price": None, "change_pct": None, "month_pct": None, "month": []}
    empty |= {"market_cap": None, "day": None, "big": False, "price_time": None, "price_source": None, "old": False}
    empty |= {"fund": False, "gone": False}
    if _left.known(symbol):
        return empty | {"gone": True}, []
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
        return empty | {"gone": _left(symbol)}, []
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
    market.ask_ahead(symbols)
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(lambda s: _stock(s, threshold), symbols))
    moves = [m for _, stock_moves in found for m in stock_moves]
    return {
        "threshold": threshold,
        "stocks": [row for row, _ in found],
        "moves": sorted(moves, key=lambda m: (m["date"], abs(m["change_pct"])), reverse=True),
    }
