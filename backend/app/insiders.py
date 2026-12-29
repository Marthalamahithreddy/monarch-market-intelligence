"""When a company's own executives and directors buy its shares, from the Form 4 filings they must send the SEC.

Most of these filings are routine: share awards, tax withholding, gifts, sales planned months ahead. Purchases (code P)
come first. Sales that were not planned in advance are listed apart, because people sell for many ordinary reasons.
"""

import json
import logging
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta

import pandas as pd

from . import feeds, market, portfolio
from .cache import ttl_cache
from .config import DATA, sec_identity
from .financials import filing_url

log = logging.getLogger(__name__)
DB = DATA / "insiders.db"
FEED = "SEC: insider trades"
VERSION = 1  # raise this when parse() changes, so saved filings are read again
YEAR = 365
LOOK_BACK = 3  # years, when the user asks for more
LARGE = 100_000  # dollars. One purchase of this size is worth an alert by itself
SEVERAL, TOGETHER = 3, 30  # so is the third insider to buy within 30 days
WAITS = (2, 5)  # seconds before each new try: now and then the SEC cannot send one of many filings for a moment
FEW = 3  # so many may stay missing, and the page says how many. With more, something else is wrong
SMALL = 10_000  # smaller purchases are often automatic, so they do not count towards that

ENTITY = re.compile(
    r"\b(?:llc|l\.?l\.?c|lp|l\.p|llp|inc|corp|ltd|trust|fund|funds|partners|capital|holdings|group|co)\b", re.I
)
SUFFIX = re.compile(r"(?:jr|sr|ii|iii|iv|md|phd)\.?", re.I)
PARTICLE = {"van", "von", "der", "den", "de", "la", "del", "di", "da", "le", "st", "st.", "ter"}
OTHER_SECURITY = re.compile(r"preferred|preference|\bnotes?\b|debenture|\bbonds?\b|warrant", re.I)
FOR_TAX = re.compile(r"withholding|(?:cover|satisfy|pay)\b.{0,60}\btax", re.I)


def person(name: str) -> str:
    """The SEC lists people surname first, often in capitals: "COOK TIMOTHY D" is Timothy D Cook."""
    if ENTITY.search(name):
        return name
    parts = name.replace(",", " ").split()
    suffix = [p for p in parts[1:] if SUFFIX.fullmatch(p)]
    parts = [p for i, p in enumerate(parts) if i == 0 or not SUFFIX.fullmatch(p)]
    first = 1
    while first < len(parts) - 1 and parts[first - 1].lower() in PARTICLE:
        first += 1
    ordered = " ".join(parts[first:] + parts[:first])
    if name.isupper():
        ordered = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), ordered.title())
    return " ".join([ordered, *(s if s.upper().startswith("I") else s.capitalize() for s in suffix)])


def _role(owner: ET.Element, remarks: str) -> str:
    title = _text(owner, "reportingOwnerRelationship/officerTitle")
    if re.search(r"see remarks?", title, re.I):
        title = remarks
    if not title or len(title) > 80:
        officer = _yes(owner, "reportingOwnerRelationship/isOfficer")
        return "Executive" if officer else "Director"
    if title.isupper() and len(title) > 5:
        title = re.sub(r"\b(?:Ceo|Cfo|Coo|Cto|Evp|Svp|Vp)\b", lambda m: m[0].upper(), title.title())
    return title


def _text(element: ET.Element, path: str) -> str:
    return (element.findtext(path) or "").strip()


def _yes(element: ET.Element, path: str) -> bool:
    return _text(element, path).lower() in {"1", "true"}


def _number(element: ET.Element, path: str) -> float | None:
    try:
        return float(_text(element, path).replace(",", "").lstrip("$"))
    except ValueError:
        return None


def parse(xml: str) -> dict:
    """One filing's trades in ordinary shares, and which executive or director made them."""
    root = ET.fromstring(xml.strip())
    remarks = _text(root, "remarks")
    insiders = [
        o
        for o in root.iterfind("reportingOwner")
        if _yes(o, "reportingOwnerRelationship/isDirector") or _yes(o, "reportingOwnerRelationship/isOfficer")
    ]
    # A person and their fund or trust often report the same trade together. Name the person.
    insiders.sort(key=lambda o: bool(ENTITY.search(_text(o, "reportingOwnerId/rptOwnerName"))))
    owner = None
    if insiders:
        who = insiders[0]
        owner = {
            "cik": _text(who, "reportingOwnerId/rptOwnerCik").lstrip("0"),
            "name": person(_text(who, "reportingOwnerId/rptOwnerName")),
            "role": _role(who, remarks),
        }
    notes = {f.get("id"): "".join(f.itertext()) for f in root.iterfind("footnotes/footnote")}
    trades = []
    for t in root.iterfind("nonDerivativeTable/nonDerivativeTransaction"):
        if OTHER_SECURITY.search(_text(t, "securityTitle/value")):
            continue
        noted = " ".join(notes.get(n.get("id"), "") for n in t.iter("footnoteId"))
        trades.append(
            {
                "code": _text(t, "transactionCoding/transactionCode"),
                "day": _text(t, "transactionDate/value")[:10],
                "shares": _number(t, "transactionAmounts/transactionShares/value"),
                "price": _number(t, "transactionAmounts/transactionPricePerShare/value"),
                "after": _number(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"),
                "for_tax": bool(FOR_TAX.search(noted)),
            }
        )
    return {
        "company": int(_text(root, "issuer/issuerCik") or 0),
        "owner": owner,
        "planned": _yes(root, "aff10b5One"),  # arranged in advance under rule 10b5-1
        "trades": trades,
    }


def _parsed(filing) -> dict | None:
    """A filing never changes, so each one is only downloaded once. None if it cannot be read."""
    key = (filing.accession_no, VERSION)
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS filings (id TEXT, version INT, data TEXT, PRIMARY KEY (id, version))")
        row = con.execute("SELECT data FROM filings WHERE id=? AND version=?", key).fetchone()
    if row:
        return json.loads(row[0])
    xml = filing.xml()
    try:
        data = parse(xml) if xml else None
    except ET.ParseError:
        log.warning("Could not read %s", filing.accession_no)
        return None
    if data:
        with closing(sqlite3.connect(DB, timeout=10)) as con, con:
            con.execute("INSERT OR REPLACE INTO filings VALUES (?, ?, ?)", (*key, json.dumps(data)))
    return data


def _read_all(filings: list) -> list[dict | None]:
    """All filings, in the same order. One that does not come must not hide the others."""
    failed = []

    def one(filing) -> dict | None:
        for wait in (*WAITS, None):
            if len(failed) > FEW:
                return None
            try:
                return _parsed(filing)
            except Exception as exc:
                if wait is None:
                    log.warning("Could not get %s", filing.accession_no, exc_info=True)
                    failed.append(exc)
                else:
                    time.sleep(wait)
        return None

    with ThreadPoolExecutor(4) as pool:
        out = list(pool.map(one, filings))
    if failed and len(failed) > min(FEW, len(filings) - 1):
        raise failed[0]
    return out


def _download(symbol: str, days: int) -> tuple[list[dict], int]:
    """Filings by the company's executives and directors, oldest first, and how many could not be read."""
    import edgar

    edgar.set_identity(sec_identity())
    try:
        company = edgar.Company(symbol)
    except edgar.CompanyNotFoundError:
        return [], 0
    since = date.today() - timedelta(days=days)
    # The SEC's first list has at least a year of filings. The rest takes a bank with thousands of them half a minute.
    listed = company.get_filings(form=["4", "4/A"], trigger_full_load=days > YEAR) or []
    recent = [f for f in listed if date.fromisoformat(str(f.filing_date)) >= since]
    recent.sort(key=lambda f: (str(f.filing_date), f.accession_no))
    parsed = _read_all(recent)
    out = [
        {
            **data,
            "id": f.accession_no,
            "filed": str(f.filing_date),
            "amends": f.form == "4/A",
            "url": filing_url(company.cik, f.accession_no),
        }
        for f, data in zip(recent, parsed, strict=True)
        # The list also holds trades this company itself made in other companies' shares.
        if data and data["owner"] and data["company"] == company.cik
    ]
    return out, parsed.count(None)


def without_repeats(filings: list[dict]) -> list[dict]:
    """Drop trades that a later correction replaced, and trades that two filings both report."""
    out: list[dict] = []
    seen: dict[tuple, str] = {}
    for f in filings:
        if f["amends"]:
            for old in out:
                if old["owner"]["cik"] == f["owner"]["cik"]:
                    # A correction changes one thing, so two of these three still match.
                    old["trades"] = [
                        t
                        for t in old["trades"]
                        if not any(sum(t[k] == n[k] for k in ("day", "shares", "price")) >= 2 for n in f["trades"])
                    ]
        kept = []
        for t in f["trades"]:
            key = (t["day"], t["shares"], t["price"], t["after"])
            # The same trade leaving the same balance: a fund and its partner each reported it.
            if f["amends"] or t["after"] is None or seen.setdefault(key, f["id"]) == f["id"]:
                kept.append(t)
        out.append({**f, "trades": kept})
    return out


def believable(trade: dict, history: dict | None) -> bool:
    """Whether the price is near the market's that day. It catches typing mistakes and other share classes."""
    if history is None:
        return True
    day = pd.Timestamp(trade["day"])
    low, high = history["low"][:day], history["high"][:day]
    return low.empty or 0.5 * low.iloc[-1] <= trade["price"] <= 1.5 * high.iloc[-1]


def collect(filings: list[dict], history: dict | None, since: str) -> dict:
    """Purchases and sales, one entry each per filing, newest first. Shares and prices are in today's shares."""
    buys, sales, left_out = [], [], 0
    for f in without_repeats(filings):
        lots = {"P": [], "S": []}
        for t in f["trades"]:
            selling = t["code"] == "S" and not f["planned"] and not t["for_tax"]
            if t["day"] < since or not (t["code"] == "P" or selling):
                continue
            if not t["shares"] or not t["price"]:
                left_out += not selling
                continue
            if history:
                t = portfolio.in_todays_shares(t, history["splits"])
            if not believable(t, history):
                left_out += not selling
            else:
                lots[t["code"]].append(t)
        for code, found in lots.items():
            if not found:
                continue
            shares, value = sum(t["shares"] for t in found), sum(t["shares"] * t["price"] for t in found)
            (buys if code == "P" else sales).append(
                {
                    "id": f["id"],
                    "person": f["owner"]["cik"],
                    "name": f["owner"]["name"],
                    "role": f["owner"]["role"],
                    "days": sorted({t["day"] for t in found}),
                    "shares": shares,
                    "price": value / shares,
                    "value": value,
                    "filed": f["filed"],
                    "planned": f["planned"],
                    "corrected": f["amends"],
                    "url": f["url"],
                }
            )
    for listed in (buys, sales):
        listed.sort(key=lambda b: (b["days"][-1], b["filed"]), reverse=True)
    return {
        "since": since,
        "buys": buys,
        "sales": sales,
        "buyers": len({b["person"] for b in buys}),
        "bought": sum(b["value"] for b in buys),
        "sellers": len({b["person"] for b in sales}),
        "sold": sum(b["value"] for b in sales),
        "left_out": left_out,
    }


@ttl_cache(15 * 60)
def insiders(symbol: str, days: int = YEAR) -> dict:
    if not sec_identity():
        raise market.DataUnavailable(
            "Insider purchases come from the SEC. Add your SEC contact in Settings to see them."
        )
    try:
        filings, unread = _download(symbol, days)
    except Exception as exc:
        feeds.failed(FEED, exc)
        log.warning("Insider filings unavailable for %s", symbol, exc_info=True)
        raise market.DataUnavailable("The SEC's insider filings did not load. Try again in a minute.") from exc
    feeds.worked(FEED)
    since = date.today() - timedelta(days=days)
    history = None
    if any(t["code"] in "PS" for f in filings for t in f["trades"]):
        try:
            history = portfolio._history(symbol, since)
        except Exception:
            log.warning("Insider prices for %s could not be checked", symbol, exc_info=True)
    return {**collect(filings, history, since.isoformat()), "unread": unread}


def worth_an_alert(buys: list[dict], since: str) -> list[dict]:
    """Purchases filed since a day that are large, or that make several insiders buying close together."""
    ordered = sorted((b for b in buys if not b["planned"]), key=lambda b: (b["filed"], b["id"]))
    out, before = [], 0
    for i, b in enumerate(ordered):
        start = (date.fromisoformat(b["filed"]) - timedelta(days=TOGETHER)).isoformat()
        near = [o for o in ordered[: i + 1] if o["filed"] >= start and o["value"] >= SMALL]
        together = len({o["person"] for o in near})
        # Only the filing that reaches the number counts, so a fourth buyer does not repeat the alert.
        joined = together >= SEVERAL > before
        before = together
        # The purchase a correction corrects was already sent.
        if b["filed"] >= since and not b["corrected"] and (b["value"] >= LARGE or joined):
            out.append({**b, "together": together})
    return out


def alerts_for(symbol: str, since: str) -> list[dict]:
    # Enough days to know whether several insiders had already bought together before this one.
    return worth_an_alert(insiders(symbol, 2 * TOGETHER + 15)["buys"], since)
