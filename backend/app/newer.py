"""Whether a newer MMI is out. It asks GitHub for the number of the latest release, and sends nothing about the user."""

import json
import re
import threading
from datetime import UTC, datetime, timedelta

import requests

from . import backup
from .config import DATA

FILE = DATA / "newer.json"
LATEST = "https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest"
AGAIN = timedelta(hours=20)  # so that it is asked once a day, also when the app starts a little earlier than yesterday
_lock = threading.Lock()


def _saved() -> dict:
    """Not in the database, because a backup should not change every day for this."""
    try:
        return {"ask": True, "latest": None, "asked": None} | json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ask": True, "latest": None, "asked": None}


def _save(**new) -> None:
    with _lock:
        partial = FILE.with_suffix(".partial")
        partial.write_text(json.dumps(_saved() | new), encoding="utf-8")
        partial.replace(FILE)


def _parts(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def _fetch() -> str:
    """GitHub answers with the address of the latest release, which ends in its number."""
    answer = requests.head(LATEST, allow_redirects=False, timeout=15, headers={"User-Agent": "MMI"})
    found = re.search(r"/releases/tag/v(\d+\.\d+\.\d+)$", answer.headers.get("Location", ""))
    if not found:
        raise ValueError(f"no version in GitHub's answer ({answer.status_code})")
    return found[1]


def check(now: datetime | None = None) -> None:
    """Ask, unless the user turned it off or it was asked today."""
    now = now or datetime.now(UTC)
    saved = _saved()
    if not saved["ask"] or (saved["asked"] and timedelta(0) <= now - datetime.fromisoformat(saved["asked"]) < AGAIN):
        return
    _save(latest=_fetch(), asked=now.isoformat())


def view() -> dict:
    """`newer` is the version to get, or null."""
    saved, mine = _saved(), backup.version()
    latest = saved["latest"] if saved["ask"] else None
    return {"version": mine, "ask": saved["ask"], "newer": latest if latest and _parts(latest) > _parts(mine) else None}


def set_asking(ask: bool) -> None:
    _save(ask=ask)
