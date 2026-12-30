"""The list of notifications in the app: everything that is also sent by Telegram or email, kept for 90 days."""

import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

from . import market, watchlist

KEPT = timedelta(days=90)
SHOWN = 100
OWN = ("price", "rule", "order", "report")  # what the user asked to be told, as opposed to news about companies
FIELDS = ("id", "at", "kind", "symbol", "title", "text", "seen")


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS notices (id TEXT PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL, symbol TEXT,
           title TEXT NOT NULL, text TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0)"""
    )
    # The same table as in alerts.py. A row of its own there says that the list was filled once.
    con.execute("CREATE TABLE IF NOT EXISTS sent (channel TEXT, id TEXT, at TEXT, PRIMARY KEY (channel, id))")
    return con


def _short(text: str) -> str:
    """The first line, which says it all. The rest is links and background, and the app has pages for that."""
    return re.sub(r":?\s*https?://\S+", "", text.split("\n", 1)[0]).strip()


def keep(items: list[dict], whole: bool = True) -> None:
    """Add what is new. `whole` says that `items` is everything, and not only the price alerts.

    The first time, news from the days before is added as already seen, so the list does not start with a pile.
    """
    now = datetime.now(market.NY)
    stamp = now.isoformat(timespec="seconds")
    with closing(_connect()) as con, con:
        first = whole and con.execute("INSERT OR IGNORE INTO sent VALUES ('MMI', 'list', ?)", (stamp,)).rowcount > 0
        for i in reversed(items):  # so that the first stays on top
            if i.get("covered"):
                continue
            kind = i.get("kind", "news")
            values = (i["id"], i["at"] if kind in ("price", "order") else stamp, kind, i.get("symbol"), i["title"])
            seen = first and kind not in OWN
            con.execute(
                "INSERT OR IGNORE INTO notices VALUES (?, ?, ?, ?, ?, ?, ?)",
                (*values, i["text"] if kind == "month" else _short(i["text"]), seen),
            )
        con.execute("DELETE FROM notices WHERE at < ?", ((now - KEPT).isoformat(timespec="seconds"),))


def view() -> dict:
    """Newest first. `last` is what to pass to `seen` once these have been shown."""
    with closing(_connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM notices ORDER BY at DESC, rowid DESC LIMIT ?", (SHOWN,))
        found = [dict(zip(FIELDS, r, strict=True)) for r in rows]
        last = con.execute("SELECT COALESCE(MAX(rowid), 0) FROM notices").fetchone()[0]
    return {"items": [n | {"seen": bool(n["seen"])} for n in found], "last": last}


def get(notice: str) -> dict | None:
    with closing(_connect()) as con:
        row = con.execute(f"SELECT {', '.join(FIELDS)} FROM notices WHERE id=?", (notice,)).fetchone()
    return row and dict(zip(FIELDS, row, strict=True))


def unseen() -> dict:
    """How many are new, and the ones the user asked for, which the open page announces."""
    items = [n for n in view()["items"] if not n["seen"]]
    return {"count": len(items), "own": [{k: n[k] for k in ("id", "title", "text")} for n in items if n["kind"] in OWN]}


def seen(last: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE notices SET seen=1 WHERE rowid<=?", (last,))
