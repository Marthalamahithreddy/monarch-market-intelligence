"""Which company a part of the business became, and how many of its shares came for each share held.

`spun.py` holds the large spin-offs of the past. This finds every other one by itself. A company that is split off
registers with the SEC (Form 10-12B) and explains there how its shares are handed out. The SEC's text search leads from
the ticker of the old company to that form. What the form says only counts if the prices of the day agree: the shares
received must be worth what the old company lost.
"""

import logging
import re
import time
import urllib.parse
from collections.abc import Callable
from datetime import date, timedelta
from itertools import combinations, product

from . import market
from .config import sec_identity
from .soon import start_of

log = logging.getLogger(__name__)
SEARCH = "https://efts.sec.gov/LATEST/search-index?"
TRIES = 7  # it fails now and then, and works again a moment later
FORMS = "10-12B,10-12B/A"
BEFORE, AFTER = timedelta(days=250), timedelta(days=10)  # when its last form can have been filed, seen from the day
LATE = timedelta(days=15)  # within which the new company has a first price
CLOSE = 0.4  # how far the worth of the shares may be from what the old company lost. First days are wild
READ = 3  # forms of one company that are read
AGAIN = 24 * 3600  # an answer that was not found is looked for again after this long
GIVE_UP = timedelta(days=60)  # but not for a spin-off from longer ago than this
TOP = 1_500_000  # bytes of a form that are read. How the shares are handed out is always near its start

WORDS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen"
NUMBERS = {w: float(i) for i, w in enumerate(WORDS.split(), 1)} | {"twenty": 20.0, "twenty-five": 25.0, "a": 1.0}
PARTS = {"half": 2, "third": 3, "fourth": 4, "quarter": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8}
PARTS |= {"ninth": 9, "tenth": 10, "twentieth": 20}
NUMBER = "|".join(
    [rf"(?:one|two|three|four)[- ](?:{'|'.join(PARTS)})s?", r"\d+/\d+", r"\d*\.\d+", r"\d{1,3}"]
    + sorted(NUMBERS, key=len, reverse=True)
)
BRACKET = r"(?: ?\([^)]{1,8}\))?"  # one (1) share
GETS = rf"\b(?P<gets>{NUMBER}){BRACKET}(?: of (?:one|an?|1)\b)?(?: [\w&’'-]+){{0,5}}? shares?\b"
HELD = rf"\bfor (?:each|every)\b(?: (?P<held>{NUMBER})\b)?{BRACKET}"
HANDED_OUT = [
    re.compile(rf"(?i){GETS}[^.;]{{0,160}}?{HELD}[^.;]{{0,60}}?\bshares?\b[^.;]{{0,80}}"),
    re.compile(rf"(?i){HELD}[^.;]{{0,40}}?\bshares? of [^.;]{{0,350}}?\breceive {GETS}"),
]


def _number(text: str | None) -> float:
    if not text:
        return 1.0
    text = text.lower().strip()
    if m := re.fullmatch(r"(\d+)/(\d+)", text):
        return float(m[1]) / float(m[2]) if float(m[2]) else 0.0
    if m := re.fullmatch(rf"(one|two|three|four)[- ]({'|'.join(PARTS)})s?", text):
        return NUMBERS[m[1]] / PARTS[m[2]]
    return NUMBERS[text] if text in NUMBERS else float(text)


def stated(text: str, named: re.Pattern) -> list[float]:
    """Every number of shares received for one of the old company, the most frequent first.

    Only sentences that name the old company count. A form also speaks of other shares, such as those of employees.
    """
    found: dict[float, int] = {}
    for pattern in HANDED_OUT:
        for m in pattern.finditer(text):
            if not m["held"] and re.search(r"(?i)\b(?:each|every) shares\b", m[0]):
                continue  # a draft leaves the number blank: "for every shares of"
            gets, held = _number(m["gets"]), _number(m["held"])
            if gets > 0 and held > 0 and named.search(m[0]):
                each = round(gets / held, 6)
                found[each] = found.get(each, 0) + 1
    return sorted(found, key=lambda e: -found[e])


LEGAL = re.compile(
    r"(?i)[\s,]+(?:&\s+co|incorporated|inc|corporation|corp|company|co|limited|ltd|plc|n\.?v|s\.?a|lp|llc|trust|holdings?|"
    r"group|new)\.?$"
)


def core(name: str) -> str:
    """ "MERCK & CO., INC." is Merck, as people and forms call it."""
    name = re.sub(r"\s*/.*$", "", name).strip(" .,")
    while (short := LEGAL.sub("", name).strip(" .,&")) != name and len(short) > 1:
        name = short
    return name


def _ask(words: str, day: date, **more: str) -> list[dict]:
    from edgar.httprequests import get_once, inspect_response

    asked = {"q": f'"{words}"', "forms": FORMS, "dateRange": "custom", "startdt": str(day - BEFORE)}
    for left in reversed(range(TRIES)):
        try:
            answer = get_once(SEARCH + urllib.parse.urlencode(asked | {"enddt": str(day + AFTER)} | more))
            inspect_response(answer)
            return answer.json()["hits"]["hits"]
        except Exception:
            if not left:
                raise
            time.sleep(1)
    raise AssertionError


def registered(hits: list[dict], own: int | None) -> dict[int, dict]:
    """The companies behind the forms that were found: their ticker, and their forms, the best one to read first."""
    out: dict[int, dict] = {}
    for hit in hits:
        of = hit["_source"]
        for cik, name in zip(of.get("ciks") or [], of.get("display_names") or [], strict=False):
            if int(cik) == own:
                continue
            tickers = re.search(r"\(([A-Z][A-Z0-9\-., ]*)\)\s*\(CIK", name)
            one = out.setdefault(int(cik), {"symbol": tickers and tickers[1].split(",")[0].strip(), "files": []})
            # The statement for shareholders is exhibit 99.1. The form itself is a page that points to it.
            told = (of.get("file_type") or "").startswith("EX-99")
            one["files"].append((told, of.get("file_date") or "", of["adsh"], hit["_id"].partition(":")[2]))
    for one in out.values():
        one["files"] = [(number, file) for *_, number, file in sorted(one["files"], reverse=True)]
    return out


def agree(options: dict[str, tuple[float, list[float]]], lost: float) -> dict[str, float]:
    """{ticker: shares for each one held} if they explain what one old share lost.

    `options` has the first price of each new company, and the numbers that its form speaks of. Each of them says that
    it comes from the old company, so all together count before one alone.
    """
    for size in range(min(len(options), 3), 0, -1):
        best, off = {}, CLOSE
        for some in combinations(options, size):
            for many in product(*(options[s][1] for s in some)):
                worth = sum(options[s][0] * each for s, each in zip(some, many, strict=True))
                if (far := abs(worth / lost - 1)) < off:
                    best, off = dict(zip(some, many, strict=True)), far
        if best:
            return best
    return {}


def _names(symbol: str) -> tuple[int | None, list[str]]:
    """What the old company is and was called, without the legal words."""
    import edgar

    company = edgar.Company(symbol)
    listed = market.tickers()
    names = [company.name, *listed.loc[listed["symbol"] == symbol, "name"]]
    names += [f["name"] for f in getattr(company.data, "former_names", None) or []]
    return int(company.cik), [n for n in dict.fromkeys(core(n).lower() for n in names if n) if len(n) > 1]


def _naming(symbol: str, names: list[str]) -> re.Pattern:
    """How a sentence can name the old company: its ticker, the first word of a name, or its initials, as UTC."""
    words = [re.escape(symbol)] * (len(symbol) > 1)
    for name in names:
        first, initials = re.split(r"[\s.]", name)[0], "".join(w[0] for w in re.findall(r"\w+", name)).upper()
        words += [rf"(?i:{re.escape(first)})"] * (len(first) > 2)  # ConAgra, Conagra
        words += [re.escape(first.upper())] * (len(first) == 2)  # 3M
        words += [initials, f"{initials}C"] * (len(initials) > 1)
    return re.compile(rf"\b(?:{'|'.join(words)})\b")


def _numbers(cik: int, files: list[tuple[str, str]], named: re.Pattern, most: float) -> list[float]:
    """The shares received for one held, from the first form that says so."""
    folder = f"https://www.sec.gov/Archives/edgar/data/{cik}"
    for number, file in files[:READ]:
        text = start_of(f"{folder}/{number.replace('-', '')}/{file}", TOP)
        if found := [n for n in stated(text, named) if n <= most]:
            return found
    return []


def _ticker(cik: int) -> str | None:
    """What a company trades as today."""
    import edgar

    return next(iter(edgar.Company(cik).tickers or []), None)


def find(symbol: str, day: date, lost: float, first_price: Callable[[str, date], float | None]) -> dict[str, float]:
    """{ticker: shares for each one held}, or nothing if no form fits. `lost` is what one share lost with the part."""
    import edgar

    edgar.set_identity(sec_identity())
    own, names = _names(symbol)
    named = _naming(symbol, names)
    for words in dict.fromkeys([symbol, *names]):
        options = {}
        for cik, one in registered(_ask(words, day), own).items():
            new = one["symbol"]
            price = first_price(new, day) if new and new != symbol else None
            if not price:  # the search can show an old ticker, or none
                new = _ticker(cik)
                price = first_price(new, day) if new and new not in (symbol, one["symbol"]) else None
            if not price:
                continue  # it did not begin to trade then
            most = (1 + CLOSE) * lost / price
            numbers = _numbers(cik, one["files"], named, most)
            if not numbers:  # the number is sometimes only filled in when the final statement goes out, with an 8-K
                later = registered(_ask(words, day, forms="8-K", ciks=f"{cik:010d}"), own).get(cik)
                numbers = _numbers(cik, later["files"], named, most) if later else []
            if numbers:
                options[new] = (price, numbers)
        if best := agree(options, lost):
            return best
    return {}
