"""Where a company's sales come from: the split in its newest annual report, checked against its yearly sales."""

import json
import logging
from datetime import date

from . import feeds, market, reading
from .cache import ttl_cache
from .changes import _latest
from .config import DATA, sec_identity
from .financials import filing_url, financials

log = logging.getLogger(__name__)
SAVED = DATA / "changes"  # beside what else is read from reports
VERSION = 2  # raise this when the reading changes, so saved results are worked out again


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
    return {"symbol": symbol, "report": found}
