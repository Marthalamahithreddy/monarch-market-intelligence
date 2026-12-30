"""What the page of a company's newest annual report adds to its figures.

Where the sales come from, checked against the yearly sales, and why another amount of debt is due in some year than the
report before said.
"""

import json
import logging
from datetime import date

from . import feeds, loans, market, reading
from .cache import ttl_cache
from .changes import _latest
from .config import DATA, sec_identity
from .financials import filing_url, financials

log = logging.getLogger(__name__)
SAVED = DATA / "changes"  # beside what else is read from reports
VERSION = 3  # raise this when the reading changes, so saved results are worked out again


def _newest(company):
    recent = company.get_filings(form="10-K", amendments=False, trigger_full_load=False)
    found = list(recent.head(1)) if recent else []
    return next(iter(found or _latest(company, "10-K")), None)


def _sales(symbol: str) -> dict[str, float]:
    """The sales of each year, by its last day."""
    return {y["period_end"]: y["revenue"] for y in financials(symbol)["annual"] if y["revenue"]}


def _read(filing, symbol: str) -> dict:
    path = SAVED / f"parts{VERSION}_{filing.accession_no}.json"
    if path.exists():
        return json.loads(path.read_text())
    sales = _sales(symbol)
    result = reading.sales_parts(filing, sales)
    result["url"] = filing_url(filing.cik, filing.accession_no)
    # Its figures reach the SEC's data a little after the report. Look again until there is something to check against.
    ended = date.fromisoformat(result["until"]) if result.get("until") else None
    result["checked"] = bool(ended and any(abs((date.fromisoformat(d) - ended).days) <= 10 for d in sales))
    if result["checked"]:
        SAVED.mkdir(exist_ok=True)
        path.write_text(json.dumps(result))
    return result


def debt_moves(said: list[str] | None, table: dict | None) -> list[dict] | None:
    """For each year whose debt moved a lot, the report's own sentences about it, if any. None without such years."""
    if not table or not table["before"]:
        return None
    start = date.fromisoformat(table["before"]["date"])
    return [
        {
            "until": y["until"],
            "said": loans.explain(said or [], date.fromisoformat(y["until"]), y["amount"] > y["before"], start),
        }
        for y in table["years"]
        if y.get("moved")
    ] or None


def _with_debt(found: dict, symbol: str) -> dict:
    """The sentences belong to one report. If the figures are from another year, they are left out."""
    table = (financials(symbol).get("debt_due") or {}).get("by_year")
    same = (
        table
        and found.get("until")
        and abs((date.fromisoformat(table["date"]) - date.fromisoformat(found["until"])).days) <= 10
    )
    return {k: v for k, v in found.items() if k != "loans"} | {
        "debt": debt_moves(found.get("loans"), table) if same else None
    }


@ttl_cache(3600)
def parts(symbol: str) -> dict:
    if not sec_identity():
        raise market.DataUnavailable("Add your SEC contact in Settings to see where the sales come from.")
    import edgar

    edgar.set_identity(sec_identity())
    try:
        filing = _newest(edgar.Company(symbol))
        found = _read(filing, symbol) if filing else None
    except edgar.CompanyNotFoundError as exc:
        raise market.DataUnavailable(f"No company found for {symbol}.") from exc
    except Exception as exc:
        feeds.failed("SEC: filings", exc)
        log.warning("The annual report of %s is unavailable", symbol, exc_info=True)
        raise market.DataUnavailable(f"The annual report of {symbol} could not be loaded.") from exc
    return {"symbol": symbol, "report": found and _with_debt(found, symbol)}
