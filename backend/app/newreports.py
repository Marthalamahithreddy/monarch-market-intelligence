"""Tells the user what moved in a new report of a company they follow or own, by rules of their own.

The comparison itself is that of What changed (changes.py) and of the debt years (due.py). Here it is only decided
whether a change is one the user wants to hear about. Off until the user turns it on.
"""

import logging
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta

from . import changes, events, market, watchlist
from .due import OF_FIVE
from .financials import financials

log = logging.getLogger(__name__)
KINDS = {"10-K": "annual report", "10-Q": "quarterly report"}
FIELDS = ("tell", "debt", "figures", "claims", "own")
USUAL = {"tell": False, "debt": 25, "figures": 25, "claims": True, "own": True}
WAIT = timedelta(days=1)  # the SEC publishes a report's figures as data a little later than the report
MOST = 3  # of each kind are quoted in a message. The page has them all.
NUMBERS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS report_rules (id INTEGER PRIMARY KEY CHECK (id = 1), tell INTEGER NOT NULL,
           debt REAL, figures REAL, claims INTEGER NOT NULL, own INTEGER NOT NULL)"""
    )
    con.execute("INSERT OR IGNORE INTO report_rules VALUES (1, ?, ?, ?, ?, ?)", [USUAL[k] for k in FIELDS])
    return con


def rules() -> dict:
    with closing(_connect()) as con, con:
        row = con.execute(f"SELECT {', '.join(FIELDS)} FROM report_rules").fetchone()
    found = dict(zip(FIELDS, row, strict=True))
    return found | {k: bool(found[k]) for k in ("tell", "claims", "own")}


def choose(new: dict) -> None:
    with closing(_connect()) as con, con:
        con.execute(f"UPDATE report_rules SET {', '.join(f'{k}=?' for k in FIELDS)}", [new[k] for k in FIELDS])


# --- What a report says, by the rules -------------------------------------------------------------


def _amount(value: float, currency: str) -> str:
    if not value:
        return "nothing"
    size, unit = next(((s, u) for s, u in ((1e9, " billion"), (1e6, " million")) if value >= s), (1, ""))
    shown = f"{value / size:,.2f}{unit}" if unit else f"{value:,.0f}"
    return f"${shown}" if currency == "USD" else f"{currency} {shown}"


def _year(until: str) -> str:
    day = date.fromisoformat(until)
    return str(day.year) if day.month == 12 else f"the year to {day:%b %Y}"


def _debt(of: dict | None, end: str | None, least: float) -> list[str] | None:
    """Years whose debt moved by at least so many percent. None if the figures of this report are not out yet."""
    table = of and of.get("by_year")
    if not of or not end:
        return []
    newest = (table or of["now"] or {}).get("date") or end
    if (date.fromisoformat(end) - date.fromisoformat(newest)).days > 7:
        return None
    if not table:
        return []
    known = [y for y in table["years"] if None not in (y["amount"], y.get("before"))]
    five = max(sum(y["amount"] or 0 for y in table["years"]), sum(y["before"] for y in known))
    out = []
    for y in known:
        now, before = y["amount"], y["before"]
        by = abs(now - before)
        # Twice as much of very little is no news.
        if by and by >= OF_FIVE * five and (not before or 100 * by / before >= least):
            was, new = (_amount(v, of["currency"]) for v in (before, now))
            out.append(f"Debt due in {_year(y['until'])}: {new}, after {was} in the report before.")
    return out


def _large(figure: dict, least: float) -> bool:
    """A due date that moved always counts, and so does a figure that was zero, which has no percentage."""
    return figure.get("pct") is None or abs(figure["pct"]) >= least


def _several(n: int, one: str, more: str) -> str:
    return f"{NUMBERS[n] if n < len(NUMBERS) else n} {one if n == 1 else more}."


def about(symbol: str, report: dict, debt_due: dict | None, wanted: dict) -> dict | None:
    """The message about one report, or None if nothing in it is what the user wants to hear about.

    The first line says it all, for the list in the app. `waits` says that the figures on debt are still to come.
    """
    yearly = report["now"]["form"] == "10-K"
    debt = _debt(debt_due, report["now"]["period_end"], wanted["debt"]) if yearly and wanted["debt"] else []
    moved = [f for s in report["sections"] for f in s.get("figures") or []]
    figures = [f for f in moved if wanted["figures"] and _large(f, wanted["figures"])]
    claims = (report.get("boasts") or []) if wanted["claims"] else []
    own = (report.get("measures") or []) if wanted["own"] else []
    if not (debt or figures or claims or own):
        return None
    first = list(debt or [])
    if figures:
        first.append(_several(len(figures), "figure in its text moved", "figures in its text moved"))
    if claims:
        first.append(_several(len(claims), "claim is gone", "claims are gone"))
    if own:
        first.append(_several(len(own), "own figure counts something else", "own figures count something else"))
    lines = [" ".join(first)]
    lines += [f'{f["now"]}, after {f["before"]}: "{f["sentence"]}"' for f in figures[:MOST]]
    lines += [f'No longer says: "{c["before"]}"' for c in claims[:MOST]]
    for m in own[:MOST]:
        parts = [("now also names", m["added"]), ("no longer names", m["gone"])]
        lines.append(f"{m['name']} {' and '.join(f'{said} {", ".join(names)}' for said, names in parts if names)}.")
    return {
        "title": f"{symbol}: what moved in its {KINDS[report['now']['form']]}",
        "text": "\n".join([*lines, report["now"]["url"]]),
        "waits": debt is None,
    }


def _debt_of(symbol: str) -> dict | None:
    try:
        return financials(symbol).get("debt_due")
    except Exception:
        log.warning("No figures on debt for %s", symbol, exc_info=True)
        return None  # the rest is still worth telling


def _read(symbol: str, url: str) -> dict | None:
    """The comparison of this very report. A saved answer can be from the hour before it came out."""
    for again in (False, True):
        if again:
            changes.changes.clear()
        report = next((r for r in changes.changes(symbol)["reports"] if r["now"]["url"] == url), None)
        if report:
            return report if report["before"] else None
    return None


def messages(symbols: set[str], since: str) -> list[dict]:
    """What the user wants to hear about reports that came out since then. Reads one company after the other."""
    wanted = rules()
    if not wanted["tell"]:
        return []
    out = []
    for symbol in sorted(symbols):
        try:
            newest = next((f for f in events.filings(symbol) if f["form"] in events.REPORTS), None)
            if not newest or newest["accepted"][:10] < since or not (report := _read(symbol, newest["url"])):
                continue
            found = about(symbol, report, _debt_of(symbol), wanted)
            late = datetime.now(market.NY) - datetime.fromisoformat(newest["accepted"]) >= WAIT
            if found and (late or not found["waits"]):
                said = {k: found[k] for k in ("title", "text")}
                out.append({"id": f"report {newest['id']}", "kind": "report", "symbol": symbol, **said})
        except market.DataUnavailable:
            continue  # a fund has no reports, and what went wrong is on the data status page
        except Exception:
            log.warning("The new report of %s could not be checked", symbol, exc_info=True)
    return out


def tried(symbol: str) -> dict:
    """What the rules would have said about the newest reports of a company."""
    wanted, out = rules(), []
    for report in changes.changes(symbol)["reports"]:
        if report["before"]:
            found = about(symbol, report, _debt_of(symbol), wanted)
            text = found and found["text"].split("\n", 1)[0]
            out.append({"form": report["now"]["form"], "filed": report["now"]["filed"], "text": text})
    return {"symbol": symbol, "reports": out}
