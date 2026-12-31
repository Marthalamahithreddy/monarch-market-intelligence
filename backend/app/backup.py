"""Copies of what the user typed in: trades, notes, the practice account, the watchlist and saved screens.

A copy is one zip file, kept on this computer. It never holds the .env file, the SEC contact or anything downloaded.
"""

import io
import json
import logging
import re
import sqlite3
import threading
import tomllib
import zipfile
import zlib
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from . import (
    alerts,
    arrange,
    journal,
    monthly,
    notices,
    portfolio,
    practice,
    pricealerts,
    rivals,
    screens,
    upcoming,
    watchlist,
)
from .cache import clear_all
from .config import DATA, ROOT

log = logging.getLogger(__name__)
FOLDER = DATA / "backups"
KEEP = 10  # of each group
BIGGEST = 50_000_000  # bytes, for one file inside a copy
NAME = re.compile(r"mmi-backup-\d{4}-\d\d-\d\d-\d{9}-(daily|change|manual)\.zip")
TABLES = {
    "portfolio.db": {"trades", "notes", "conditions", "accounts", "moves", "own", "mix", "goals", "regular"},
    "practice.db": {"account", "orders", "rules", "rule_orders", "interest", "replays"},
    "watchlist.db": {
        "stocks",
        "settings",
        "sent",
        "coming",
        "reminders",
        "fed_reminder",
        "price_alerts",
        "notices",
        "monthly",
        "report_rules",
        "groups",
        "members",
        "page_order",
        "rivals",
    },
    "screens.db": {"screens"},
}
COUNTS = {"trades": "portfolio.db", "notes": "portfolio.db", "orders": "practice.db", "stocks": "watchlist.db"}
COUNTS |= {"screens": "screens.db", "own": "portfolio.db", "rules": "practice.db"}
COUNTS |= {"price_alerts": "watchlist.db", "goals": "portfolio.db"}
# Columns that older copies lack: from before v1.6 and v2.0, and from the first days of goals. The app adds them.
NEWER = {("trades", "account"), ("trades", "source"), ("trades", "part")}
NEWER |= {("goals", "noted"), ("goals", "began"), ("goals", "first"), ("goals", "fee"), ("goals", "tax")}
NEWER |= {("goals", "bonds"), ("goals", "rise"), ("goals", "sums")}
NEWER |= {("price_alerts", "percent"), ("price_alerts", "start"), ("price_alerts", "base")}
NEWER |= {(table, column) for table in ("orders", "rule_orders") for column in practice.LATER}
_lock = threading.RLock()


class BackupFailed(Exception):
    """The message is safe to show, and says that nothing was changed."""


class BadBackup(Exception):
    """A file that is not a copy made by MMI. The message says why."""


def _files() -> dict[str, Path]:
    return {
        "portfolio.db": portfolio.DB,
        "practice.db": practice.DB,
        "watchlist.db": watchlist.DB,
        "screens.db": screens.DB,
    }


def version() -> str:
    return tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


# --- Reading and writing the databases --------------------------------------------------------------


def snapshot() -> dict[str, bytes]:
    """Every database as it is at this moment, even while another part of the app writes to it."""
    out = {}
    for name, path in _files().items():
        with closing(sqlite3.connect(":memory:")) as copy:
            if path.exists():
                with closing(sqlite3.connect(path, timeout=10)) as con:
                    con.backup(copy)
            out[name] = copy.serialize() or b""
    return out


def _open(data: bytes) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    if data:
        con.deserialize(data)
    return con


def _count(files: dict[str, bytes]) -> dict[str, int]:
    out = {}
    for table, name in COUNTS.items():
        with closing(_open(files[name])) as con:
            there = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            out[table] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] if there else 0
    return out


def _write(files: dict[str, bytes]) -> None:
    for name, path in _files().items():
        with closing(_open(files[name])) as new, closing(sqlite3.connect(path, timeout=10)) as con:
            new.backup(con)
        path.chmod(0o600)


# --- Making copies --------------------------------------------------------------------------------


def _describe(path: Path) -> dict | None:
    try:
        with zipfile.ZipFile(path) as z:
            about = json.loads(z.read("about.json"))
        return {"name": path.name, "size": path.stat().st_size} | {
            k: about[k] for k in ("made", "why", "version", "counts")
        }
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None


def copies() -> list[dict]:
    """Newest first. A file that cannot be read is left out."""
    if not FOLDER.is_dir():
        return []
    found = [_describe(p) for p in FOLDER.iterdir() if NAME.fullmatch(p.name)]
    return sorted((f for f in found if f), key=lambda f: f["made"], reverse=True)


def _prune(group: str) -> None:
    names = [c["name"] for c in copies() if c["name"].endswith(f"-{group}.zip")]
    for name in names[KEEP:]:
        (FOLDER / name).unlink(missing_ok=True)


def _same_as(name: str, files: dict[str, bytes]) -> bool:
    try:
        return _read((FOLDER / name).read_bytes()) == files
    except (OSError, BadBackup):
        return False


def make(group: str, why: str) -> str | None:
    """The new copy's name, or None if there is nothing to copy or the newest copy already holds the same."""
    with _lock:
        try:
            files = snapshot()
            counts = _count(files)
            if not any(counts.values()):
                return None
            old = copies()
            if group == "change" and old and _same_as(old[0]["name"], files):
                return None
            now = datetime.now(UTC)
            about = {"made": now.isoformat(), "why": why, "version": version(), "counts": counts}
            FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
            name = f"mmi-backup-{now.astimezone():%Y-%m-%d-%H%M%S}{now.microsecond // 1000:03d}-{group}.zip"
            part = FOLDER / f"{name}.part"
            part.touch(mode=0o600)
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("about.json", json.dumps(about))
                for file, data in files.items():
                    z.writestr(file, data)
            part.replace(FOLDER / name)  # a copy is either whole or not there
            _prune(group)
            return name
        except (OSError, sqlite3.Error) as exc:
            log.warning("No backup could be made", exc_info=True)
            raise BackupFailed("A backup could not be made, so nothing was changed. Is the disk full?") from exc


def before(what: str) -> None:
    """Called ahead of anything that replaces or deletes what the user typed in."""
    make("change", f"Before {what}")


def on_start() -> None:
    """The first start of another version: copy the data before that version touches it.

    Versions before v1.6 made no copies, so data without any copy is from one of those.
    """
    old = copies()
    if old[0]["version"] != version() if old else any(path.exists() for path in _files().values()):
        before("updating MMI")


def daily() -> None:
    today = datetime.now().date()
    for c in copies():
        if c["name"].endswith("-daily.zip") and datetime.fromisoformat(c["made"]).astimezone().date() == today:
            return
    make("daily", "Daily")


# --- Restoring ------------------------------------------------------------------------------------


def _read(data: bytes) -> dict[str, bytes]:
    """The databases in a copy, after checking that they are whole and hold only what MMI writes."""
    wrong = BadBackup("That file is not an MMI backup, or it is damaged. Nothing was changed.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if any(z.getinfo(name).file_size > BIGGEST for name in TABLES):
                raise wrong
            files = {name: z.read(name) for name in TABLES}
    except (KeyError, ValueError, OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error):
        raise wrong from None
    for name, content in files.items():
        try:
            with closing(_open(content)) as con:
                if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise wrong
                parts = con.execute("SELECT type, name FROM sqlite_master").fetchall()
        except (sqlite3.Error, OverflowError):
            raise wrong from None
        if any(kind not in ("table", "index") for kind, _ in parts):
            raise wrong
        if {n for kind, n in parts if kind == "table" and not n.startswith("sqlite_")} - TABLES[name]:
            raise BadBackup("That backup was made by a newer MMI. Update MMI first. Nothing was changed.")
    _check_columns(files)
    return files


def _check_columns(files: dict[str, bytes]) -> None:
    """A table that lacks what the app reads would break every page, so it is refused."""
    with closing(sqlite3.connect(":memory:")) as con:
        con.executescript(SHAPE)
        for name, data in files.items():
            with closing(_open(data)) as copy:
                for table in TABLES[name]:
                    has = {c[1] for c in copy.execute(f"PRAGMA table_info({table})")}
                    needs = {c[1] for c in con.execute(f"PRAGMA table_info({table})")}
                    if has and needs - has - {c for t, c in NEWER if t == table}:
                        raise BadBackup("That file is not an MMI backup, or it is damaged. Nothing was changed.")


SHAPE = """
CREATE TABLE trades (id, symbol, day, side, shares, price, fee, account, source, part);
CREATE TABLE accounts (id, name, owner, retirement);
CREATE TABLE moves (id, symbol, day, shares, source, target);
CREATE TABLE own (id, account, kind, name, value, day);
CREATE TABLE mix (kind, percent);
CREATE TABLE goals (id, name, amount, until, monthly, stocks, counts, saved, noted, began, first, fee, tax, bonds,
    rise, sums);
CREATE TABLE regular (id, symbol, account, amount, every, since, done);
CREATE TABLE notes (symbol, text, written);
CREATE TABLE conditions (id, symbol, kind, value, met_since, known);
CREATE TABLE account (id, cash, started, fund_price);
CREATE TABLE orders (id, symbol, side, shares, dollars, limit_price, placed, status, at, price, filled, reason,
    stop_price, then_stop, then_target, why);
CREATE TABLE rules (id, symbol, strategy, amount, monthly, fall, setting, stop, target, started, fund_price,
    skipped);
CREATE TABLE rule_orders (id, rule, symbol, side, shares, dollars, limit_price, placed, status, at, price, filled,
    reason, stop_price, then_stop, then_target, why);
CREATE TABLE interest (account, day, amount);
CREATE TABLE replays (id, symbol, start, choices, ended, yours, held, fund);
CREATE TABLE stocks (symbol);
CREATE TABLE settings (id, threshold);
CREATE TABLE sent (channel, id, at);
CREATE TABLE coming (symbol, name, fund, date, confirmed, time, checked, tried);
CREATE TABLE reminders (id, remind, reason);
CREATE TABLE fed_reminder (id, remind);
CREATE TABLE price_alerts (id, symbol, price, rises, made, checked, hit_at, hit_price, percent, start, base);
CREATE TABLE groups (id, name);
CREATE TABLE members (list, symbol);
CREATE TABLE monthly (id, tell, send, since);
CREATE TABLE report_rules (id, tell, debt, figures, claims, own);
CREATE TABLE notices (id, at, kind, symbol, title, text, seen);
CREATE TABLE page_order (id, sections, away);
CREATE TABLE rivals (id, name, symbols);
CREATE TABLE screens (id, name, filters, matches, entered, departed, changed_at);
"""


def look(data: bytes) -> dict:
    """What a file from elsewhere holds, before anything is replaced."""
    return {"counts": _count(_read(data))}


def content(name: str) -> bytes:
    """A copy by its name. Any other path is refused."""
    path = FOLDER / name
    if not NAME.fullmatch(name) or not path.is_file():
        raise FileNotFoundError(name)
    return path.read_bytes()


def _sent() -> list[tuple]:
    with closing(alerts._connect()) as con:
        return con.execute("SELECT channel, id, at FROM sent").fetchall()


def restore(data: bytes) -> dict:
    """Put a copy back. What was there is copied first, so this can be undone too."""
    files = _read(data)
    with _lock:
        before("restoring a backup")
        now, sent = snapshot(), _sent()
        try:
            _write(files)
            # An alert that already went out must not go out again.
            with closing(alerts._connect()) as con, con:
                con.executemany("INSERT OR IGNORE INTO sent VALUES (?, ?, ?)", sent)
            parts = (portfolio, journal, practice, upcoming, screens, pricealerts, notices, monthly, arrange, rivals)
            for part in parts:
                (portfolio.connect if part is portfolio else part._connect)().close()
        except (OSError, sqlite3.Error) as exc:
            log.warning("The backup could not be put back", exc_info=True)
            _write(now)
            raise BackupFailed("The backup could not be put back, so your data is as it was.") from exc
        clear_all()
    return {"counts": _count(files)}
