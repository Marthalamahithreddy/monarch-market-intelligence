"""The footnotes about a company's debt and its accounting policies, taken from the page of its report.

Companies mark every footnote with an official name, inside the page itself. A footnote can go on in several places,
and each of them names the next. So nothing has to be guessed from titles, and nothing more is downloaded.
"""

import logging
import re
from functools import cache
from itertools import pairwise

import lxml.html

from . import customers

log = logging.getLogger(__name__)

# Most companies use DebtDisclosure for all of it. Banks often have a footnote for each kind of debt, some companies
# name their own, and Vistra changed from one name to another between two years. So every kind is read.
DEBT = re.compile(
    r"Debt|Borrowing|NotesPayable|SeniorNotes|ConvertibleNotes|LoansPayable|Lines?OfCredit"
    r"|Credit(?:Facilit|Agreement)|HomeLoanBankAdvances"
)
# The same words in a table, in the accounting policies, or about money that others owe the company.
OTHER = re.compile(
    r"Table|Polic(?:y|ies)|Schedule|Securit|Receivable|Investment|HeldForSale|Troubled|Restructuring|Repurchase"
    r"|Legal|Commitments"
)
# Each accounting policy has a name of its own. Some small companies only name the whole footnote.
POLICY = re.compile(r"PolicyTextBlock$")
ALL_POLICIES = re.compile(r"(?:AccountingPolicies|PoliciesDisclosure)\w*TextBlock$")
# New rules reach every company at once, so they say nothing about this one.
NEW_RULES = re.compile(r"Pronouncement|Recent|NewAccounting|AccountingStandards|AccountingGuidance")
# How long a building or a server is used before it counts as worth nothing. Bought patents and brands differ each time.
LIFE = re.compile(r"UsefulLife$")
NOT_LIFE = re.compile(r"Acquired|WeightedAverage|Intangible|Remaining|BusinessAcquisition")
WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty"
).split()
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
OWN_LINE = {"p", "div", "li", "table", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
SKIPPED = {"ix:exclude", "script", "style"}  # page numbers and running headers are marked as not part of a footnote
FEW_CELLS = 6
MOSTLY_FIGURES = 0.3
DISCUSSION = re.compile(r"(?:management['’]?s?|financial) (?:discussion|review)\b.{0,120}$", re.I)
AFTER_DISCUSSION = re.compile(
    r"(?:report of (?:management|independent)|management['’]?s? (?:report|responsibilit)"
    r"|consolidated (?:statements? of |income statement|balance sheets?)|notes to (?:the )?consolidated)\b.{0,120}$",
    re.I,
)
LEFT_OUT = "\0"  # stands where a table was


def about_debt(name: str) -> bool:
    own = name.rpartition(":")[2]
    return own.endswith("TextBlock") and bool(DEBT.search(own)) and not OTHER.search(own)


def _is_figures(table) -> bool:
    """A table of numbers, not one that only puts text in columns, such as a bullet beside its sentence."""
    cells = [text for cell in table.iter("td") if (text := "".join(cell.itertext()).strip())]
    figures = sum(any(c.isdigit() for c in text) or text in "$%)—–-" for text in cells)
    return len(cells) > FEW_CELLS and figures / len(cells) > MOSTLY_FIGURES


def _words(element, out: list[str]) -> None:
    """The text inside an element, with an empty line around each paragraph. Tables of numbers are left out."""
    tag = element.tag if isinstance(element.tag, str) else None  # None for a comment
    if tag == "table" and _is_figures(element):
        out.append(f"\n\n{LEFT_OUT}\n\n")
    elif tag and tag not in SKIPPED:
        around = "\n\n" if tag in OWN_LINE else " " if tag in ("td", "br") else ""
        # A line break in the page's code is only a space.
        out += [around, " ".join((element.text or "").split("\n"))]
        for child in element:
            _words(child, out)
            out.append(" ".join((child.tail or "").split("\n")))
        out.append(around)


def _parts(first, rest: dict) -> list:
    """The places a footnote is in, in order."""
    found, after = [first], first.get("continuedat")
    while after in rest:
        found.append(rest.pop(after))  # taken out, so that a circle ends
        after = found[-1].get("continuedat")
    return found


def _paragraphs(text: str) -> list[str]:
    """Without what only looks like a title: a drawn line, or "Our debt was as follows:" above a table."""
    found = [p for block in re.split(r"\n\s*\n", text) if (p := " ".join(block.split()))]
    return [
        p
        for p, after in pairwise([*found, ""])
        if any(c.isalnum() for c in p) and not (after == LEFT_OUT and p.endswith(":") and ". " not in p)
    ]


def _together(notes: list, rest: dict) -> str | None:
    """Several footnotes as one text."""
    seen: set[str] = set()
    paragraphs: list[str] = []
    for note in notes:
        out: list[str] = []
        for part in _parts(note, rest):
            _words(part, out)
            out.append("\n\n")
        # One footnote can lie inside another, and a group's companies can share one.
        fresh = [p for p in _paragraphs("".join(out)) if p not in seen]
        seen.update(fresh)
        paragraphs += fresh
    return "\n\n".join(paragraphs) or None


def years(text: str, form: str) -> float | None:
    """The years in "5", "P5Y", "five years", "thirty-five years" or "18 months", or None."""
    text = " ".join(re.sub(r"[‐‑‒–-]", " ", text.lower()).split())
    if coded := re.fullmatch(r"p(?:(\d+)y)?(?:(\d+)m)?", text):
        found = int(coded[1] or 0) + int(coded[2] or 0) / 12
    else:
        first, *others = text.split() or [""]
        if re.fullmatch(r"\d+(?:\.\d+)?", first):
            found = float(first)
        elif first in TENS and others and others[0] in WORDS[1:10]:
            found = TENS[first] + WORDS.index(others[0])
        else:
            found = TENS.get(first) or (WORDS.index(first) if first in WORDS else 0)
        if "month" in text or form.endswith(("durmonth", "dur-month")):
            found /= 12
    return round(found, 2) or None


def _called(member: str) -> str:
    """ "BuildingAndBuildingImprovementsMember" as words."""
    name = re.sub(r"\d+$", "", member.rpartition(":")[2].removesuffix("Member"))
    return " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)).lower()


def _lives(report) -> dict[str, list[float]]:
    """For each kind of thing a company owns, the shortest and the longest time it is written off over, in years."""
    kinds = {
        context.get("id"): [(m.text or "").strip() for m in context.iter("xbrldi:explicitmember")]
        for context in report.iter("xbrli:context")
    }
    found: dict[str, set[float]] = {}
    for fact in report.iter("ix:nonnumeric", "ix:nonfraction"):
        name = (fact.get("name") or "").rpartition(":")[2]
        if not LIFE.search(name) or NOT_LIFE.search(name):
            continue
        members = [m for m in kinds.get(fact.get("contextref"), []) if not re.search(r":(?:Min|Max)imumMember$", m)]
        life = years("".join(fact.itertext()), fact.get("format") or "")
        # Without exactly one kind, nobody can tell what the years are about.
        if len(members) == 1 and life:
            found.setdefault(_called(members[0]), set()).add(life)
    return {kind: [min(lives), max(lives)] for kind, lives in found.items()}


def _customers(report) -> dict | None:
    try:
        return customers.read(report, cache(lambda: (_together([report], {}) or "").split("\n\n")))
    except Exception:  # the footnotes are still worth reading
        log.warning("The biggest customers could not be read", exc_info=True)
        return None


def discussion(exhibit: str) -> str | None:
    """What the management says about the year in exhibit 13, which has no numbered items to find it by."""
    parser = lxml.html.HTMLParser(encoding="utf-8", huge_tree=True)
    paragraphs = (_together([lxml.html.document_fromstring(exhibit.encode(), parser=parser)], {}) or "").split("\n\n")
    starts = [i for i, p in enumerate(paragraphs) if DISCUSSION.match(p)]
    ends = [i for i, p in enumerate(paragraphs) if AFTER_DISCUSSION.match(p)]
    # The contents name both too, so the longest piece between two headings is the text itself.
    pieces = [paragraphs[a : min((b for b in ends if b > a), default=a)] for a in starts]
    return "\n\n".join(max(pieces, key=lambda p: sum(map(len, p)), default=[])) or None


def read(page: str) -> dict:
    """What a report's page says about debt and accounting policies, as text, its useful lives and its big customers."""
    if "TextBlock" not in page:
        return {"debt": None, "policies": None, "lives": {}, "customers": None}
    parser = lxml.html.HTMLParser(encoding="utf-8", huge_tree=True)
    report = lxml.html.document_fromstring(page.encode(), parser=parser)
    rest = {e.get("id"): e for e in report.iter("ix:continuation")}
    notes = [(e.get("name") or "", e) for e in report.iter("ix:nonnumeric")]
    policies = [e for name, e in notes if POLICY.search(name)]
    if policies:
        policies = [e for name, e in notes if POLICY.search(name) and not NEW_RULES.search(name)]
    else:
        policies = [e for name, e in notes if ALL_POLICIES.search(name)]
    return {
        "debt": _together([e for name, e in notes if about_debt(name)], rest),
        "policies": _together(policies, rest),
        "lives": _lives(report),
        "customers": _customers(report),
    }
