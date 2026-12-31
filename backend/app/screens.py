"""Saved screens, and a record of which stocks entered or left each one."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from . import strength
from .config import DATA
from .screener import apply_filters

DB = DATA / "screens.db"


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute(
        """CREATE TABLE IF NOT EXISTS screens (
            id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, filters TEXT NOT NULL,
            matches TEXT NOT NULL, entered TEXT NOT NULL DEFAULT '[]',
            departed TEXT NOT NULL DEFAULT '[]', changed_at TEXT)"""
    )
    return con


def _as_dict(row: sqlite3.Row) -> dict:
    out = dict(row)
    for key in ("filters", "matches", "entered", "departed"):
        out[key] = json.loads(out[key])
    return out


def saved() -> list[dict]:
    with closing(_connect()) as con:
        return [_as_dict(row) for row in con.execute("SELECT * FROM screens ORDER BY name")]


def save(name: str, filters: dict, rows: list[dict]) -> dict:
    """Create a screen, or replace the filters of the one with the same name."""
    with closing(_connect()) as con, con:
        con.execute(
            """INSERT INTO screens (name, filters, matches) VALUES (?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET filters=excluded.filters, matches=excluded.matches,
               entered='[]', departed='[]', changed_at=NULL""",
            (name, json.dumps(filters), json.dumps(apply_filters(rows, filters))),
        )
        return _as_dict(con.execute("SELECT * FROM screens WHERE name=?", (name,)).fetchone())


def delete(screen_id: int) -> bool:
    with closing(_connect()) as con, con:
        return con.execute("DELETE FROM screens WHERE id=?", (screen_id,)).rowcount > 0


def refresh(rows: list[dict]) -> list[dict]:
    """Re-run every screen. The last change stays visible until the next one happens."""
    with closing(_connect()) as con, con:
        for screen in map(_as_dict, con.execute("SELECT * FROM screens").fetchall()):
            if not strength.table() and set(screen["filters"].get("ranges") or {}) & set(strength.FIELDS):
                continue  # without the figures every company would seem to have left
            now, before = apply_filters(rows, screen["filters"]), screen["matches"]
            if set(now) != set(before):
                con.execute(
                    "UPDATE screens SET matches=?, entered=?, departed=?, changed_at=? WHERE id=?",
                    (
                        json.dumps(now),
                        json.dumps(sorted(set(now) - set(before))),
                        json.dumps(sorted(set(before) - set(now))),
                        datetime.now(UTC).isoformat(),
                        screen["id"],
                    ),
                )
        return [_as_dict(r) for r in con.execute("SELECT * FROM screens ORDER BY name").fetchall()]
