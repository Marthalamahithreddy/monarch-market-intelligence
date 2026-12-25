"""One message after each month: what the user's investments gained, next to the S&P 500, and how the goals stand.

It is made once, on this computer, and then stays as it was. It is only sent anywhere if the user asks for that.
"""

import logging
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta

from . import accounts, goals, market, notices, portfolio, watchlist, year

log = logging.getLogger(__name__)
FROM = time(8)  # New York time, on the first day of the next month
UNTIL = 10  # the day of the next month after which it is old news
STANDING = {
    "there": "you have enough now",
    "ahead": "ahead",
    "even": "on track",
    "behind": "behind",
    "over": "its month has come",
    None: "could not be checked",
}


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS monthly (id INTEGER PRIMARY KEY CHECK (id = 1), tell INTEGER NOT NULL,
           send INTEGER NOT NULL, since TEXT)"""
    )
    con.execute("INSERT OR IGNORE INTO monthly VALUES (1, 1, 0, NULL)")
    return con


def choices() -> dict:
    with closing(_connect()) as con, con:
        tell, send = con.execute("SELECT tell, send FROM monthly").fetchone()
    return {"month": bool(tell), "month_sent": bool(send)}


def choose(tell: bool | None, send: bool | None) -> None:
    """None leaves a choice as it is."""
    with closing(_connect()) as con, con:
        con.execute("UPDATE monthly SET tell=COALESCE(?, tell), send=COALESCE(?, send)", (tell, send))


def _since(today: date) -> date:
    """The first day MMI looked while there were trades. A month before that would come from half-typed data."""
    with closing(_connect()) as con, con:
        con.execute("UPDATE monthly SET since=? WHERE since IS NULL", (today.isoformat(),))
        return date.fromisoformat(con.execute("SELECT since FROM monthly").fetchone()[0])


def _dollars(value: float) -> str:
    return f"${round(value):,}"


def _moved(value: float, would: bool = False) -> str:
    amount = round(abs(value))
    if not amount:
        return "would have stayed about the same" if would else "stayed about the same"
    verb = ("gained" if value > 0 else "lost") if not would else f"have {'gained' if value > 0 else 'lost'}"
    return f"{'would ' if would else ''}{verb} {_dollars(amount)}"


def _missing(found: dict[str, dict | None], trades: list[dict], start: date) -> list[str]:
    """Stocks without a price, except those that were sold before the month began."""

    def gone(symbol: str) -> bool:
        own = [t for t in trades if t["symbol"] == symbol]
        return own[-1]["day"] <= start.isoformat() and portfolio.running(own)[-1] <= portfolio.dust(symbol)

    return sorted(portfolio.called(s) for s, f in found.items() if f is None and not gone(s))


def _goals() -> str | None:
    try:
        found = goals.check()
    except Exception:
        log.warning("The goals could not be checked for the monthly message", exc_info=True)
        return "Your goals could not be checked."
    if not found:
        return None
    return "Your goals now: " + "; ".join(f"{g['name']}, {STANDING[g['standing']]}" for g in found) + "."


def about(end: date) -> dict:
    """The message for the month that ended on this day. Raises DataUnavailable if it cannot be worked out."""
    start = end.replace(day=1) - timedelta(days=1)
    trades = [t for t in accounts.trades("all") if t["day"] <= end.isoformat()]
    nothing = market.DataUnavailable(f"You owned nothing in {end:%B %Y}, so there is no message about it.")
    if not trades:
        raise nothing
    found = portfolio.work_out(trades)
    if missing := _missing(found, trades, start):
        raise market.DataUnavailable(f"No price is available for {', '.join(missing)}, so {end:%B} cannot be added up.")
    found = {s: f for s, f in found.items() if f}
    rows, flows, _ = year.between(found, start, end, lambda _: 1.0)
    if not rows:
        raise nothing
    close = end
    while not market.is_trading_day(close):
        close -= timedelta(days=1)
    if max(f["daily"].index[-1] for f in found.values()).date() < close:
        raise market.DataUnavailable(f"The last prices of {end:%B} have not arrived yet.")

    begin, now = (sum(r[k] for r in rows) for k in ("start", "end"))
    lines = [f"Your investments {_moved(sum(r['gain'] for r in rows))} in {end:%B}. "]
    lines[0] += f"They were worth {_dollars(now)} at its end." if round(now) else "You owned none at its end."
    try:
        same = year.fund(start, end, begin, flows, "sp500", lambda _: 1.0)
    except Exception:
        log.warning("No index to compare the month with", exc_info=True)
        same = None
    if same and same["gain"] is not None:
        lines.append(f"The same money in {same['name']} {_moved(same['gain'], True)}.")
    else:
        lines.append("The S&P 500 could not be compared.")
    if round(paid := sum(r["dividends"] for r in rows)):
        lines.insert(1, f"That counts {_dollars(paid)} of dividends.")
    if standing := _goals():
        lines.append(standing)
    return {"title": f"Your {end:%B %Y}", "text": "\n".join(lines)}


def _last(now: datetime) -> date:
    return now.date().replace(day=1) - timedelta(days=1)


def last() -> dict:
    return about(_last(datetime.now(market.NY)))


def messages(now: datetime | None = None) -> list[dict]:
    """The message about last month, in the first days of this one. `stays` keeps it on this computer."""
    now = (now or datetime.now(market.NY)).astimezone(market.NY)
    chosen = choices()
    if not chosen["month"] or not portfolio.saved():
        return []
    end, since = _last(now), _since(now.date())
    if since > end or now.day > UNTIL or (now.day == 1 and now.time() < FROM):
        return []
    key = f"month {end:%Y-%m}"
    known = notices.get(key)  # made before, so nothing is looked up again
    if not known:
        try:
            known = about(end)
        except market.DataUnavailable as exc:
            log.info("No monthly message yet: %s", exc)
            return []
    return [
        {"id": key, "kind": "month", "title": known["title"], "text": known["text"], "stays": not chosen["month_sent"]}
    ]
