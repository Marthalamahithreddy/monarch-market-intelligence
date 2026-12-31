"""Keeps the app useful when a data source fails: a record of each source's health, and saved copies."""

import io
import json
import logging
import os
import re
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from .config import DATA

log = logging.getLogger(__name__)
DB = DATA / "feeds.db"
SAVED = DATA / "saved"


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS feeds (name TEXT PRIMARY KEY, ok_at TEXT, failed_at TEXT, error TEXT)")
    return con


def _write(sql: str, values: tuple) -> None:
    """A health record must never be the reason a page fails."""
    try:
        with closing(_connect()) as con, con:
            con.execute(sql, values)
    except sqlite3.Error:
        log.warning("Could not record the health of a data source", exc_info=True)


def worked(name: str) -> None:
    _write(
        "INSERT INTO feeds (name, ok_at) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET ok_at=excluded.ok_at",
        (name, datetime.now(UTC).isoformat()),
    )


def failed(name: str, error: Exception | str) -> None:
    text = str(error) or type(error).__name__
    if re.search(r"Max retries|HTTPSConnection|curl: \(", text):
        text = "could not connect"
    # Addresses can carry keys, so they are never stored.
    text = re.sub(r"https?://\S+", "[address]", text)[:160]
    _write(
        """INSERT INTO feeds (name, failed_at, error) VALUES (?, ?, ?)
           ON CONFLICT(name) DO UPDATE SET failed_at=excluded.failed_at, error=excluded.error""",
        (name, datetime.now(UTC).isoformat(), text),
    )


def status() -> list[dict]:
    with closing(_connect()) as con:
        rows = con.execute("SELECT name, ok_at, failed_at, error FROM feeds ORDER BY name").fetchall()
    return [
        {
            "name": name,
            "ok_at": ok_at,
            "failed_at": failed_at,
            "error": error,
            "working": bool(ok_at) and (not failed_at or ok_at > failed_at),
        }
        for name, ok_at, failed_at, error in rows
    ]


def keep(path: Path, write: Callable[[Path], object]) -> None:
    """Saves a file whole, so that nobody reads half of one and a crash cannot leave one.

    `write` gets a name of its own, because two pages can fetch the same thing at once.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.partial")
    try:
        write(partial)
        partial.replace(path)
    except PermissionError:
        # Windows does not replace a file while someone reads it. The older one stays until next time.
        if not path.exists():
            raise
        log.warning("Could not replace %s", path.name)
    finally:
        partial.unlink(missing_ok=True)


def table(path: Path) -> pd.DataFrame:
    """A saved table, read in one go. By its name it would be opened twice, with a newer one put there in between."""
    return pd.read_parquet(io.BytesIO(path.read_bytes()))


def with_copy(feed: str, key: str, fetch: Callable[[], dict], unknown: tuple = ()) -> dict:
    """Fetch and save a copy. If the source fails, return the last copy instead.

    `unknown` lists the errors that mean there is no such item. Without a copy those say nothing
    about the source, because someone may simply have typed a ticker that does not exist.
    """
    path = SAVED / f"{key}.json"
    try:
        value = fetch()
    except Exception as exc:
        if not path.exists():
            if not isinstance(exc, unknown):
                failed(feed, exc)
            raise
        failed(feed, exc)
        log.warning("%s failed; using the copy saved earlier for %s", feed, key, exc_info=True)
        return json.loads(path.read_text())
    worked(feed)
    keep(path, lambda to: to.write_text(json.dumps(value)))
    return value
