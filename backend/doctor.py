"""`mmi doctor`: looks for what can be wrong with this copy of MMI, whether or not it runs.

It changes nothing, sends nothing anywhere and never opens the .env file, which holds keys.
"""

import datetime as dt
import os
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import versions

ROOT = Path(__file__).resolve().parent.parent
ROOM = 1_000_000_000  # bytes. An update needs 800 MB for a moment.
NAMES = {
    "portfolio.db": "trades",
    "practice.db": "practice",
    "watchlist.db": "watchlist and alerts",
    "screens.db": "saved searches",
}
BACKUP = re.compile(r"mmi-backup-(\d{4}-\d\d-\d\d)-\d+-\w+\.zip")


def good(says: str) -> dict:
    return {"state": "good", "says": says}


def note(says: str) -> dict:
    return {"state": "note", "says": says}


def bad(says: str) -> dict:
    return {"state": "bad", "says": says}


def version() -> str:
    return versions.of(ROOT) or "of an unknown version"


def copy() -> list[dict]:
    whole = versions.of(ROOT)
    if not whole:
        return [bad(f"The copy in {ROOT} is not whole. Download MMI.zip again. Your data is kept elsewhere.")]
    out = [good(f"MMI {whole} is in {ROOT}")]
    if not versions.python(ROOT).exists():
        out.append(bad("Its packages are missing. Start MMI with its Start MMI file, which sets them up."))
    if failed := versions.state()["failed"]:
        out.append(note(f"Version {failed} did not start on this computer, so MMI went back to the one before."))
    return out


def broken(path: Path) -> str | None:
    """What is wrong with a file of the user's data. It is only read."""
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as con:
            said = con.execute("PRAGMA quick_check(1)").fetchone()[0]
            return None if said == "ok" else said
    except sqlite3.OperationalError as exc:
        return None if "locked" in str(exc) else str(exc)  # MMI is writing in it at this moment
    except sqlite3.DatabaseError as exc:
        return str(exc)


def data(folder: Path) -> list[dict]:
    if not folder.is_dir():
        return [note("Nothing is saved yet. MMI makes its folder the first time it starts.")]
    out = []
    if not os.access(folder, os.W_OK):
        out.append(bad(f"MMI may not write in {folder}, so it cannot save anything. Change that folder's permissions."))
    wrong = {n: why for n in NAMES if (folder / n).exists() and (why := broken(folder / n))}
    for name, why in wrong.items():
        fix = "Restore a backup under Settings, Backups."
        out.append(bad(f"The file with your {NAMES[name]}, {name}, is damaged: {why}. {fix}"))
    if not wrong:
        out.append(good(f"Your data is in {folder}, and it can be read"))
    if sys.platform != "win32":
        seen = [n for n in (*NAMES, "contact.txt") if (folder / n).exists() and (folder / n).stat().st_mode & 0o077]
        if seen and folder.stat().st_mode & 0o077:
            out.append(note("Other accounts on this computer can open your data. MMI closes that when it starts."))
    free = shutil.disk_usage(folder).free
    if free < ROOM:
        out.append(bad(f"Only {free / 1e6:,.0f} MB is free on this disk. An update needs 800 MB for a moment."))
    return out


def backups(folder: Path, today: dt.date) -> list[dict]:
    days = [m[1] for p in (folder / "backups").glob("*.zip") if (m := BACKUP.fullmatch(p.name))]
    if not days:
        return [note("There is no backup yet. MMI makes one each day it runs, once there is something to keep.")]
    last = dt.date.fromisoformat(max(days))
    text = f"The last backup is from {last:%b} {last.day}, {last.year}"
    return [good(text) if (today - last).days <= 7 else note(f"{text}. MMI makes one each day it runs.")]


def live(mmi) -> list[dict]:
    """What only a running MMI knows."""
    out = [good(f"MMI is running at {mmi.url}")]
    status = mmi.get("status", seconds=30)
    failing = [f for f in status["feeds"] if not f["working"]]
    if status["feeds"] and not failing:
        out.append(good(f"All {len(status['feeds'])} data sources answered the last time they were asked"))
    for f in failing:
        # One that worked before is mostly a pause, or a daily limit. MMI shows its last saved copy meanwhile.
        never = "" if f["ok_at"] else " It has never worked here."
        out.append(
            (note if f["ok_at"] else bad)(f"{f['name']} did not answer the last time: {f['error'].rstrip('.')}.{never}")
        )
    if not status["sec"]:
        out.append(note("SEC filings are off. Add your name and email under Settings, SEC filings."))
    news = mmi.get("newer", seconds=30)
    if news["newer"]:
        out.append(note(f"Version {news['newer']} is out. Press Update in MMI."))
    if news["version"] != version():
        again = "Set the command up again under Settings, Terminal."
        out.append(note(f"Version {news['version']} is running, but this command belongs to {version()}. {again}"))
    if problem := mmi.get("update", seconds=30)["problem"]:
        out.append(bad(f"The last update did not work: {problem}"))
    return out


def look(mmi) -> list[dict]:
    """`mmi` is the running copy, or None."""
    folder = versions.data_folder(versions.HOME, Path.home(), sys.platform, os.environ)
    out = copy() + data(folder) + backups(folder, dt.date.today())
    if mmi is None:
        out.append(note('MMI is not running, so its data sources were not checked. Type "mmi start" to start it.'))
        if (folder / "mmi.log").is_file():
            out.append(good(f"What MMI said the last time it ran is in {folder / 'mmi.log'}"))
        return out
    try:
        return out + live(mmi)
    except Exception as exc:  # whatever it is, the rest is still worth reading
        return [*out, bad(f"MMI runs, but does not answer as it should: {exc}")]
