"""When companies the user follows or owns report results next, the next Fed decision, and one reminder before each.

Yahoo marks each date as an estimate or not, and that mark is sometimes wrong. A date is only called
confirmed when it passes every check in read(). Anything less certain is called expected.
"""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, time, timedelta

import yfinance as yf

from . import earnings, fed, feeds, journal, market, portfolio, watchlist

log = logging.getLogger(__name__)
FEED = f"{market.YAHOO}: coming results"
DAYS = 30
RECHECK = timedelta(hours=6)
RETRY = timedelta(minutes=30)  # after a failure
OLD = timedelta(hours=24)
REMIND_FROM = time(8)  # New York time
# A date that changes by more than this is the next quarter's, not the same results moved.
SAME_RESULTS = timedelta(days=45)
STILL_NEWS = timedelta(days=4)
LONGEST = 500  # characters of the user's reason in a message


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS coming (symbol TEXT PRIMARY KEY, name TEXT, fund INTEGER, date TEXT,
           confirmed INTEGER, time TEXT, checked TEXT, tried TEXT)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY CHECK (id = 1),
           remind INTEGER NOT NULL, reason INTEGER NOT NULL)"""
    )
    # On its own, so that data from before v1.8 needs no change.
    con.execute(
        "CREATE TABLE IF NOT EXISTS fed_reminder (id INTEGER PRIMARY KEY CHECK (id = 1), remind INTEGER NOT NULL)"
    )
    con.execute("INSERT OR IGNORE INTO reminders VALUES (1, 0, 0)")
    con.execute("INSERT OR IGNORE INTO fed_reminder VALUES (1, 0)")
    return con


def _time_of_day(at: datetime) -> str | None:
    """Yahoo's hours are rough: it often gives two for the same results. 5:00 seems to stand for "not known"."""
    if time(6) <= at.time() < time(9, 30):
        return "before"
    return "after" if at.time() >= time(16) else None


def read(info: dict, listed: list[datetime], now: datetime) -> dict:
    """The next date from Yahoo's company data, checked against its separate list of results dates."""
    today = now.astimezone(market.NY).date()
    start, end = info.get("earningsTimestampStart"), info.get("earningsTimestampEnd")
    at = datetime.fromtimestamp(start, market.NY) if start else None
    if at and at.date() >= today:
        sure = (
            info.get("isEarningsDateEstimate") is False
            and end is not None
            and datetime.fromtimestamp(end, market.NY).date() == at.date()
            and at.date() in {d.date() for d in listed}
            and market.is_trading_day(at.date())
        )
        return {"date": at.date().isoformat(), "confirmed": sure, "time": _time_of_day(at) if sure else None}
    # The company data still shows the last results. The list may already have the next ones.
    last = max((d.date() for d in listed if d.date() < today), default=date.min)
    # The same results are sometimes listed twice, a few days apart.
    coming = [d.date() for d in listed if d.date() >= today and d.date() - last > timedelta(days=20)]
    return {"date": min(coming).isoformat() if coming else None, "confirmed": False, "time": None}


def _fetch(symbol: str, now: datetime) -> dict:
    info = yf.Ticker(symbol).info or {}
    if not info.get("quoteType"):
        raise market.DataUnavailable(f"No company data for {symbol}.")
    found = {"name": info.get("longName") or info.get("shortName") or symbol, "fund": info["quoteType"] != "EQUITY"}
    if found["fund"]:
        return found | {"date": None, "confirmed": False, "time": None}
    return found | read(info, earnings.listed(symbol), now)


def next_results(symbol: str, now: datetime | None = None) -> dict:
    """The next results date, checked again every few hours. If Yahoo fails, the last one saved."""
    now = now or datetime.now(market.NY)
    columns = ("name", "fund", "date", "confirmed", "time", "checked", "tried")
    with closing(_connect()) as con:
        row = con.execute(f"SELECT {', '.join(columns)} FROM coming WHERE symbol=?", (symbol,)).fetchone()
    saved = dict(zip(columns, row, strict=True)) if row else None
    if saved:
        wait = RECHECK if saved["checked"] == saved["tried"] else RETRY
    if not saved or not timedelta(0) <= now - datetime.fromisoformat(saved["tried"]) < wait:
        stamp = now.isoformat()
        try:
            found = _fetch(symbol, now)
        except Exception as exc:
            feeds.failed(FEED, exc)
            log.warning("No coming results date for %s", symbol, exc_info=True)
            if not saved:
                raise market.DataUnavailable("The next results date did not load. Try again in a minute.") from exc
            with closing(_connect()) as con, con:
                con.execute("UPDATE coming SET tried=? WHERE symbol=?", (stamp, symbol))
        else:
            feeds.worked(FEED)
            saved = {**found, "checked": stamp, "tried": stamp}
            with closing(_connect()) as con, con:
                con.execute(
                    f"INSERT OR REPLACE INTO coming (symbol, {', '.join(columns)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (symbol, *(saved[c] for c in columns)),
                )
    passed = saved["date"] is not None and saved["date"] < now.astimezone(market.NY).date().isoformat()
    return {
        "symbol": symbol,
        "name": saved["name"],
        "fund": bool(saved["fund"]),
        "date": None if passed else saved["date"],
        "confirmed": bool(saved["confirmed"]) and not passed,
        "time": None if passed else saved["time"],
        "checked": saved["checked"],
        "old": now - datetime.fromisoformat(saved["checked"]) > OLD,
    }


def _try(symbol: str) -> dict | None:
    try:
        return next_results(symbol)
    except market.DataUnavailable:
        return None


def view() -> dict:
    symbols = sorted({*watchlist.saved()[0], *portfolio.held()})
    with ThreadPoolExecutor(4) as pool:
        found = dict(zip(symbols, pool.map(_try, symbols), strict=True))
    dated = sorted((r for r in found.values() if r and r["date"]), key=lambda r: (r["date"], r["symbol"]))
    until = (datetime.now(market.NY).date() + timedelta(days=DAYS)).isoformat()
    soon = [r for r in dated if r["date"] <= until]
    return {
        "items": soon,
        "later": dated[0] if dated and not soon else None,
        "unknown": [s for s, r in found.items() if r and not r["date"] and not r["fund"]],
        "failed": [s for s, r in found.items() if r is None],
        "fed": fed.view(),
    }


def reminders() -> dict:
    with closing(_connect()) as con, con:
        remind, reason = con.execute("SELECT remind, reason FROM reminders").fetchone()
        rates = con.execute("SELECT remind FROM fed_reminder").fetchone()[0]
    return {"remind": bool(remind), "reason": bool(reason), "fed": bool(rates)}


def set_reminders(remind: bool, reason: bool, rates: bool | None = None) -> None:
    """`rates` is about Fed decisions. None leaves that choice as it is."""
    with closing(_connect()) as con, con:
        con.execute("UPDATE reminders SET remind=?, reason=?", (remind, reason))
        if rates is not None:
            con.execute("UPDATE fed_reminder SET remind=?", (rates,))


def _is_time(day: date, until: time, now: datetime) -> bool:
    """From the morning of the last trading day before, until the news could be out."""
    before = day - timedelta(days=1)
    while not market.is_trading_day(before):
        before -= timedelta(days=1)
    return datetime.combine(before, REMIND_FROM, market.NY) <= now < datetime.combine(day, until, market.NY)


def _say(day: date) -> str:
    return f"{day:%A}, {day:%b} {day.day}"


def _reason(symbol: str) -> list[str]:
    try:
        note = next(iter(journal.view(symbol)), None)
    except Exception:
        log.warning("The journal could not be read for %s", symbol, exc_info=True)
        return []
    if not note:
        return []
    text = note["text"] if len(note["text"]) <= LONGEST else note["text"][:LONGEST].rstrip() + "…"
    lines = [f"Why you own it: {text}"]
    if note["conditions"]:
        lines.append("What would prove you wrong:")
        lines += [f"- {c['text']}{' (true now)' if c['met'] else ''}" for c in note["conditions"]]
    return lines


def _message(r: dict, moved_from: date | None, with_reason: bool) -> str:
    hour = {"before": ", before the market opens", "after": ", after the market closes", None: ""}[r["time"]]
    when = _say(date.fromisoformat(r["date"])) + hour
    if r["confirmed"]:
        lines = [f"{r['symbol']}: {r['name']} reports results on {when}. {market.YAHOO} lists this date as confirmed."]
    else:
        lines = [f"{r['symbol']}: {r['name']} is expected to report results on {when}. This date is not confirmed."]
    if moved_from:
        lines.append(f"An earlier message said {_say(moved_from)}. The date has changed.")
    if r["old"]:
        checked = datetime.fromisoformat(r["checked"]).astimezone(market.NY).date()
        lines.append(f"The date could not be checked again since {_say(checked)}.")
    return "\n".join([*lines, *(_reason(r["symbol"]) if with_reason else [])])


def _fed_message(now: datetime) -> list[dict]:
    found = fed.view(now)
    if not found or not found["date"]:
        return []
    day, last = date.fromisoformat(found["date"]), found["last"]
    if not _is_time(day, fed.OUT, now):
        return []
    sure = "decides" if found["confirmed"] else "is expected to decide"
    text = f"The US central bank, the Fed, {sure} on interest rates on {_say(day)}."
    if last and last["action"] and not found["missing"]:
        text += f" Its rate is now {last['low']:g}–{last['high']:g}%."
    title = f"Fed decision {'on' if found['confirmed'] else 'expected'} {day:%b} {day.day}"
    return [{"id": f"fed {day}", "title": title, "text": f"{text}\n{found['calendar']}"}]


def messages(sent: list[str], now: datetime | None = None) -> list[dict]:
    """Reminders, and a correction when a date changed after its reminder. `sent` lists old ids, newest first."""
    chosen = reminders()
    now = (now or datetime.now(market.NY)).astimezone(market.NY)
    out = _fed_message(now) if chosen["fed"] else []
    if not chosen["remind"]:
        return out
    for symbol in portfolio.held():
        try:
            r = next_results(symbol, now)
        except market.DataUnavailable:
            continue  # already recorded on the data status page
        if not r["date"]:
            continue
        day = date.fromisoformat(r["date"])
        told = next((date.fromisoformat(i.split()[2]) for i in sent if i.startswith(f"results {symbol} ")), None)
        moved = (
            told
            if told and told != day and abs(day - told) <= SAME_RESULTS and now.date() - told <= STILL_NEWS
            else None
        )
        if _is_time(day, time(16) if r["time"] == "after" else time(0), now):
            out.append(
                {
                    "id": f"results {symbol} {day}",
                    "symbol": symbol,
                    "title": f"{symbol} results {'on' if r['confirmed'] else 'expected'} {day:%b} {day.day}",
                    "text": _message(r, moved, chosen["reason"]),
                }
            )
        elif moved:
            out.append(
                {
                    "id": f"moved {symbol} {moved}",
                    "symbol": symbol,
                    "title": f"{symbol} results date changed",
                    "text": _message(r, moved, False),
                }
            )
    return out
