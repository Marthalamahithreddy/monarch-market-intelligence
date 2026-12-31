"""Companies that joined the US stock market in the last three months. Facts, never a tip.

A company that sells its first shares files a final prospectus (424B4 or 424B1) and registers with an exchange
(8-A12B). The two together find it. Companies that already published reports are left out, because they were
traded before. So are funds, and shell companies with no business, which exist only to buy one.
"""

import gzip
import io
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity
from .filed import page_of, plain
from .financials import filing_url

log = logging.getLogger(__name__)
FEED = "SEC: new companies"
PRICES = f"{market.YAHOO}: new companies' prices"
DAYS = 90
AHEAD = 60  # days by which a company can register with the exchange before its prospectus
VERSION = 1  # raise this when read() or _judge() changes, so that saved answers are worked out again
PROSPECTUS = ("424B4", "424B1")
REPORTS = ("10-K", "10-KT", "10-Q", "20-F", "40-F")
SHELL = "6770"  # the SEC's industry code for blank checks

MARKET = re.compile(r"(?i)\bno (?:established )?public (?:trading )?market|initial public offering")
FUND = re.compile(r"(?i)\bsales load\b|File No\.? 811-")
AMOUNT = r"(?:US)?\$ ?(\d[\d,]*(?:\.\d+)?)"
SAID = re.compile(rf"(?i)\binitial public offering price\b[^.$]{{0,90}}\b(?:is|of) {AMOUNT}")
TOTAL = re.compile(rf"(?i)\boffering price:? ?(?:\(\d\) ?)?{AMOUNT} {AMOUNT}")


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def read(text: str) -> dict:
    """{kind, price, raised} from a prospectus. The price is only given when the words and the table agree on it."""
    front = text[:25_000]
    if FUND.search(front):
        return {"kind": "fund", "price": None, "raised": None}
    if not MARKET.search(front):
        return {"kind": "other", "price": None, "raised": None}
    said, total = SAID.search(front), TOTAL.search(front)
    price = _number(said[1]) if said else None
    if total and price is None and re.search(r"(?i)initial public offering", front):
        price = _number(total[1])
    if total and price is not None and abs(_number(total[1]) - price) > 0.005:
        return {"kind": "company", "price": None, "raised": None}
    return {"kind": "company", "price": price or None, "raised": _number(total[2]) if total and price else None}


def industry(words: str | None) -> str | None:
    """ "Services-Prepackaged Software" is Prepackaged Software."""
    text = re.sub(r"^(?:Services|Retail|Wholesale)-", "", re.sub(r"\s*,?\s*\(.*?\)", "", words or "")).strip(" ,")
    return text or None


def candidates(table: pd.DataFrame, since: date) -> list[dict]:
    """The first prospectus of each company that also registered with an exchange, newest first."""
    table = table.assign(filing_date=table["filing_date"].astype(str))
    registered = table[table["form"] == "8-A12B"].groupby("cik")["filing_date"].min()
    first = table[table["form"].isin(PROSPECTUS)].sort_values(["filing_date", "accession_number"])
    first = first.drop_duplicates("cik")
    first = first[first["cik"].isin(registered.index) & (first["filing_date"] >= since.isoformat())]
    return [
        {"cik": int(r.cik), "name": r.company, "filed": r.filing_date, "id": r.accession_number}
        | {"registered": registered[r.cik]}
        for r in first.iloc[::-1].itertuples()
    ]


def read_index(packed: bytes, forms: tuple[str, ...]) -> pd.DataFrame:
    """The filings of these forms from the SEC's list of a whole quarter.

    The list has about 300,000 lines, so it is unpacked one line at a time and only the wanted ones are kept.
    """
    starts = tuple(f"{f} ".encode() for f in forms)
    rows = []
    with gzip.open(io.BytesIO(packed)) as lines:
        for line in lines:
            if line.startswith(starts):
                try:
                    text = line.decode()
                except UnicodeDecodeError:
                    text = line.decode("latin-1")
                # A company's name can hold wide gaps itself. The three columns after it cannot.
                form, *name, cik, day, path = re.split(" {2,}", text.strip())
                rows.append((form, " ".join(name), int(cik), day, path[-24:-4]))
    return pd.DataFrame(rows, columns=["form", "company", "cik", "filing_date", "accession_number"])


@ttl_cache(3600)
def _quarter(year: int, quarter: int) -> pd.DataFrame:
    import edgar
    from edgar.httprequests import get_with_retry, inspect_response

    forms = (*PROSPECTUS, "8-A12B", "424B3", "S-1", "S-1/A", "F-1", "F-1/A", "RW", *REPORTS)  # the rest is for soon.py
    try:
        answer = get_with_retry(f"https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{quarter}/form.gz")
        inspect_response(answer)
        found = read_index(answer.content, forms)
        if len(found):
            return found
    except Exception:
        log.warning("The SEC's list for %s Q%s could not be read directly", year, quarter, exc_info=True)
    # edgartools takes far more memory, but knows what to do when a quarter has just begun or its list is empty.
    filings = edgar.get_filings(year=year, quarter=quarter, form=list(forms))
    return filings.data.to_pandas() if filings is not None and len(filings) else read_index(gzip.compress(b""), forms)


def filings(since: date, until: date) -> pd.DataFrame:
    parts = [p for q in pd.period_range(since, until, freq="Q") if len(p := _quarter(q.year, q.quarter))]
    if not parts:
        raise market.DataUnavailable("the SEC's list of filings is empty")
    return pd.concat(parts)


def _judge(c: dict) -> dict:
    """What a candidate is. Reading the prospectus comes last, because it is the slow part."""
    import edgar

    company = edgar.Company(c["cik"])
    out = {**c, "symbol": next(iter(company.tickers or []), None), "industry": industry(company.industry)}
    out |= {"price": None, "raised": None, "url": filing_url(c["cik"], c["id"])}
    if str(company.sic or "") == SHELL:
        return out | {"kind": "shell"}
    if not company.sic:
        return out | {"kind": "fund"}
    listed = company.get_filings(trigger_full_load=False)
    before = min(c["registered"], c["filed"])
    if any(f.form in REPORTS and str(f.filing_date) < before for f in listed):
        return out | {"kind": "traded"}
    filing = next(f for f in listed if f.accession_no == c["id"])
    return out | read(plain(page_of(filing)))


def _fetch(known: dict) -> dict:
    import edgar

    edgar.set_identity(sec_identity())
    today = date.today()
    since = today - timedelta(days=DAYS)
    found = candidates(filings(since - timedelta(days=AHEAD), today), since)

    def look(c: dict) -> dict | None:
        old = known.get(c["id"])
        if old and old["symbol"]:  # a filing never changes, but a ticker can come later
            return old
        try:
            return _judge(c)
        except Exception:
            log.warning("The prospectus of %s could not be read", c["name"], exc_info=True)
            return None

    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(look, found))
    if found and not any(answers):
        raise market.DataUnavailable("no prospectus could be read")
    return {
        "version": VERSION,
        "since": since.isoformat(),
        "all": [r for r in answers if r],
        "unread": [c["name"] for c, r in zip(found, answers, strict=True) if r is None],
    }


@ttl_cache(6 * 3600)
def _companies() -> dict:
    path = feeds.SAVED / "listings.json"
    known = {}
    if path.exists():
        saved = json.loads(path.read_text())
        known = {c["id"]: c for c in saved["all"]} if saved["version"] == VERSION else {}
    return feeds.with_copy(FEED, "listings", lambda: _fetch(known))


def follow(prices: pd.DataFrame, symbol: str, first_price: float | None, filed: str) -> dict:
    """The first trading day, the price now, and the change since the first price, whatever splits came between."""
    nothing = {"started": None, "now": None, "change": None}
    if symbol not in prices["Close"]:
        return nothing
    close = prices["Close"][symbol].dropna()
    if close.empty:
        return nothing
    start = close.index[0].date()
    # A price from long before the prospectus belongs to something else that used the ticker.
    if not -7 <= (start - date.fromisoformat(filed)).days <= 30:
        return nothing
    now, change = float(close.iloc[-1]), None
    if first_price:
        splits = prices["Stock Splits"][symbol] if "Stock Splits" in prices else pd.Series(dtype=float)
        change = 100 * (now * float(splits[splits > 0].prod()) / first_price - 1)
    return {"started": start.isoformat(), "now": now, "change": change}


@ttl_cache(15 * 60)
def _prices(symbols: tuple[str, ...]) -> pd.DataFrame | None:
    if not symbols:
        return None
    try:
        found = yf.download(
            list(symbols), period="6mo", auto_adjust=False, actions=True, progress=False, threads=4, group_by="column"
        )
        if found.empty or found["Close"].isna().all(axis=None):
            raise market.DataUnavailable("no prices for new companies")
    except Exception as exc:
        feeds.failed(PRICES, exc)
        log.warning("Prices of new companies did not load", exc_info=True)
        return None
    feeds.worked(PRICES)
    return found


def title(name: str) -> str:
    """The SEC writes many names in capitals only."""
    return name.title() if name.isupper() else name


def joined(c: dict, started: str | None) -> str:
    """Trading begins just before or on the day the prospectus is filed. Without a sale of shares it can be later."""
    if not started:
        return c["filed"]
    return min(started, c["filed"]) if c["price"] else started


def _names() -> dict[str, str]:
    try:
        return market.tickers().set_index("symbol")["name"].to_dict()
    except Exception:
        return {}


def view() -> dict:
    if not sec_identity():
        raise market.DataUnavailable("New companies come from the SEC. Add your SEC contact in Settings to see them.")
    try:
        data = _companies()
    except Exception as exc:
        log.warning("New companies did not load", exc_info=True)
        raise market.DataUnavailable("The SEC's list of new companies did not load. Try again in a minute.") from exc
    oldest = (date.today() - timedelta(days=DAYS)).isoformat()  # a saved copy can be older
    recent = [c for c in data["all"] if c["filed"] >= oldest]
    shown = [c for c in recent if c["kind"] == "company" and c["symbol"]]
    prices, names = _prices(tuple(c["symbol"] for c in shown)), _names()
    none = {"started": None, "now": None, "change": None}
    items = []
    for c in shown:
        since = none if prices is None else follow(prices, c["symbol"], c["price"], c["filed"])
        name = names.get(c["symbol"]) or title(c["name"])
        item = {k: c[k] for k in ("symbol", "industry", "price", "raised", "url")}
        item |= {"name": name, "joined": joined(c, since["started"]), "now": since["now"], "change": since["change"]}
        items.append(item)
    return {
        "items": sorted(items, key=lambda i: i["joined"], reverse=True),
        "shells": sum(c["kind"] == "shell" for c in recent),
        "unread": data["unread"],
        "days": DAYS,
        "priced": prices is not None,
    }
