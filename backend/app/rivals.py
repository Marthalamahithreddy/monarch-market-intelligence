"""Companies that someone wants to compare again: a name and two to five of them, in their order."""

import json
import sqlite3
from contextlib import closing

from . import watchlist

LIMIT = 20
MOST = 5  # as many as the Compare page takes


class BadRivals(Exception):
    """Not saved. The message says why."""


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS rivals (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
           symbols TEXT NOT NULL)"""
    )
    return con


def saved() -> list[dict]:
    with closing(_connect()) as con, con:
        rows = con.execute("SELECT id, name, symbols FROM rivals ORDER BY name COLLATE NOCASE").fetchall()
    return [{"id": i, "name": name, "symbols": json.loads(symbols)} for i, name, symbols in rows]


def save(name: str, symbols: list[str]) -> None:
    name, symbols = name.strip(), list(dict.fromkeys(s.upper() for s in symbols))
    if not name:
        raise BadRivals("Give these companies a name first.")
    if not 2 <= len(symbols) <= MOST:
        raise BadRivals("Choose two to five companies first.")
    if len(saved()) >= LIMIT:
        raise BadRivals(f"You can save up to {LIMIT} of these. Remove one first.")
    try:
        with closing(_connect()) as con, con:
            con.execute("INSERT INTO rivals (name, symbols) VALUES (?, ?)", (name, json.dumps(symbols)))
    except sqlite3.IntegrityError as exc:
        raise BadRivals("You have already saved companies under that name. Choose another one.") from exc


def rename(old: str, new: str) -> None:
    """For a company that changed its ticker."""
    with closing(_connect()) as con, con:
        for i, symbols in con.execute("SELECT id, symbols FROM rivals").fetchall():
            if old in (now := json.loads(symbols)):
                moved = list(dict.fromkeys(new if s == old else s for s in now))
                con.execute("UPDATE rivals SET symbols=? WHERE id=?", (json.dumps(moved), i))


def delete(which: int) -> bool:
    with closing(_connect()) as con, con:
        return con.execute("DELETE FROM rivals WHERE id=?", (which,)).rowcount > 0
