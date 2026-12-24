"""Price alerts: the user picks a stock and a price, and MMI says once when the price gets there.

Every minute of trading since the last look is checked, not only the price at that moment. So a price that was touched
briefly, or while the computer was off, is still noticed.
"""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta

from . import market, portfolio, practice, watchlist
from .financials import split_factor
from .portfolio import BadTrade

log = logging.getLogger(__name__)
MOST = 50  # waiting at once
LATE = timedelta(minutes=20)  # the newest minutes can arrive late, so they are looked at again
FIELDS = ("id", "symbol", "price", "rises", "made", "checked", "hit_at", "hit_price")


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS price_alerts (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, price REAL NOT NULL,
           rises INTEGER NOT NULL, made TEXT NOT NULL, checked TEXT NOT NULL, hit_at TEXT, hit_price REAL)"""
    )
    return con


def _saved(where: str) -> list[dict]:
    with closing(_connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM price_alerts WHERE {where} ORDER BY symbol, price")
        return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def waiting() -> list[dict]:
    return _saved("hit_at IS NULL")


def in_words(price: float) -> str:
    return f"${price:,.2f}" if price >= 1 else f"${price:.4g}"


def add(symbol: str, price: float) -> None:
    """Whether it waits for a rise or a fall follows from the price now."""
    quote = market.live(symbol)
    if quote["currency"] != "USD" or quote["place"] != str(market.NY):
        raise BadTrade(f"{symbol} is not listed in the US, so its price cannot be watched here.")
    if price == round(quote["price"], 4):
        raise BadTrade(f"{symbol} is at {in_words(price)} now. Choose a price above or below that.")
    now = practice._now().isoformat(timespec="seconds")
    with closing(_connect()) as con, con:
        there = con.execute("SELECT symbol, price FROM price_alerts WHERE hit_at IS NULL").fetchall()
        if (symbol, price) in there:
            raise BadTrade("You already have that alert.")
        if len(there) >= MOST:
            raise BadTrade(f"You can have up to {MOST} price alerts. Remove one first.")
        con.execute(
            "INSERT INTO price_alerts (symbol, price, rises, made, checked) VALUES (?, ?, ?, ?, ?)",
            (symbol, price, price > quote["price"], now, now),
        )


def remove(alert_id: int) -> bool:
    with closing(_connect()) as con, con:
        return con.execute("DELETE FROM price_alerts WHERE id=? AND hit_at IS NULL", (alert_id,)).rowcount > 0


# --- Looking --------------------------------------------------------------------------------------


def _reached(alert: dict, now: datetime) -> tuple[datetime, float] | None:
    """When the price got there since the last look, and the price at that moment."""
    symbol, target, made = alert["symbol"], alert["price"], datetime.fromisoformat(alert["made"])
    # Yahoo shows past prices in today's shares. The alert is in the shares of the day it was made.
    since = split_factor(portfolio._history(symbol, made.date())["splits"], made.date())
    steps = practice.prices_after(symbol, datetime.fromisoformat(alert["checked"]), now, now) * since
    for at, step in steps.iterrows():
        if step["High"] >= target if alert["rises"] else step["Low"] <= target:
            first = float(step["Open"])
            past = first >= target if alert["rises"] else first <= target
            return at.to_pydatetime(), first if past else target
    if market.is_open(now):  # the minute that is still running
        price = market.live(symbol)["price"] * since
        if price >= target if alert["rises"] else price <= target:
            return now, price
    return None


def _last_close(now: datetime) -> datetime:
    """When trading last ended. Some days it ends at 1 pm."""
    day = now.astimezone(market.NY).date()
    while not (hours := market.session(day)) or hours[1] > now:
        day -= timedelta(days=1)
    return hours[1]


def check(now: datetime | None = None) -> None:
    """Look at every waiting alert. One that cannot be checked is looked at again next time, from the same moment."""
    now = now or practice._now()
    # After the closing price has been seen, there is nothing new until the next opening.
    closed = None if market.is_open(now) else _last_close(now)
    due = [a for a in waiting() if not closed or datetime.fromisoformat(a["checked"]) < closed]

    def one(alert: dict) -> None:
        try:
            hit = _reached(alert, now)
        except Exception:
            log.warning("Could not check the price alert for %s", alert["symbol"], exc_info=True)
            return
        seen = max(datetime.fromisoformat(alert["checked"]), now - LATE)
        values = (seen.isoformat(timespec="seconds"), None, None, alert["id"])
        if hit:
            values = (values[0], hit[0].astimezone(market.NY).isoformat(timespec="seconds"), hit[1], alert["id"])
        with closing(_connect()) as con, con:
            con.execute(
                "UPDATE price_alerts SET checked=?, hit_at=?, hit_price=? WHERE id=? AND hit_at IS NULL", values
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, due))


def reached(since: str) -> list[dict]:
    """The alerts that came true, as messages."""
    out = []
    for a in _saved("hit_at IS NOT NULL"):
        if a["hit_at"][:10] < since:
            continue
        at, way = datetime.fromisoformat(a["hit_at"]), "rose" if a["rises"] else "fell"
        when = f"{at:%b} {at.day} at {at:%I:%M %p} New York time".replace(" 0", " ")
        out.append(
            {
                "id": f"price {a['symbol']} {a['price']:g} {a['made']}",
                "symbol": a["symbol"],
                "kind": "price",
                "at": a["hit_at"],
                "title": f"{a['symbol']} {way} to {in_words(a['price'])}",
                "text": f"{a['symbol']} {way} to {in_words(a['hit_price'])} on {when}. "
                f"You asked to be told at {in_words(a['price'])}.",
            }
        )
    return out


def view() -> list[dict]:
    """The waiting alerts with the latest price."""
    found = waiting()

    def latest(symbol: str) -> float | None:
        try:
            return watchlist.latest_quote(symbol)["price"]
        except Exception:
            log.warning("No price for %s", symbol, exc_info=True)
            return None

    symbols = sorted({a["symbol"] for a in found})
    with ThreadPoolExecutor(4) as pool:
        now = dict(zip(symbols, pool.map(latest, symbols), strict=True))
    keep = ("id", "symbol", "price", "made")
    return [{k: a[k] for k in keep} | {"rises": bool(a["rises"]), "now": now[a["symbol"]]} for a in found]
