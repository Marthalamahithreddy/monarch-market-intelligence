"""Price alerts: the user picks a stock and a price, and MMI says once when the price gets there.

Every minute of trading since the last look is checked, not only the price at that moment. So a price that was touched
briefly, or while the computer was off, is still noticed.

A price can also be given as a percentage: from the price when the alert was made, or from what the user paid. The
second kind follows the user's average cost when they buy more.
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
# `start` is what `percent` counts from: "now" for the price at the time, "cost" for what the user paid. `base` is that.
NEWER = {"percent": "REAL", "start": "TEXT", "base": "REAL"}
FIELDS = ("id", "symbol", "price", "rises", "made", "checked", "hit_at", "hit_price", *NEWER)


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS price_alerts (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, price REAL NOT NULL,
           rises INTEGER NOT NULL, made TEXT NOT NULL, checked TEXT NOT NULL, hit_at TEXT, hit_price REAL)"""
    )
    there = {c[1] for c in con.execute("PRAGMA table_info(price_alerts)")}
    for name, kind in NEWER.items():
        if name not in there:
            try:
                con.execute(f"ALTER TABLE price_alerts ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc):  # the background alert check did it at the same moment
                    raise
    return con


def _saved(where: str, order: str = "symbol, price") -> list[dict]:
    with closing(_connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM price_alerts WHERE {where} ORDER BY {order}")
        return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def waiting() -> list[dict]:
    return _saved("hit_at IS NULL")


def in_words(price: float) -> str:
    return f"${price:,.2f}" if price >= 1 else f"${price:.4g}"


def share_of(alert: dict) -> str | None:
    """ "20% below what you paid", for an alert given as a percentage."""
    if alert["percent"] is None:
        return None
    of = "what you paid" if alert["start"] == "cost" else in_words(alert["base"])
    if not alert["percent"]:
        return f"at {of}"
    return f"{abs(alert['percent']):g}% {'above' if alert['percent'] > 0 else 'below'} {of}"


def add(
    symbol: str,
    price: float | None = None,
    percent: float | None = None,
    start: str | None = None,
    instead_of: int | None = None,
) -> bool:
    """A new alert at a price, or at a percentage from the price now or from the user's cost.

    Whether it waits for a rise or a fall follows from the price now. With `instead_of`, it takes the place of one that
    is still waiting. False if that one no longer is.
    """
    if (price is None) == (percent is None) or (percent is None) != (start is None):
        raise BadTrade("Give a price or a percentage.")
    quote = market.live(symbol)
    if quote["currency"] != "USD" or quote["place"] != str(market.NY):
        raise BadTrade(f"{symbol} is not listed in the US, so its price cannot be watched here.")
    base = None
    if percent is not None:
        if not -100 < percent <= 1000 or (start == "now" and not percent):
            raise BadTrade("Choose a percentage above zero. A price cannot fall by 100% or more.")
        base = quote["price"] if start == "now" else portfolio.average_cost(symbol)
        if base is None:
            raise BadTrade(f"You do not own {symbol}, so there is no cost to count from.")
        price = _at(base, percent)
    if price == round(quote["price"], 4):
        raise BadTrade(f"{symbol} is at {in_words(price)} now. Choose a price above or below that.")
    now = practice._now().isoformat(timespec="seconds")
    with closing(_connect()) as con, con:
        there = con.execute("SELECT id, symbol, price FROM price_alerts WHERE hit_at IS NULL").fetchall()
        if instead_of is not None and all(i != instead_of for i, *_ in there):
            return False
        if any((s, p) == (symbol, price) and i != instead_of for i, s, p in there):
            raise BadTrade("You already have that alert.")
        if instead_of is None and len(there) >= MOST:
            raise BadTrade(f"You can have up to {MOST} price alerts. Remove one first.")
        values = (symbol, price, price > quote["price"], now, now, percent, start, base)
        names = ("symbol", "price", "rises", "made", "checked", *NEWER)
        if instead_of is None:
            con.execute(f"INSERT INTO price_alerts ({', '.join(names)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", values)
        else:
            con.execute(
                f"UPDATE price_alerts SET {', '.join(f'{n}=?' for n in names)} WHERE id=?", (*values, instead_of)
            )
    return True


def _at(base: float, percent: float) -> float:
    return round(base * (1 + percent / 100), 4)


def remove(alert_id: int) -> bool:
    """One that is waiting, or one from the history. What MMI said about it stays in the list of notifications."""
    with closing(_connect()) as con, con:
        return con.execute("DELETE FROM price_alerts WHERE id=?", (alert_id,)).rowcount > 0


def _follow_costs(now: datetime) -> set[int]:
    """Moves the alerts that count from the user's cost after a purchase or a split. Gives those without a cost.

    A price from before the change must not set off the new alert, so it is watched from this moment.
    """
    idle = set()
    for a in [a for a in waiting() if a["start"] == "cost"]:
        try:
            cost = portfolio.average_cost(a["symbol"])
        except Exception:
            log.warning("No cost for the price alert for %s", a["symbol"], exc_info=True)
            continue
        price = a["price"] if cost is None else _at(cost, a["percent"])
        if cost is None:
            idle.add(a["id"])
        elif abs(price - a["price"]) < 0.00015:
            continue
        stamp = now.isoformat(timespec="seconds")
        made = a["made"] if cost is None else stamp
        with closing(_connect()) as con, con:
            con.execute(
                "UPDATE price_alerts SET price=?, base=?, made=?, checked=? WHERE id=? AND hit_at IS NULL AND made=?",
                (price, a["base"] if cost is None else cost, made, stamp, a["id"], a["made"]),
            )
    return idle


# --- Looking --------------------------------------------------------------------------------------


def _reached(alert: dict, now: datetime) -> tuple[datetime, float] | None:
    """When the price got there since the last look, and the price at that moment."""
    symbol, target, made = alert["symbol"], alert["price"], datetime.fromisoformat(alert["made"])
    # Yahoo shows past prices in today's shares. The alert is in the shares of the day it was made.
    history = portfolio._history(symbol, made.date())
    since = split_factor(history["splits"], made.date())
    steps = practice.prices_after(symbol, datetime.fromisoformat(alert["checked"]), now, now)
    steps = practice.as_they_were(steps, history, made.date())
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
    due = [a for a in due if a["start"] != "cost" or _owned(a["symbol"])]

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
                "UPDATE price_alerts SET checked=?, hit_at=?, hit_price=? WHERE id=? AND hit_at IS NULL AND made=?",
                (*values, alert["made"]),  # not if the user changed it in the meantime
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, due))
    _follow_costs(now)


def _owned(symbol: str) -> bool:
    """Whether it has a cost. If that cannot be told now, the last known price of the alert still counts."""
    try:
        return portfolio.average_cost(symbol) is not None
    except Exception:
        log.warning("No cost for %s", symbol, exc_info=True)
        return True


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
                f"You asked to be told {share_of(a) or f'at {in_words(a["price"])}'}.",
            }
        )
    return out


def view() -> list[dict]:
    """The waiting alerts with the latest price."""
    idle = _follow_costs(practice._now())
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
    return [_shown(a) | {"now": now[a["symbol"]], "idle": a["id"] in idle} for a in found]


def _shown(alert: dict) -> dict:
    keep = ("id", "symbol", "price", "percent", "start", "made")
    return {k: alert[k] for k in keep} | {"rises": bool(alert["rises"]), "words": share_of(alert)}


def history() -> list[dict]:
    """The alerts that came true, the newest first."""
    return [_shown(a) | {"hit_at": a["hit_at"]} for a in _saved("hit_at IS NOT NULL", "hit_at DESC, id DESC")]


def marks() -> dict[str, list[str]]:
    """The prices that are waited for, by stock. Shown as a bell beside it."""
    out: dict[str, list[str]] = {}
    for a in waiting():
        out.setdefault(a["symbol"], []).append(in_words(a["price"]))
    return out
