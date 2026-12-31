"""In which annual reports a company used a phrase, asked from the SEC's own text search.

One request finds the reports with the phrase. Another one asks for words from the cover page of every annual report,
which shows the reports the search holds. Without that, a report the search lacks would look like one without the
phrase. A report is only read when the reader opens its year, and that answer goes before the search's.
"""

import datetime as dt
import html
import logging
import re
import time
import urllib.parse

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity
from .filed import filing_url, read_page
from .financials import financials
from .sentences import sentences

log = logging.getLogger(__name__)
FEED = "SEC: text search"
SEARCH = "https://efts.sec.gov/LATEST/search-index?"
ON_EVERY_COVER = "aggregate market value"
IN_EVERY_ACCOUNTS = "internal control over financial reporting"  # and so in exhibit 13, if there is one
YEARS = 10
LONGEST = 120  # characters of a phrase
PAGE, PAGES = 100, 5  # documents in one answer, and answers read at most
TRIES, WAIT = 7, 1.0  # it fails now and then, and works again a moment later
SAME_YEAR = 10  # days between two dates for the end of one year
MOST = 600  # characters of a sentence that are shown
# The search often misses words with an apostrophe, whichever kind is typed.
APOSTROPHE = re.compile(r"\S*\w['’‘`´]\w*\S*")
TOKEN = re.compile(r"[^\W_]+")
SIGNS = re.compile(r"[+$€£¥%#@]")  # "Disney+" is searched as "Disney"
BLOCK_END = re.compile(r"</(?:p|div|li|tr|td|h[1-6])>|<br\s*/?>", re.I)
FILE = re.compile(r"[\w.\-]+\.(?:html?|txt)", re.I)


class NotSearchable(ValueError):
    """The search cannot look for these words."""


def searched(phrase: str) -> str:
    """The part of a phrase that the search can find reliably."""
    phrase = " ".join(re.sub(r"[\"“”*\\]", " ", phrase).split())[:LONGEST]
    pieces = [p.strip(" ,;:.()") for p in APOSTROPHE.split(phrase)]
    best = max(pieces, key=len)
    words = TOKEN.findall(best)
    if len(pieces) > 1 and len(words) < 2:
        raise NotSearchable("The SEC's search misses words with an apostrophe. Try the words next to it.")
    if len("".join(words)) < 3:
        raise NotSearchable("Type a phrase of at least three letters or digits.")
    return best


def _ask(phrase: str, cik: int, start: int, today: dt.date) -> dict:
    from edgar.httprequests import get_once, inspect_response

    asked = {
        "q": f'"{phrase}"',
        "ciks": f"{cik:010d}",
        "forms": "10-K,10-KT",
        "dateRange": "custom",
        "startdt": f"{today.year - YEARS - 1}-01-01",
        "enddt": str(today),
        "from": start,
    }
    for left in reversed(range(TRIES)):
        try:
            answer = get_once(SEARCH + urllib.parse.urlencode(asked))
            inspect_response(answer)
            found = answer.json()
            # An answer from only a part of the search would look like a phrase that is not there.
            if found.get("timed_out") or (found.get("_shards") or {}).get("failed"):
                raise RuntimeError("only a part of the search answered")
            return found["hits"]
        except Exception as exc:
            if not left:
                feeds.failed(FEED, exc)
                log.warning("The SEC's search did not answer", exc_info=True)
                raise market.DataUnavailable("The SEC's search did not answer. Try again in a minute.") from exc
            time.sleep(WAIT)
    raise AssertionError


def _hits(phrase: str, cik: int) -> tuple[dict[str, dict], bool]:
    """The annual reports with the phrase, by number, and whether every answer was read."""
    today = dt.date.today()
    seen: set[str] = set()
    out: dict[str, dict] = {}
    for page in range(PAGES):
        found = _ask(phrase, cik, page * PAGE, today)
        for hit in found["hits"]:
            seen.add(hit["_id"])
            of = hit["_source"]
            kind, name = of.get("file_type") or "", hit["_id"].partition(":")[2]
            main = kind in ("10-K", "10-KT")
            # Some companies put most of the report into exhibit 13. Corrections and other exhibits do not count.
            if of.get("form") not in ("10-K", "10-KT") or not (main or kind.startswith("EX-13")):
                continue
            if not of.get("period_ending") or not FILE.fullmatch(name):
                continue
            report = out.setdefault(of["adsh"], {"period_end": of["period_ending"], "files": [], "main": None})
            report["filed"] = of.get("file_date") or ""
            report["files"].insert(0 if main else len(report["files"]), name)
            if main:
                report["main"] = name
        if len(seen) >= found["total"]["value"] or not found["hits"]:
            break
    feeds.worked(FEED)
    return out, len(seen) >= found["total"]["value"]


@ttl_cache(seconds=6 * 3600)
def _held(cik: int) -> dict[str, dict]:
    return _hits(ON_EVERY_COVER, cik)[0]


@ttl_cache(seconds=6 * 3600)
def _exhibits(cik: int) -> dict[str, list[str]]:
    """The exhibits that hold a part of a report itself."""
    with_accounts, _ = _hits(IN_EVERY_ACCOUNTS, cik)
    return {number: [n for n in r["files"] if n != r["main"]] for number, r in with_accounts.items()}


def _apart(a: str, b: str) -> int:
    return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def years(held: dict[str, dict], found: dict[str, dict], whole: bool, ends: list[str], cik: int) -> list[dict]:
    """One line for each annual report, the newest first. `there` is None when the search cannot tell."""
    out = [
        {
            "period_end": r["period_end"],
            "url": filing_url(cik, number),
            "accession": number,
            "there": True if number in found else False if whole and number in held else None,
        }
        for number, r in (held | found).items()
    ]
    if not out:
        return []
    first = min(r["period_end"] for r in out)
    # Years in the company's accounts for which the search has no report. Before the first one there may be none.
    out += [
        {"period_end": end, "url": None, "accession": None, "there": None}
        for end in ends
        if end > first and all(_apart(end, r["period_end"]) > SAME_YEAR for r in out)
    ]
    return sorted(out, key=lambda r: r["period_end"], reverse=True)[:YEARS]


def _company(symbol: str) -> int:
    if not sec_identity():
        raise market.DataUnavailable("Add your SEC contact in Settings to search reports.")
    import edgar

    edgar.set_identity(sec_identity())
    try:
        return int(edgar.Company(symbol).cik)
    except edgar.CompanyNotFoundError as exc:
        raise market.DataUnavailable(f"No company found for {symbol}.") from exc
    except Exception as exc:
        feeds.failed("SEC: filings", exc)
        raise market.DataUnavailable(f"The SEC's reports for {symbol} could not be loaded.") from exc


@ttl_cache(seconds=6 * 3600)
def _look(symbol: str, phrase: str) -> tuple[int, dict[str, dict], list[dict], str | None]:
    cik = _company(symbol)
    held = _held(cik)
    found, whole = _hits(phrase, cik)
    try:
        accounts = financials(symbol)
        ends, since = [y["period_end"] for y in accounts["annual"]], accounts.get("own_since")
    except Exception:
        log.warning("No accounts to compare the reports of %s with", symbol, exc_info=True)
        ends, since = [], None
    if since:  # the reports before are another company's, which had this number at the SEC
        held, found = ({n: r for n, r in reports.items() if r["filed"] >= since} for reports in (held, found))
    return cik, found, years(held, found, whole, ends, cik), since


def look(symbol: str, phrase: str) -> dict:
    asked = searched(phrase)
    _, _, reports, since = _look(symbol, asked)
    if not reports:
        raise market.DataUnavailable(f"The SEC's search holds no annual report of {symbol}.")
    typed = " ".join(re.sub(r"[\"“”]", " ", phrase).split()).strip(" ,;:.()")
    return {
        "symbol": symbol,
        "phrase": asked,
        "shorter": asked != typed,
        "signs": bool(SIGNS.search(asked)),
        "own_since": since,
        "reports": reports,
    }


def quoted(page: str, phrase: str) -> dict | None:
    """The first sentence with the phrase as [before, the phrase, after], and how often the phrase is in the page."""
    page = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", page)
    text = re.sub(r"[​‌﻿]", "", html.unescape(re.sub(r"<[^>]+>", "", BLOCK_END.sub("\0", page))))
    blocks = [b for b in (" ".join(b.split()) for b in text.split("\0")) if b]
    # The search ignores capitals, and every sign between two words counts as a space.
    words = re.compile(r"(?<![^\W_])" + r"[\W_]+".join(map(re.escape, TOKEN.findall(phrase))) + r"(?![^\W_])", re.I)
    # With its signs, if the report has it like that: "Disney+" and not every "Disney".
    exact = re.compile(r"(?<![^\W_])" + re.escape(phrase) + (r"(?![^\W_])" if phrase[-1].isalnum() else ""), re.I)
    if SIGNS.search(phrase) and any(exact.search(b) for b in blocks):
        words = exact
    count = sum(len(words.findall(b)) for b in blocks)
    if not count:  # it runs over the end of a line
        blocks = [" ".join(blocks)]
        count = len(words.findall(blocks[0]))
    # A full sentence says more than a heading or a line of the contents.
    said = [s for b in blocks if words.search(b) for s in sentences(b) if words.search(s)]
    if not said:
        said = [b for b in blocks if words.search(b)]
    if not said:
        return None
    long = [s for s in said if len(s.split()) > len(TOKEN.findall(phrase)) + 3 and not s.isupper()]
    best = next((s for s in long if s.rstrip('”"’) ').endswith((".", "!", "?"))), (long or said)[0])
    at = words.search(best)
    before, after = best[: at.start()], best[at.end() :]
    before = before.lstrip("•◦▪●■ ")
    room = max(MOST - len(at[0]), 0) // 2
    if len(before) > room:
        before = "… " + before[-room:].partition(" ")[2]
    if len(after) > room:
        after = after[:room].rpartition(" ")[0] + " …"
    return {"pieces": [before, at[0], after], "count": count}


@ttl_cache(seconds=6 * 3600)
def _sentence(symbol: str, phrase: str, accession: str) -> dict:
    cik, found, *_ = _look(symbol, phrase)
    held = _held(cik)
    if accession in found:
        files = found[accession]["files"]
    elif accession in held:
        # The search misses a word that the report's markup cuts in two, so the report itself is read.
        files = held[accession]["files"] + _exhibits(cik).get(accession, [])
    else:
        raise market.DataUnavailable("The SEC's search does not hold this report.")
    folder = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
    for name in files:
        try:
            page = read_page(folder + name)
        except Exception as exc:
            feeds.failed("SEC: filings", exc)
            raise market.DataUnavailable("The report could not be opened. Try again in a minute.") from exc
        if said := quoted(page, phrase):
            return {**said, "url": folder + name}
    return {"pieces": None, "count": 0, "url": folder + files[0]}


def sentence(symbol: str, phrase: str, accession: str) -> dict:
    return _sentence(symbol, searched(phrase), accession)
