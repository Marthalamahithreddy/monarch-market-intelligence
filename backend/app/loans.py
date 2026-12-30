"""What a debt footnote says was done about loans that are due in a certain year.

The table of a report says how much is due each year, and never why that is another amount than a year before. The
footnote often does: "In June 2025, the Company fully redeemed its 2026 Notes." Only such a sentence counts, about
something that was done since the report before and that fits the way the amount moved. Otherwise nothing is claimed.
"""

import re
from datetime import date

from .sentences import sentences

MONTHS = "January February March April May June July August September October November December".split()
MONTH = "|".join(MONTHS)
WHEN = rf"(?:(?P<month>{MONTH})\s+(?:\d{{1,2}},?\s+)?)?(?P<year>20\d\d)\b(?!-)"
DATE = re.compile(rf"\b{WHEN}")
# "due March 2029", "matures on May 1, 2030", "the maturity date was extended to October 9, 2026"
DUE = re.compile(
    r"\b(?:due|matur\w+|expir\w+|terminat\w+|repayment date|run)\b"
    r"(?:\W+(?:in|on|of|from|to|by|at|until|through|dates?|is|was|were|be|been|has|have|will|now|extend\w*|the))*"
    rf"\W+{WHEN}",
    re.I,
)
# "extended the maturity dates of their credit facilities, respectively, to July 2027"
PUT_OFF = re.compile(rf"\bextend(?:ed|ing) the maturity(?: dates?)? of [^;]{{0,200}}? to {WHEN}", re.I)
# "2026 Notes" and "the 2028 Senior Secured Notes". A loan or a facility is often named after the year it began.
NAMED = re.compile(r"\b(?P<year>20\d\d)(?!-)(?: [A-Z][\w-]*){0,4} (?:Notes|Bonds|Debentures|Debt Securities)\b")
PAID = re.compile(
    r"\b(?:redeemed|repaid|repurchased|retired|prepaid|paid off|tendered|discharged|refinanced|exchanged"
    r"|(?:used|using)\b.{0,80}\bto (?:fully )?(?:redeem|repay|repurchase|retire|prepay|refinance)"
    r"|(?:redemption|repayment|repurchase) (?:of|in full))\b",
    re.I,
)
TAKEN = re.compile(
    r"\b(?:issued|issuance of|borrowed|drew|entered into|extend(?:ed|ing)|renewed|exchanged"
    r"|offering (?:and sale )?of)\b",
    re.I,
)
# "We renewed $8.8 billion of our credit facilities": what could be borrowed, and not what was
LINE = re.compile(r"\b(?:credit (?:facilit(?:y|ies)|lines?|agreements?)|lines? of credit|revolv\w+)\b", re.I)
LENT = re.compile(
    r"\b(?:borrow(?:ed|ings?)|dr[ae]wn?|outstanding|proceeds|repa(?:id|y\w*)|redeem\w*|issu(?:ed|ance)|notes"
    r"|term loans?)\b",
    re.I,
)
# Protects a loan against higher interest, and is none itself, although it has an amount and an end too
SWAP = re.compile(r"\bnotional\b|\b(?:swap|hedg\w+|collar|cap) (?:agreement|contract)s?\b", re.I)
A_LOAN = re.compile(r"\b(?:notes?|loans?|borrow\w*|bonds?|debentures?|facilit(?:y|ies)|repa(?:y|id)\w*)\b", re.I)
# What a loan cost, and options that a company buys along with convertible notes. Neither says what became of a loan.
BESIDE = re.compile(r"^(?:the |our |such |these )?(?:capped calls?|interest expense)\b", re.I)
MOST = 2  # sentences for each year


def due_dates(sentence: str) -> list[tuple[int, int | None]]:
    """The years, and the months if given, in which a sentence says that something is due."""
    found = [(m["year"], m["month"]) for p in (DUE, PUT_OFF) for m in p.finditer(sentence)]
    found += [(m["year"], None) for m in NAMED.finditer(sentence)]
    out: list[tuple[int, int | None]] = []
    for year, month in found:
        when = int(year), MONTHS.index(month.title()) + 1 if month else None
        if when not in out:
            out.append(when)
    return out


def done(text: str | None) -> list[str] | None:
    """The sentences of a debt footnote that say what was done about a loan with a date. None without a footnote."""
    if not text:
        return None
    found = [s for p in text.split("\n\n") for s in sentences(p)]
    kept = [s for s in found if (PAID.search(s) or TAKEN.search(s)) and due_dates(s) and len(s) < 900]
    return list(dict.fromkeys(kept))


def _falls_in(when: tuple[int, int | None], until: date) -> bool:
    """Whether a loan is due in the year that ends on a day. Without a month, most of the two years must be the same."""
    year, month = when
    if month:
        return 0 <= (until.year - year) * 12 + until.month - month < 12
    return year == until.year and until.month >= 9 or year == until.year - 1 and until.month <= 3


def _since(sentence: str, start: date) -> bool:
    """Not about something that was done before the last report. Dates on which something is due do not count."""
    rest = NAMED.sub(" ", DUE.sub(" ", sentence))
    days = [(int(m["year"]), MONTHS.index(m["month"]) + 1 if m["month"] else 12) for m in DATE.finditer(rest)]
    return not days or max(days) >= (start.year, start.month)


def only_a_limit(sentence: str) -> bool:
    """Whether a sentence is about a credit line and does not say how much of it was borrowed."""
    return bool(LINE.search(sentence)) and not LENT.search(sentence)


def explain(said: list[str], until: date, more: bool, start: date) -> list[str]:
    """What was done, since `start`, about the loans due in the year that ends on `until`."""
    verb = TAKEN if more else PAID
    said = [s for s in said if not BESIDE.search(s) and (not SWAP.search(s) or A_LOAN.search(s))]
    fits = [s for s in said if verb.search(s) and _since(s, start) and any(_falls_in(w, until) for w in due_dates(s))]
    with_amount = [s for s in fits if re.search(r"[$€£¥]\s?\d", s)]
    return (with_amount or fits)[:MOST]
