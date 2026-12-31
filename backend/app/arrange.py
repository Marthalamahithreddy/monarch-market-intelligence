"""The order of the sections on a company's page, and which are put away. It is the same for every company.

The page knows its sections and their usual order. Only what someone changed is kept here, so a section that a later
version adds still finds its place.
"""

import json
import sqlite3
from contextlib import closing

from . import watchlist


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS page_order (id INTEGER PRIMARY KEY CHECK (id = 1), sections TEXT NOT NULL,
           away TEXT NOT NULL)"""
    )
    return con


def saved() -> dict[str, list[str]]:
    """Both lists are empty for the usual page."""
    with closing(_connect()) as con, con:
        row = con.execute("SELECT sections, away FROM page_order").fetchone()
    return {"sections": json.loads(row[0]), "away": json.loads(row[1])} if row else {"sections": [], "away": []}


def save(sections: list[str], away: list[str]) -> None:
    with closing(_connect()) as con, con:
        if sections:
            con.execute("INSERT OR REPLACE INTO page_order VALUES (1, ?, ?)", (json.dumps(sections), json.dumps(away)))
        else:
            con.execute("DELETE FROM page_order")
