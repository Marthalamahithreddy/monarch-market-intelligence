"""The debt of a company whose balance sheet gives it only for its parts.

Ford and GM each own a lender. What is due within a year stands on their balance sheets once for the cars and once for
the lender, and nowhere in one sum. The SEC's data leaves out every figure that is about a part only. So both are read
from the report's own page, and added up.
"""

import re
from collections import Counter
from datetime import date

from . import due
from .ownloans import _days

# What the company is split into. Kinds of loans, such as bonds and notes, are marked in the same way, but are no parts.
SPLIT = re.compile(r"(?:Segments?|BusinessGroup|Entity|Entities)Axis$")
NO_PART = re.compile(r"VariableInterestEntit")  # "of which at" a fund that the company runs, so it is counted already
LENDS = re.compile(r"\b(?:credit|financ\w*|capital|bank\w*|lending|leasing)\b", re.I)
WITHOUT = re.compile(r"\b(?:excluding|without|other than|before)\b", re.I)  # "Company excluding Ford Credit"
# GM gives its table by year under names of its own, which end like the official ones.
YEARS = ("nexttwelvemonths", "yeartwo", "yearthree", "yearfour", "yearfive", "afteryearfive")
OWN_YEARS = re.compile(rf"debt\w*repaymentsofprincipal(?:in)?({'|'.join(YEARS)})$", re.I)
OFFICIAL = dict(zip(YEARS, (*due.BY_YEAR, due.LATER), strict=True))
PAID_BACK = re.compile(r"^Repayments?Of\w*(?:Debt|Notes|Loans|Borrowings|LinesOfCredit)")
WORTH = 0.01  # of all it has. A company that paid back less in a year is not worth opening a report for


def _marks(report) -> dict[str, tuple[str, str, str]]:
    """The split, the part and the day of each balance that is about one part of the company and nothing else."""
    found = {}
    for context in report.iter("xbrli:context"):
        about = list(context.iter("xbrldi:explicitmember", "xbrldi:typedmember"))
        day = next(context.iter("xbrli:instant"), None)
        if len(about) != 1 or day is None:
            continue
        split, part = about[0].get("dimension") or "", (about[0].text or "").strip()
        if SPLIT.search(split) and not NO_PART.search(part):
            found[context.get("id")] = (split, part, (day.text or "").strip()[:10])
    return found


def _outer_table(fact):
    return next(reversed([*fact.iterancestors("table")]), None)


def _name(part: str, text: str) -> str:
    """ "gm:GmFinancialMember" as the report writes it most often: GM Financial."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", part.rpartition(":")[2].removesuffix("Member"))
    wanted = r"\b" + r"\s+".join(words) + r"\b"
    written = Counter(" ".join(w.split()) for w in re.findall(wanted, text, re.I))
    # A heading in capitals is not how the name is written.
    name = max(written, key=lambda w: (not w.isupper(), written[w]), default=" ".join(words))
    return name[:1].upper() + name[1:]


def parts_of(report) -> list[dict]:
    """The parts that the balance sheet gives the debt due within a year for, with the marks of their balances."""
    marks, days = _marks(report), _days(report)
    facts = list(report.iter("ix:nonfraction"))
    ends = [f for f in facts if f.get("name") == "us-gaap:LiabilitiesCurrent" and f.get("contextref") in days]
    if not ends or not marks:
        return []
    last = max(days[f.get("contextref")] for f in ends)
    end = next(f for f in ends if days[f.get("contextref")] == last)
    sheet, splits = _outer_table(end), {}
    for fact in facts[: facts.index(end)]:
        split, part, day = marks.get(fact.get("contextref"), ("", "", ""))
        if day == last and (fact.get("name") or "").rpartition(":")[2] in (*due.LONG_DUE, *due.ALL_DUE):
            if sheet is not None and _outer_table(fact) is sheet:
                splits.setdefault(split, {})[part] = None  # in the order of the balance sheet
    split = next((s for s, parts in splits.items() if len(parts) > 1), None)
    if not split:
        return []
    text = " ".join(report.itertext())  # with a space, or the words of two cells would stick together
    return [
        {
            "part": part,
            "name": _name(part, text),
            "times": {i: (None, day) for i, (s, p, day) in marks.items() if (s, p) == (split, part)},
        }
        for part in splits[split]
    ]


def officially(found: list[dict]) -> list[dict]:
    """What MMI needs of a part's figures, all under official names."""
    own, official = [], []
    for fact in found:
        if fact["concept"].removeprefix("us-gaap:") in due.WANTED:
            official.append(fact)
        elif when := OWN_YEARS.search(fact["concept"]):
            own.append(fact | {"concept": f"us-gaap:{OFFICIAL[when[1].lower()]}"})
    return own + official  # of two figures for the same, the later one counts


def likely(facts, cik: int, year_end: date, sic: str | int | None) -> bool:
    """Whether a company pays back debt and sets apart what is due within a year, though the data has no such figure."""
    day = due._balances(facts, cik).get(year_end, {})
    assets = due._first(day, ("Assets",))
    if not assets or not any(t in day for t in due.OWED_SOON) or due._lends(sic, day):
        return False
    return any(
        PAID_BACK.match(f.concept.rpartition(":")[2])
        and f.period_end == year_end
        and f.period_start
        and (year_end - f.period_start).days > 340
        and not f.dimensions
        and abs(f.numeric_value or 0) >= WORTH * assets
        for f in facts
    )


def _sum(values: list) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def _tables(told: list[dict]) -> dict | None:
    """The years of all parts together. None if one part has no such table, because a sum would hide that."""
    tables = [t["by_year"] for t in told]
    if None in tables:
        return None
    years = [
        {"until": same[0]["until"], "amount": _sum([y["amount"] for y in same])}
        for same in zip(*(t["years"] for t in tables), strict=True)
    ]
    added = {k: _sum([t[k] for t in tables]) for k in ("later", "rest", "short")}
    return {"years": years, **added, "date": tables[0]["date"], "url": tables[0]["url"], "before": None}


def together(pages: list[list[dict]], facts, cik: int, year_end: date, spare: float | None) -> dict | None:
    """The debt of all parts, in the form of `due.debt_due`, and what each of them owes of it.

    `pages` are the parts in the newest annual report and in the quarterly one after it, each with its "facts".
    """
    whole = due._balances(facts, cik)
    if len({frozenset(p["part"] for p in page) for page in pages}) != 1:
        pages = pages[:1]  # split up in another way since, so the two do not belong together
    told, names = [], [p["name"] for p in pages[0]]
    for part in (p["part"] for p in pages[0]):
        days = due._balances([f for page in pages for p in page if p["part"] == part for f in p["facts"]], cik)
        for end, day in whole.items():
            if end >= year_end and "Assets" in day:  # a part gives no total of its own, and the day is known by it
                days.setdefault(end, {})["Assets"] = day["Assets"]
        told.append(due._told(days, cik, year_end, None, None))
    if not told or not all(t and t["now"] for t in told) or len({t["now"]["date"] for t in told}) != 1:
        return None
    end = date.fromisoformat(told[0]["now"]["date"])
    amount, day = sum(t["now"]["due"] for t in told), whole.get(end, {})
    # A loan that the balance sheet gives for the whole company would be missing from the sum.
    if due._within_a_year(day) or amount > (due._first(day, due.OWED_SOON) or 0.0):
        return None
    lends = [bool(LENDS.search(n)) and not WITHOUT.search(n) for n in names]
    cash, table = due._cash(day), _tables(told)
    return {
        "now": told[0]["now"]
        | {"due": amount, "cash": cash, "covered": None if any(lends) else due._covered(amount, cash, spare)},
        "by_year": table,
        "spare": spare,
        "lender": False,
        "currency": due._money(day),
        "notes": False,
        "over_years": None,
        "parts": [
            {
                "name": name,
                "lends": lending,
                "due": t["now"]["due"],
                "years": [y["amount"] for y in t["by_year"]["years"]] if table else None,
                "later": t["by_year"]["later"] if table else None,
            }
            for name, lending, t in zip(names, lends, told, strict=True)
        ],
    }
