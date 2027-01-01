"""The newest reports, read from their pages: what the SEC's data lacks, loans under own names, and debt by part."""

import json
import logging
from datetime import date

from . import bypart, feeds, reading
from .config import DATA
from .pagefacts import as_facts

log = logging.getLogger(__name__)
SAVED = DATA / "changes"  # beside what else is read from reports
VERSION = 6  # raise this when the reading changes, so saved results are worked out again
MOST = 4  # reports read for one company. More are never missing in a row
FORMS = ("10-K", "10-Q")


def read(filing) -> dict:
    """The figures of one report and the loans that its balance sheet names in the company's own way."""
    path = SAVED / f"figures{VERSION}_{filing.accession_no}.json"
    if path.exists():
        return json.loads(path.read_text())
    found = reading.figures(filing)
    if found["facts"]:
        SAVED.mkdir(exist_ok=True)
        feeds.keep(path, lambda to: to.write_text(json.dumps(found)))
    return found


def _reports(company) -> list:
    recent = company.get_filings(form=list(FORMS), amendments=False, trigger_full_load=False)
    return list(recent.head(MOST)) if recent else []


def missing(company, facts: list) -> list:
    """The figures of reports that were filed after the last one that the SEC's data has."""
    last = max((f.filing_date for f in facts if f.filing_date and (f.form_type or "").startswith(FORMS)), default=None)
    if not last:
        return []
    found = []
    try:
        for filing in _reports(company):
            filed = date.fromisoformat(str(filing.filing_date))
            if filed > last:
                found += as_facts(read(filing)["facts"], filing.form, filed, filing.accession_no)
    except Exception:  # what the data has is still worth showing, and gives its date
        log.warning("The newest reports of %s could not be read", company.cik, exc_info=True)
    return found


def debt_by_part(company, facts: list, year_end: date, spare: float | None) -> dict | None:
    """The debt of a company that gives it only for its parts, as Ford and GM do. None for every other company."""
    try:
        if not bypart.likely(facts, company.cik, year_end, company.sic):
            return None
        pages = []
        for filing in _reports(company):  # the newest first. Most have no parts, and then one report is enough
            if filing.form == "10-K" or not pages:
                parts = read(filing).get("parts")
                if not parts:
                    return None
                told = (filing.form, date.fromisoformat(str(filing.filing_date)), filing.accession_no)
                pages.insert(0, [p | {"facts": as_facts(p["facts"], *told)} for p in parts])
            if filing.form == "10-K":
                return bypart.together(pages, facts, company.cik, year_end, spare)
    except Exception:  # its debt in one figure is still worth showing
        log.warning("The debt of the parts of %s could not be read", company.cik, exc_info=True)
    return None


def own_loans(company, day: str) -> list[dict] | None:
    """The loans under own names in the quarterly report about this day. None if there is no such report."""
    for filing in _reports(company):
        ended = str(getattr(filing, "period_of_report", None) or "")[:10]
        # Some give the end of the month for a quarter that ended on the Sunday before.
        if filing.form == "10-Q" and ended and abs((date.fromisoformat(ended) - date.fromisoformat(day)).days) <= 10:
            return read(filing)["own_loans"]
    return None
