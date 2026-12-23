"""Five serious events that companies must disclose, each with its filing. Facts only, never a score.

restated  past results can no longer be relied on
late      a report will be late
listing   a problem with the stock exchange
auditor   the auditor resigned
concern   the auditor doubts that the company can stay in business
"""

import logging
from datetime import date, timedelta

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity
from .filed import FORMS, LISTING, filing_url, items_of, understand

log = logging.getLogger(__name__)
FEED = "SEC: filings"
YEARS = 3
REPEAT = 120  # days in which a correction, or a filing that recalls the event, is not a new sign
# A late notice does not reliably name its period, so the report is recognised by when its period ended.
# A quarterly report is due about 40 days after the period and an annual one 60 to 90.
DUE = {"10-Q": (30, 62), "10-K": (50, 115)}


def _day(filing) -> date:
    return date.fromisoformat(str(filing.filing_date))


def _arrived(notice, reports: list, cik: int) -> dict | None:
    """The report that a late notice was about, once it is filed."""
    form = notice.form.removeprefix("NT ")
    low, high = DUE[form]
    for r in reports:
        if r.form != form:
            continue
        try:
            ended = date.fromisoformat(str(r.report_date))
        except ValueError:
            continue
        if low <= (_day(notice) - ended).days <= high:
            return {"text": "The report was filed", "date": str(r.filing_date), "url": filing_url(cik, r.accession_no)}
    return None


def _found(filing) -> list[tuple[str, str, str | None, bool]]:
    """(kind, title, the company's words, good news) for each sign in one filing."""
    codes = items_of(filing)
    if not (codes & {"3.01", "4.01", "4.02"} or filing.form.startswith("NT ")):
        return []
    read = understand(filing) or {"listing": "unclear", "auditor": "unclear", "words": {}}
    words, out = read["words"], []
    if "4.02" in codes:
        out.append(("restated", "Said past results can no longer be relied on", words.get("restated"), False))
    if "3.01" in codes and read["listing"] in ("problem", "fixed", "unclear"):
        title = LISTING[read["listing"]] if read["listing"] != "unclear" else "Stock exchange notice: read the filing"
        out.append(("listing", title, words.get("listing"), read["listing"] == "fixed"))
    if "4.01" in codes and read["auditor"] in ("resigned", "unclear"):
        title = "Its auditor resigned" if read["auditor"] == "resigned" else "Auditor notice: read the filing"
        out.append(("auditor", title, words.get("auditor"), False))
    if filing.form.startswith("NT "):
        out.append(("late", FORMS[filing.form], words.get("late"), False))
    return out


def collect(filings: list, cik: int) -> tuple[list[dict], bool]:
    """Every sign, newest first, and whether the latest annual report could be read."""
    ordered = sorted(filings, key=lambda f: (_day(f), f.accession_no))
    out: list[dict] = []

    def add(f, kind, title, words, good=False, settled=None):
        out.append(
            {
                "id": f"sign {f.accession_no} {kind}",
                "filing": f.accession_no,
                "kind": kind,
                "title": title,
                "words": words,
                "filed": str(f.filing_date),
                "good": good,
                "settled": settled,
                "url": filing_url(cik, f.accession_no),
            }
        )

    for f in ordered:
        for kind, title, words, good in _found(f):
            recalled = f.form.endswith("/A") or (kind == "auditor" and "reviously" in (words or ""))
            near = [s for s in out if s["kind"] == kind and (_day(f) - date.fromisoformat(s["filed"])).days <= REPEAT]
            if not (recalled and near):
                add(f, kind, title, words, good, _arrived(f, ordered, cik) if kind == "late" else None)

    annual = [f for f in ordered if f.form == "10-K"][-2:]
    reads = [understand(f) for f in annual]
    doubts = [bool(r and r["words"].get("concern")) for r in reads]
    for i, (f, r) in enumerate(zip(annual, reads, strict=True)):
        if not doubts[i]:
            continue
        settled = None
        if i + 1 < len(annual) and reads[i + 1] and not doubts[i + 1]:
            later = annual[i + 1]
            settled = {
                "text": "The auditor's report a year later no longer says this",
                "date": str(later.filing_date),
                "url": filing_url(cik, later.accession_no),
            }
        add(
            f,
            "concern",
            "Its auditor has substantial doubt that it can stay in business",
            r["words"]["concern"],
            settled=settled,
        )
    out.sort(key=lambda s: s["filed"], reverse=True)
    return out, not annual or reads[-1] is not None


@ttl_cache(5 * 60)
def signs(symbol: str) -> dict:
    """`covered` is False for funds and for foreign companies, which file other forms. It never means "no signs"."""
    if not sec_identity():
        raise market.DataUnavailable("Warning signs come from the SEC. Add your SEC contact in Settings to see them.")
    import edgar

    edgar.set_identity(sec_identity())
    nothing = {"covered": False, "year": None, "since": None, "signs": [], "complete": True}
    try:
        company = edgar.Company(symbol)
        # Without older pages the SEC's list still holds at least a full year, and usually many.
        listed = company.get_filings(form=["8-K", "8-K/A", *FORMS], trigger_full_load=False)
        everything = company.get_filings(trigger_full_load=False)
        if not listed or not any(f.form in ("10-K", "10-Q") for f in listed):
            return nothing
        first = date.fromisoformat(str(min(everything.data["filing_date"].to_pylist())))
        since = max(first, date.today() - timedelta(days=365 * YEARS))
        found, complete = collect([f for f in listed if _day(f) >= since], company.cik)
    except edgar.CompanyNotFoundError:
        return nothing
    except Exception as exc:
        feeds.failed(FEED, exc)
        log.warning("Warning signs unavailable for %s", symbol, exc_info=True)
        raise market.DataUnavailable("The SEC's filings did not load, so warning signs could not be checked.") from exc
    feeds.worked(FEED)
    year = (date.today() - timedelta(days=365)).isoformat()
    return {"covered": True, "year": year, "since": since.isoformat(), "signs": found, "complete": complete}


def since(symbol: str, day: str) -> list[dict]:
    return [s for s in signs(symbol)["signs"] if s["filed"] >= day]
