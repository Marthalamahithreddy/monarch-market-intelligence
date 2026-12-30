"""Sentences of a report in which a figure or a due date moved, and by how much.

"The Company had availability of $4.4 billion" uses the same words as a year before, when it was $6.3 billion. So it
is not new wording, and only the figure tells. Two sentences are only compared if each is the closest to the other,
and not if they name different loans or tell of different events. Nothing here says why a figure moved.
"""

import re
from datetime import date
from difflib import SequenceMatcher

from .loans import DATE, DUE, MONTH, MONTHS

LEAST = 0.1  # share by which a figure must move
MOST_FIGURES = 6  # in one sentence. More is a table in words, where nobody can tell what belongs to what
UNITS = {"trillion": 1e12, "billion": 1e9, "million": 1e6, "thousand": 1e3}
FIGURE = re.compile(
    r"(?P<sign>(?:US|C|A|HK|S|NT)?\$|[€£¥])?\s?(?P<number>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s?(?P<unit>%|percent\b|percentage points\b|basis points\b|trillion\b|billion\b|million\b|thousand\b"
    r"|to 1(?:\.0+)?\b|times\b))?",
    re.I,
)
# What looks like a figure and is a name or a day: "4.350% Senior Notes due 2029", "Note 14", "December 31, 2025"
NOT_FIGURES = re.compile(
    rf"\b(?:{MONTH})\s+\d{{1,2}}(?:,?\s+20\d\d)?\b|\b(?:19|20)\d\d\b"
    r"|\b(?:Notes?|Items?|Topics?|Footnotes?|Sections?|Parts?|Levels?|Tiers?|Phase|Rule|Form|Articles?|ASC|ASU|IFRS)"
    r"\s+\d[\d.,-]*[A-Za-z]?(?:\s+and\s+\d+)?",
    re.I,
)
COUPON = re.compile(
    r"\b(\d{1,2}(?:\.\d+)?)\s?(?:%|percent)\s(?:[\w'’.,()-]+\s){0,6}?(?:notes?|bonds?|debentures?)\b", re.I
)
NOTES = re.compile(r"\b(20\d\d)(?!-)(?: [A-Z][\w-]*){0,4} (?:Notes?|Bonds?|Debentures?|Term Loans?|Facility)\b")
# "In May 2025, we issued": another day is another event, so the two amounts have nothing to do with each other.
EVENT = re.compile(
    rf"^\W*(?:\(\w\)\W*)?(?:In|On|Effective|Since|During),?\s+(?:the \w+ quarter of\s+)?(?:{MONTH}|\w+ 20\d\d)", re.I
)
YEARLY = re.compile(
    r"^\W*(?:In|During|For|Over)\s+(?:the\s+)?(?:fiscal|calendar|years?|20\d\d|\w+ months|\w+ quarter)", re.I
)
# "2025 - $43 billion; 2024 - $40 billion" is a list of years, and also holds both
BOTH_YEARS = re.compile(
    r"respectively|compared (?:to|with)|\bversus\b|\b20\d\d\s*[-\u2013\u2014]\s.*;\s*20\d\d\s*[-\u2013\u2014]\s", re.I
)
AS_OF = re.compile(rf"\b(?:as of|at)(?: the end of)? (?P<month>{MONTH}) \d{{1,2}}, (?P<year>20\d\d)", re.I)
LATER = re.compile(r"^\W*Subsequent to", re.I)  # what was done after the end of each report is another event
MARK = re.compile(r"^(?:[•*]|\([a-z\d]{1,2}\))\s*", re.I)  # a bullet, or the mark of a footnote under a table
# What moves every year and tells little
DULL = re.compile(
    r"issuance costs?|costs associated with|unamortized|net proceeds|carry-?forwards?|net operating loss(?:es)?"
    r"|conversion (?:rate|price)|exchange rate|translation adjustment|carrying (?:value|amount) of the [\w ]*notes"
    r"|(?:loss(?:es)?|gains?) on (?:early )?extinguishment|accrued interest|total consideration|letters? of credit",
    re.I,
)


def _figures(sentence: str) -> list[dict]:
    """Every figure of a sentence, with its kind and its size."""
    hidden = COUPON.sub(lambda m: " " * len(m[1]) + m[0][len(m[1]) :], sentence)  # keeps every place in the text
    hidden = NOT_FIGURES.sub(lambda m: " " * len(m[0]), hidden)
    found = []
    for m in FIGURE.finditer(hidden):
        number, unit = m["number"].rstrip(","), (m["unit"] or "").lower()
        size = float(number.replace(",", ""))
        if m["sign"]:
            kind = m["sign"]
        elif unit in UNITS or not unit and "," in number and size >= 1000:
            kind = "count"
        elif unit:
            kind = "%" if unit == "percent" else unit.partition(".")[0]
        else:
            continue
        shown = sentence[m.start() : m.end()].strip().rstrip(",")
        found.append({"kind": kind, "size": size * UNITS.get(unit, 1), "shown": " ".join(shown.split())})
    return found


def _due(sentence: str) -> list[tuple[int, int, str]]:
    """The months in which something is due."""
    return [
        (int(m["year"]), MONTHS.index(m["month"].title()) + 1, f"{m['month'].title()} {m['year']}")
        for m in DUE.finditer(sentence)
        if m["month"]
    ]


def _names(sentence: str) -> set[str]:
    return {m[1] for m in COUPON.finditer(sentence)} | {m[1] for m in NOTES.finditer(sentence)}


def _start(sentence: str) -> tuple | None:
    """The day of the event that a sentence begins with."""
    if not EVENT.match(sentence) or not (first := DATE.search(sentence)):
        return None
    return first["month"], first["year"]


def moved(before: str, after: str) -> dict | None:
    """What moved most between two versions of a sentence, or None."""
    if any(p.search(after) for p in (BOTH_YEARS, DULL)) or YEARLY.match(after) or LATER.match(after):
        return None
    names = _names(before), _names(after)
    if names[0] != names[1] and any(names) or _start(before) != _start(after):
        return None
    was, now = _due(before), _due(after)
    if was and len(was) == len(now) and was != now:
        old, new = next((a, b) for a, b in zip(was, now, strict=True) if a != b)
        return {"what": "date", "before": old[2], "now": new[2], "by": None}
    old, new = _figures(before), _figures(after)
    if not old or len(new) > MOST_FIGURES or [f["kind"] for f in old] != [f["kind"] for f in new]:
        return None
    by = [abs(a["size"] - b["size"]) / (max(a["size"], b["size"]) or 1) for a, b in zip(old, new, strict=True)]
    # "$286 million this year and $256 million last year" holds last year's figure too. Then only the first one is new.
    rolled = [i for i in range(len(old) - 1) if old[i]["size"] == new[i + 1]["size"] and by[i]]
    most = max(rolled or range(len(by)), key=by.__getitem__)
    if by[most] < LEAST:
        return None
    was, now = old[most], new[most]
    pct = round(100 * (now["size"] / was["size"] - 1), 1) if was["size"] else None
    return {"what": "figure", "before": was["shown"], "now": now["shown"], "by": round(by[most], 3), "pct": pct}


def _stands_for(sentence: str) -> int:
    """The newest year that a sentence names."""
    return max((int(m["year"]) for m in DATE.finditer(sentence)), default=0)


def _stands_at(sentence: str) -> tuple[int, int] | None:
    """The newest month whose end a sentence describes: "As of December 31, 2025, we had"."""
    return max(((int(m["year"]), MONTHS.index(m["month"].title()) + 1) for m in AS_OF.finditer(sentence)), default=None)


def _closest(sentence: str, others: list[str], words: dict[str, set[str]]) -> str | None:
    """The most similar of `others`, and the newest of equals. Figures count too, so the same amount wins."""
    own = words[sentence]
    near = sorted(others, key=lambda o: -len(own & words[o]) / len(own | words[o]))[:8]

    def alike(other: str) -> tuple[float, int]:
        ratio = SequenceMatcher(None, sentence.split(), other.split(), autojunk=False).ratio()
        return round(ratio, 2), _stands_for(other)

    return max(near, key=alike, default=None)


def find(pairs: list[tuple[str, str]], now: list[str], before: list[str], last: date | None = None) -> list[dict]:
    """Of (before, after) sentences, those in which something moved: due dates first, then the largest move.

    `now` and `before` are all sentences of the two texts, and `last` is the day for which the older report stands.
    """
    words = {s: set(s.lower().split()) for s in {*now, *before}}
    day = (last.year, last.month) if last else (0, 0)
    # Reports repeat how things stood a year earlier. That is not this year's figure, nor the one just before it.
    now = [s for s in now if (_stands_at(s) or (9999, 0)) > day]
    before = [s for s in before if (_stands_at(s) or day) >= day]
    found, seen = [], set()
    for old, new in dict.fromkeys(pairs):
        if new not in now or not moved(old, new):
            continue
        # Two loans are described in the same words. The other one may have the same amount as last year.
        old = _closest(new, before, words)
        if not old or _closest(old, now, words) != new or not (what := moved(old, new)):
            continue
        same = what["before"], what["now"]
        if same not in seen:  # One amount can stand in five sentences.
            seen.add(same)
            found.append({**what, "sentence": MARK.sub("", new), "sentence_before": MARK.sub("", old), "whole": new})
    return sorted(found, key=lambda f: (f["what"] != "date", -(f["by"] or 0)))
