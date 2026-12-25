"""When the Federal Reserve decides on interest rates next, and what it decided last. Never a prediction.

Both are read from its own website. Its calendar calls a date tentative until the meeting before it.
A decision is only given when the statement says it in the words it always uses. Otherwise it is left unread.
"""

import html
import logging
import re
import threading
from datetime import date, datetime, time, timedelta

import requests

from . import feeds, market

log = logging.getLogger(__name__)
FEED = "Federal Reserve: rate decisions"
SITE = "https://www.federalreserve.gov"
CALENDAR = f"{SITE}/monetarypolicy/fomccalendars.htm"
RECHECK = timedelta(hours=6)
SOON = timedelta(minutes=10)  # while a decision is due, or after a failure
OLD = timedelta(hours=24)
OUT = time(14)  # New York time at which decisions are published
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
SAID = {"raise": "raised", "increase": "raised", "lower": "cut", "reduce": "cut", "decrease": "cut"}
SAID |= {"maintain": "kept", "keep": "kept", "leave": "kept"}
PART = r"\d+(?:-\d/\d)?|\d/\d"  # 4, 4-1/4 or 1/4
DECISION = re.compile(
    rf"(?i)\bdecided (?:today )?to ({'|'.join(SAID)}) (?:[a-z]+ )?target range for the federal funds rate"
    rf"[^.]{{0,80}}?\b(?:to|at) ({PART}) to ({PART}) percent"
)

_lock = threading.Lock()
_kept: dict = {}  # the last answer, and when it was asked for


def _get(url: str) -> str:
    answer = requests.get(url, headers={"User-Agent": "monarch-market-intelligence/1.8"}, timeout=20)
    answer.raise_for_status()
    answer.encoding = "utf-8"
    return answer.text


def _words(page: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return " ".join(re.sub(r"[‐‑‒–−]", "-", text).split())


def meetings(page: str) -> list[date]:
    """The last day of every regular two-day meeting, when the decision comes out."""
    out = set()
    parts = re.split(r">\s*(\d{4}) FOMC Meetings", page)
    for year, panel in zip(parts[1::2], parts[2::2], strict=True):
        rows = re.findall(r"fomc-meeting__month[^>]*>(.*?)</div>.*?fomc-meeting__date[^>]*>(.*?)</div>", panel, re.S)
        for month, days in rows:
            # Other rows are votes between meetings, or meetings that were cancelled.
            two = re.fullmatch(r"(\d{1,2})-(\d{1,2}) ?\*?", _words(days))
            names = [m for m in re.split(r"\W+", _words(month).lower()) if m]
            if two and names and names[-1][:3] in MONTHS:
                out.add(date(int(year), MONTHS.index(names[-1][:3]) + 1, int(two[2])))
    return sorted(out)


def _number(text: str) -> float:
    whole, _, part = text.rpartition("-")
    if "/" not in part:
        return float(part)
    top, bottom = part.split("/")
    return int(whole or 0) + int(top) / int(bottom)


def decision(page: str) -> dict | None:
    """{action, low, high} from a statement. None if it does not say so clearly."""
    m = DECISION.search(_words(page))
    if not m:
        return None
    low, high = _number(m[2]), _number(m[3])
    return {"action": SAID[m[1].lower()], "low": low, "high": high} if 0 <= low < high <= low + 1 else None


def _fetch(now: datetime) -> dict:
    page = _get(CALENDAR)
    days = meetings(page)
    if not days:
        raise market.DataUnavailable("the calendar could not be read")
    published = sorted(set(re.findall(r"/newsevents/pressreleases/monetary(\d{8})a\.htm", page)), reverse=True)
    last = None
    for stamp in published[:4]:
        day, url = datetime.strptime(stamp, "%Y%m%d").date(), f"{SITE}/newsevents/pressreleases/monetary{stamp}a.htm"
        said = decision(_get(url))
        # A statement between meetings may be about something else. One from a meeting is always the decision.
        if said or day in days:
            last = {"date": day.isoformat(), "url": url, **(said or {"action": None, "low": None, "high": None})}
            break
    return {"meetings": [d.isoformat() for d in days], "last": last, "checked": now.isoformat()}


def _due(saved: dict, now: datetime) -> bool:
    """Whether a decision should be out that is not in `saved`."""
    known = saved["last"]["date"] if saved["last"] else ""
    out = now.date() if now.time() >= OUT else now.date() - timedelta(days=1)
    return known < max((d for d in saved["meetings"] if d <= out.isoformat()), default="")


def _saved(now: datetime) -> dict | None:
    """What the website said, asked again every few hours. If it fails, the last copy. None if there is none."""
    with _lock:
        if _kept:
            value, asked = _kept["value"], _kept["asked"]
            failed = value is None or value["checked"] != asked.isoformat()
            if timedelta(0) <= now - asked < (SOON if failed or _due(value, now) else RECHECK):
                return value
        try:
            value = feeds.with_copy(FEED, "fed", lambda: _fetch(now))
        except Exception:
            log.warning("The Fed's dates could not be loaded", exc_info=True)
            value = None
        _kept.update(value=value, asked=now)
        return value


def view(now: datetime | None = None) -> dict | None:
    """The next meeting and the last decision. None if nothing was ever loaded."""
    now = (now or datetime.now(market.NY)).astimezone(market.NY)
    saved = _saved(now)
    if saved is None:
        return None
    today, last = now.date().isoformat(), saved["last"]
    known = last["date"] if last else ""
    coming = next((d for d in saved["meetings"] if d >= today and d > known), None)
    before = max((d for d in saved["meetings"] if coming and d < coming), default=None)
    missed = max((d for d in saved["meetings"] if d < today), default="")
    return {
        "date": coming,
        # Each meeting confirms the date of the next one.
        "confirmed": before is not None and known >= before,
        "last": last,
        "missing": missed if missed > known else None,
        "calendar": CALENDAR,
        "checked": saved["checked"],
        "old": now - datetime.fromisoformat(saved["checked"]) > OLD,
    }
