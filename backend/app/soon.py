"""Companies that asked to join the US stock market and are not on it yet. Facts, never a tip.

A company registers its shares with the SEC (S-1, or F-1 from abroad), and later with an exchange (8-A12B). The second
step is the sign that trading is near: of 50 companies that took it from July to November 2026, 43 sent their final
prospectus after it, half of them within 3 days. The first step alone says little. Of 23 companies that had taken it in
the month before October 15, 6 had sold shares by the end of December. So both are shown, and told apart.
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity
from .filed import plain
from .financials import filing_url
from .listings import FEED, REPORTS, SHELL, filings, industry, title

log = logging.getLogger(__name__)
FRESH = 60  # days since a company first asked in public. Nearly all that make it need less
NEAR = 45  # days since it registered with an exchange
VERSION = 1  # raise this when read() or _judge() changes, so that saved answers are worked out again
ASKED = ("S-1", "S-1/A", "F-1", "F-1/A")
DONE = ("424B1", "424B3", "424B4", "RW")  # the final prospectus, or the request was taken back
COMMODITY_FUND = "6221"
COVER = 400_000  # bytes of a document of up to 10 MB. The cover page is always in them

EXCHANGE = r"(?:Nasdaq|NYSE|New York Stock Exchange|Cboe)"
WILL_LIST = re.compile(
    r"(?:appl(?:y|ied|ication)|intend|expect(?:ed)?|approved|been cleared)\b[^.]{0,140}?\blist(?:ed|ing)?\b"
    rf"[^.]{{0,120}}?\b({EXCHANGE}\b[^.]{{0,140}})",
    re.I,
)
SYMBOL = re.compile(r"\bsymbols? ?[“\"'‘ ]*([A-Z]{1,5})\b(?! ?\])")
MONEY = r"(?:US)?\$ ?(\d+(?:\.\d+)?)"
PRICES = re.compile(rf"(?i)\bbetween {MONEY}(?: per [\w ]{{2,30}}?)? and {MONEY}")
FUND = re.compile(r"(?i)\b(?:ETF|the Trust is offering|sponsor of the Trust)\b")


def read(text: str) -> dict:
    """{exchange, symbol, low, high} from the cover page. No exchange means that it names none it wants to join."""
    front = text[:40_000]
    nothing = {"exchange": None, "symbol": None, "low": None, "high": None}
    wants = WILL_LIST.search(front)
    if not wants or FUND.search(front[:3_000]):
        return nothing
    where = wants[1]
    names = {"NYSE American": r"NYSE American|Exchange American", "Nasdaq": "Nasdaq", "Cboe": "Cboe"}
    exchange = next((name for name, words in names.items() if re.search(words, where, re.I)), "NYSE")
    symbol, prices = SYMBOL.search(front, wants.start(1), wants.end(1) + 60), PRICES.search(front)
    low, high = (float(prices[1]), float(prices[2])) if prices else (0.0, 0.0)
    said = 0 < low < high <= 3 * low
    return {"exchange": exchange, "symbol": symbol and symbol[1]} | {
        "low": low if said else None,
        "high": high if said else None,
    }


def candidates(table: pd.DataFrame, today: date) -> list[dict]:
    """Every company with a request that is still open, as far as the SEC's lists of two quarters tell."""
    table = table.assign(filing_date=table["filing_date"].astype(str)).sort_values(["filing_date", "accession_number"])
    asked = table[table["form"].isin(ASKED)].groupby("cik")
    first, last = asked.first(), asked.last()
    registered = table[table["form"] == "8-A12B"].groupby("cik")["filing_date"].max()
    done = table[table["form"].isin(DONE)].groupby("cik")["filing_date"].max()
    traded = set(table.loc[table["form"].isin(REPORTS), "cik"])
    fresh, near = ((today - timedelta(days=d)).isoformat() for d in (FRESH, NEAR))
    found = []
    for cik, row in last.iterrows():
        step = registered.get(cik)
        step = step if step and step >= near and step >= first["filing_date"][cik] else None
        if cik in traded or done.get(cik, "") >= (step or row["filing_date"]):
            continue
        if step or first["filing_date"][cik] >= fresh:
            found.append(
                {"cik": int(cik), "name": row["company"], "id": row["accession_number"]}
                | {"first": first["filing_date"][cik], "newest": row["filing_date"], "registered": step}
            )
    return found


def start_of(url: str, most: int = COVER) -> str:
    """The start of a document, without downloading the rest."""
    from edgar.httprequests import inspect_response, stream_with_retry

    body = b""
    for answer in stream_with_retry(url, bypass_cache=True):
        inspect_response(answer)
        for part in answer.iter_bytes(65_536):
            body += part
            if len(body) >= most:
                break
    return plain(body.decode(errors="replace"))


def _judge(c: dict) -> dict:
    """What a candidate is. Its own list of filings goes further back than the two quarters."""
    import edgar

    company = edgar.Company(c["cik"])
    out = {**c, "industry": industry(company.industry), "url": filing_url(c["cik"], c["id"]), "exchange": None}
    code = str(company.sic or "")
    if code in ("", SHELL, COMMODITY_FUND):
        return out | {"kind": "shell" if code == SHELL else "fund"}
    listed = list(company.get_filings(trigger_full_load=False))
    if any(f.form in REPORTS for f in listed):
        return out | {"kind": "traded"}
    out["first"] = min([str(f.filing_date) for f in listed if f.form in ASKED] + [c["first"]])
    page = next(f.primary_document for f in listed if f.accession_no == c["id"])
    return out | read(start_of(out["url"].rsplit("/", 1)[0] + "/" + page)) | {"kind": "company"}


def _fetch(known: dict) -> dict:
    import edgar

    edgar.set_identity(sec_identity())
    today = date.today()
    found = candidates(filings(today - timedelta(days=90), today), today)

    def look(c: dict) -> dict | None:
        if old := known.get(c["id"]):  # a filing never changes, but the next step can come after it
            return old | {"registered": c["registered"]}
        try:
            return _judge(c)
        except Exception:
            log.warning("The request of %s could not be read", c["name"], exc_info=True)
            return None

    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(look, found))
    if found and not any(answers):
        raise market.DataUnavailable("no request to join the market could be read")
    return {"version": VERSION, "all": [r for r in answers if r], "unread": sum(r is None for r in answers)}


@ttl_cache(6 * 3600)
def _companies() -> dict:
    path = feeds.SAVED / "soon.json"
    known = {}
    if path.exists():
        saved = json.loads(path.read_text())
        known = {c["id"]: c for c in saved["all"]} if saved["version"] == VERSION else {}
    return feeds.with_copy(FEED, "soon", lambda: _fetch(known))


def view() -> dict:
    """Those that registered with an exchange come first, then the newest requests."""
    if not sec_identity():
        raise market.DataUnavailable("New companies come from the SEC. Add your SEC contact in Settings to see them.")
    try:
        data = _companies()
    except Exception as exc:
        log.warning("Companies that will be listed did not load", exc_info=True)
        raise market.DataUnavailable("The SEC's list of new companies did not load. Try again in a minute.") from exc
    fresh, near = ((date.today() - timedelta(days=d)).isoformat() for d in (FRESH, NEAR))  # a saved copy can be older
    keys = ("industry", "exchange", "symbol", "low", "high", "first", "newest", "registered", "url")
    items, seen = [], set()
    for c in data["all"]:
        step = c["registered"] if c["registered"] and c["registered"] >= near else None
        if c["kind"] != "company" or not c["exchange"] or not (step or c["first"] >= fresh) or c["id"] in seen:
            continue
        seen.add(c["id"])  # a group's companies can share one filing
        items.append({k: c[k] for k in keys} | {"name": title(c["name"]), "registered": step})
    items.sort(key=lambda i: (i["registered"] or "", i["first"], i["newest"]), reverse=True)
    return {"items": items, "near": sum(bool(i["registered"]) for i in items), "days": FRESH, "unread": data["unread"]}
