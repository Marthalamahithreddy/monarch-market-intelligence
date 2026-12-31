"""Takes out of long reports the few sections that "What changed" compares.

An opened report can need 300 MB, and Python keeps most of that for itself afterwards. So a small helper program
opens it, sends back the text and ends. That gives the computer all of the memory back before the next one.
"""

import copy
import json
import logging
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import boasts, breakdown, footnotes, loans, pagefacts
from .config import sec_identity
from .filed import joined, with_accounts

log = logging.getLogger(__name__)
RISKS, LEGAL, DEBT = "Risk factors", "Legal proceedings", "Debt"
POLICIES, RESULTS = "Accounting policies", "Management's discussion"
PARTS = (RISKS, LEGAL, DEBT, POLICIES, RESULTS)  # in the order they are shown
BUSINESS = "business"  # how the company describes itself. Only its claims are compared
PRAISE = "praise"  # every sentence of the whole report with praise in it
SECTIONS = {
    "10-K": {"Item 1": BUSINESS, "Item 1A": RISKS, "Item 3": LEGAL, "Item 7": RESULTS},
    "10-Q": {"Part II, Item 1A": RISKS, "Part II, Item 1": LEGAL, "Part I, Item 2": RESULTS},
}
LIVES = "lives"  # how long things are used, by kind, beside the texts
CUSTOMERS = "customers"  # the share of sales of the biggest ones
POINTS_TO = re.compile(r"\b[Nn]otes?\s(\d{1,2}(?=[A-Za-z]?\b)|[A-Z]\b)")  # Note 12, Note 12A or Note A
LEGAL_NOTE = re.compile(r"litigat|contingenc|legal", re.I)
NEEDED = ("cik", "company", "form", "filing_date", "accession_no")  # what the helper is told about a filing
LONGEST = 180  # seconds for one report


def _section(report, key: str) -> str | None:
    try:
        return report[key]
    except (KeyError, AttributeError):  # edgartools' SectionNotFoundError is a KeyError
        return None


def _sections(filing) -> dict:
    """The sections of one report. It is opened once for all of them, on a copy that goes away with it."""
    filing = copy.copy(filing)
    main, exhibit = with_accounts(filing)
    page = joined(main, exhibit)
    filing.html = lambda: main
    report = filing.obj()
    found = {name: _section(report, key) for key, name in SECTIONS[filing.form].items()}
    if exhibit:
        found[RESULTS] = footnotes.discussion(exhibit) or found[RESULTS]
    try:
        notes = footnotes.read(page)
    except Exception:  # the other sections are still worth reading
        log.warning("The footnotes of %s could not be read", filing.accession_no, exc_info=True)
        notes = {}
    return found | {
        PRAISE: boasts.everywhere(page) if filing.form == "10-K" else [],
        DEBT: notes.get("debt"),
        POLICIES: notes.get("policies"),
        LIVES: notes.get("lives") or {},
        CUSTOMERS: notes.get("customers"),
    }


def _notes(filing) -> list:
    """The notes to the accounts. For a large report, only the files they are in are downloaded."""
    from edgar.xbrl.notes import Notes

    data = copy.copy(filing).xbrl()
    return Notes.from_xbrl(data, filing_summary=getattr(data, "_filing_summary", None)) if data else []


def _legal_note(filing, number: str) -> str | None:
    """The note to the accounts that covers legal matters.

    The title must be about legal matters, because the numbers cannot be relied on: Microsoft's
    Note 14 is the seventeenth note in its data.
    """
    try:
        notes = [n for n in _notes(filing) if LEGAL_NOTE.search(n.title or "")]
        texts = [(str(n.number) == number, n.text or "") for n in notes]
    except Exception:
        log.warning("Notes unavailable for %s", filing.accession_no, exc_info=True)
        return None
    named = re.compile(rf"\s*note\s+{number}\b", re.I)
    found = [t for same, t in texts if named.match(t)] or [t for same, t in texts if same]
    found = found or ([texts[0][1]] if len(texts) == 1 else [])
    return found[0] if found else None


def _sales_parts(filing, sales: str) -> dict:
    page = joined(*with_accounts(filing))
    try:
        said = loans.done(footnotes.read(page)["debt"])
    except Exception:  # the split is still worth showing
        log.warning("The debt footnote of %s could not be read", filing.accession_no, exc_info=True)
        said = None
    return breakdown.from_page(page, json.loads(sales)) | {"loans": said}


def sales_parts(filing, sales: dict[str, float]) -> dict:
    """How the report splits its sales, and what it says was done about loans, because both need only its page.

    `sales` are the known yearly ones, by the last day of the year.
    """
    return _apart("parts", filing, json.dumps(sales))


def _figures(filing) -> dict:
    return pagefacts.read(joined(*with_accounts(filing)))


def figures(filing) -> dict:
    """Every marked figure of a report about the whole company, and its loans under names of its own."""
    return _apart("figures", filing)


def read(filings: list) -> tuple[list[dict], bool]:
    """The sections of each report, and whether the legal ones came from the notes to the accounts.

    Many legal sections only point to a note. If the first report's does, every report's note is
    read, so that a note is never compared with a different kind of text.
    """
    texts = [_apart("sections", f) for f in filings]
    legal = texts[0][LEGAL] or ""
    if points_to := POINTS_TO.search(legal):
        note = _apart("note", filings[0], points_to[1])
        if note and len(note) > 3 * len(legal):
            notes = [note, *[_apart("note", f, points_to[1]) for f in filings[1:]]]
            return [{**t, LEGAL: n} for t, n in zip(texts, notes, strict=True)], True
    return texts, False


JOBS = {"sections": _sections, "note": _legal_note, "parts": _sales_parts, "figures": _figures}


def _apart(job: str, filing, *rest: str):
    """Have the helper do one job on one report. If it cannot, MMI does the job itself."""
    asked = {k: str(getattr(filing, k)) for k in NEEDED}
    asked["primary_document"] = getattr(filing, "primary_document", None)
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        with tempfile.TemporaryDirectory() as folder:
            paper = Path(folder) / "report.json"
            paper.write_text(json.dumps(asked), encoding="utf-8")
            subprocess.run(
                [sys.executable, "-m", "app.reading", str(paper), job, *rest],
                cwd=Path(__file__).resolve().parent.parent,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                timeout=LONGEST,
                check=True,
                **quiet,
            )
            return json.loads(paper.read_text(encoding="utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError):
        log.warning("The helper could not read %s, so MMI reads it itself", filing.accession_no, exc_info=True)
        return JOBS[job](filing, *rest)


def _helper(paper: Path, job: str, *rest: str) -> None:
    import edgar

    edgar.set_identity(sec_identity())
    asked = json.loads(paper.read_text(encoding="utf-8"))
    page = asked.pop("primary_document")
    filing = edgar.Filing(**{**asked, "cik": int(asked["cik"])})
    filing.primary_document = page
    paper.write_text(json.dumps(JOBS[job](filing, *rest)), encoding="utf-8")


if __name__ == "__main__":
    _helper(Path(sys.argv[1]), *sys.argv[2:])
