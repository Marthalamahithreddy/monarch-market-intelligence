"""The figures of a report, read from its own page.

The SEC publishes the figures of every report as data, and MMI takes them from there. But a report can be missing in
that data: Evergy's stopped in March 2026, two quarterly reports behind. The page has the same figures with the same
marks, so what is missing is read from it.
"""

from datetime import date
from types import SimpleNamespace

import lxml.html

from .breakdown import _amount
from .ownloans import own_loans

NAMES = ("us-gaap:", "dei:")
ZERO = ("fixed-zero", "zerodash", "numdash")  # how a page marks a zero that is written as "no" or as a dash


def _units(report) -> dict[str, str]:
    """What each amount is counted in, written the way the SEC's data does: USD, shares or USD/shares."""
    found = {}
    for unit in report.iter("xbrli:unit"):
        parts = [(m.text or "").strip().rpartition(":")[2] for m in unit.iter("xbrli:measure")]
        found[unit.get("id")] = "/".join(parts)
    return found


def _times(report) -> dict[str, tuple[str | None, str]]:
    """The day or the days of each mark. What is about a part of the company only is left out, as in the SEC's data."""
    found = {}
    for context in report.iter("xbrli:context"):
        if next(context.iter("xbrldi:explicitmember", "xbrldi:typedmember"), None) is not None:
            continue
        given = {t: next(context.iter(f"xbrli:{t}"), None) for t in ("startdate", "enddate", "instant")}
        start, end, day = ((d.text or "").strip()[:10] if d is not None else None for d in given.values())
        if end or day:
            found[context.get("id")] = (start, end or day)
    return found


def _value(fact) -> float | None:
    return 0.0 if (fact.get("format") or "").rpartition(":")[2] in ZERO else _amount(fact)


def _exact(fact) -> float:
    """How exactly an amount is given. "INF" is to the last digit."""
    try:
        return float(fact.get("decimals") or "-inf")
    except ValueError:
        return float("-inf")


def facts_of(report) -> list[dict]:
    """Every marked figure about the whole company. One given several times is taken where it is most exact."""
    units, times = _units(report), _times(report)
    best: dict[tuple, tuple[float, float]] = {}
    for fact in report.iter("ix:nonfraction"):
        name, when = fact.get("name") or "", times.get(fact.get("contextref"))
        if not when or not name.startswith(NAMES) or (value := _value(fact)) is None:
            continue
        key = (name, units.get(fact.get("unitref"), ""), *when)
        if key not in best or _exact(fact) > best[key][0]:
            best[key] = (_exact(fact), value)
    return [
        {"concept": name, "unit": unit, "start": start, "end": end, "value": float(f"{value:.15g}")}
        for (name, unit, start, end), (_, value) in best.items()
    ]


def read(page: str) -> dict:
    """The figures in a report's page, and the loans that its balance sheet names in the company's own way."""
    parser = lxml.html.HTMLParser(encoding="utf-8", huge_tree=True)
    report = lxml.html.document_fromstring(page.encode(), parser=parser)
    return {"facts": facts_of(report), "own_loans": own_loans(report)}


def as_facts(found: list[dict], form: str, filed: date, accession: str) -> list[SimpleNamespace]:
    """The same in the form that the SEC's data comes in."""
    return [
        SimpleNamespace(
            concept=f["concept"],
            numeric_value=f["value"],
            unit=f["unit"],
            period_start=date.fromisoformat(f["start"]) if f["start"] else None,
            period_end=date.fromisoformat(f["end"]),
            dimensions=None,
            form_type=form,
            filing_date=filed,
            accession=accession,
        )
        for f in found
    ]
