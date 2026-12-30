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
    r"|(?:loss(?:es)?|gains?) on (?:early )?extinguishment|accrued interest|total consideration|letters? of credit"
    r"|\b(?:stock|share|trading|market) prices?\b|\bprices? of (?:our|the company['’]s) (?:\w+ ){0,2}(?:stock|shares)\b"
    r"|\bprice (?:range )?of bitcoin\b|\bbitcoin['’]s price\b"
    r"|\bhigh of\b.*\blow of\b|\blow of\b.*\bhigh of\b|\bin a single day\b"
    r"|anti-?dilutive|weighted-average (?:stock|shares?)\b",
    re.I,
)
AMENDMENT = re.compile(r"\b(?:Amendment|Supplement) No\. ?\d+")
# "The Corporate Credit Facility matures" and "The GA OpCo Credit Facility matures" are two loans.
CALLED = re.compile(r"^\W*The ((?:[A-Z\d][\w-]* ){1,6}(?:Facility|Agreement|Loan|Program))\b")
SO_FAR = re.compile(r"\b(three|six|nine)[- ]months?\b", re.I)  # nine months always hold more than six
IN_YEAR = re.compile(r"\b(?:(?:in|during|for|beyond) (?:fiscal )?(20\d\d)\b|(20\d\d)\s?[-:\u2013\u2014]\s?\$)", re.I)
ABROAD = re.compile(r"\((?:[A-Z]{2,3}\$?|[€£¥])\s?\d[\d.,]*(?: \w+)?\)")  # the same loan at another exchange rate
# "$47.44 billion as of December 2024": the day that this one figure belongs to
OF_DAY = re.compile(
    r"\d(?: (?:thousand|million|billion|trillion))? (?:as of|at|in|for|during)"
    rf" (?:({MONTH}) (?:\d{{1,2}}, )?)?(20\d\d)\b",
    re.I,
)
ROUGHLY = re.compile(r"\b(?:more than|less than|at least|over)\s*$", re.I)
AROUND = 3  # words on each side of a figure, which say what it is
SMALL = set(
    """a an the and or of in to at on by for from with as is was are were be been has had have its our we
    thousand million billion trillion percent approximately about""".split()
)
WORDS = 3  # fewer than this is a line of a table
BARE = re.compile(
    # "$301" and "$363.1", and not "$3.39", which is the price of one thing
    r"\$\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d)?(?![\d.,]*\d)(?!\s?(?:trillion|billion|million|thousand|per\b))",
    re.I,
)


def _around(left: str, right: str) -> set[str]:
    """The nearest words that say what a figure is, as far as the figures before and after it."""
    before, after = (
        [w for w in re.findall(r"[a-z][\w'’-]*", part, re.I) if w.lower() not in SMALL]
        for part in (re.split(r"\$\s?\d[\d.,]*|\d[\d.,]*%", left)[-1], re.split(r"\$\s?\d|\d[\d.,]*%", right)[0])
    )
    return {w.lower() for w in before[-AROUND:] + after[:AROUND]}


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
        left, right = sentence[: m.start()], sentence[m.end() :]
        found.append(
            {"kind": kind, "size": size * UNITS.get(unit, 1), "shown": " ".join(shown.split())}
            | {"rough": bool(ROUGHLY.search(left)), "near": _around(left, right)}
        )
    return found


def _due(sentence: str) -> list[tuple[int, int, str]]:
    """The months in which something is due."""
    return [
        (int(m["year"]), MONTHS.index(m["month"].title()) + 1, f"{m['month'].title()} {m['year']}")
        for m in DUE.finditer(sentence)
        if m["month"] and not re.match(r"maturities\W+at\b", m[0], re.I)  # the day of the list, and no due date
    ]


def _names(sentence: str) -> set[str]:
    named = [m[1] for p in (COUPON, NOTES, CALLED) for m in p.finditer(sentence)]
    return {*named, *AMENDMENT.findall(sentence)}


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
    if 0 < _stands_for(after) < _stands_for(before) or {*SO_FAR.findall(before)} != {*SO_FAR.findall(after)}:
        return None  # what is told about last year again, or about another number of months
    if len(re.findall(r"[a-z]{2,}", FIGURE.sub(" ", after), re.I)) < WORDS:
        return None
    if (abroad := ABROAD.findall(after)) and abroad == ABROAD.findall(before):
        return None
    old, new = _figures(before), _figures(after)
    if not old or len(new) > MOST_FIGURES or [f["kind"] for f in old] != [f["kind"] for f in new]:
        return None
    by = [abs(a["size"] - b["size"]) / (max(a["size"], b["size"]) or 1) for a, b in zip(old, new, strict=True)]
    # "$286 million this year and $256 million last year" holds last year's figure too. Then only the first one is new.
    # A list of three years holds two of them, and there the first one is new as well.
    rolled = [i for i in range(len(old) - 1) if old[i]["size"] == new[i + 1]["size"] and by[i]]
    for k in range(2, len(old) // 2 + 1):  # or everything about this year stands before everything about last year
        if any(by) and all(a["size"] == b["size"] for a, b in zip(old, new[k:], strict=False)):
            old, new, by, rolled = old[:k], new[:k], by[:k], []
            break
    if not rolled and len({*IN_YEAR.findall(after)}) > 2:
        return None  # what is due in each year, where other years stand in the same places
    most = max([i for i in rolled if i - 1 not in rolled] or range(len(by)), key=by.__getitem__)
    if by[most] < LEAST or old[most]["rough"] != new[most]["rough"]:
        return None
    was, now = old[most], new[most]
    if _tells_last_year(before, after) and all(was["size"] != f["size"] for f in _figures(after)):
        return None  # it says itself how much it was, and that is another amount: these are two different things
    if was["near"] and now["near"] and not was["near"] & now["near"]:
        return None  # a loan of $250 million, and the $2 million still owed on it
    pct = round(100 * (now["size"] / was["size"] - 1), 1) if was["size"] else None
    return {"what": "figure", "before": was["shown"], "now": now["shown"], "by": round(by[most], 3), "pct": pct}


def _tells_last_year(before: str, after: str) -> bool:
    """Whether the new sentence also gives a figure for the day that the old one is about."""
    was, now = ([(int(y), m.title()) for m, y in OF_DAY.findall(s)] for s in (before, after))
    newest = max(was, key=lambda d: (d[0], MONTHS.index(d[1]) if d[1] else 0), default=None)
    return newest in now


def _stands_for(sentence: str) -> int:
    """The newest year that a sentence names."""
    return max((int(m["year"]) for m in DATE.finditer(sentence)), default=0)


def _stands_at(sentence: str) -> tuple[int, int] | None:
    """The newest month whose end a sentence describes: "As of December 31, 2025, we had"."""
    return max(((int(m["year"]), MONTHS.index(m["month"].title()) + 1) for m in AS_OF.finditer(sentence)), default=None)


def _leaves_out(text: str) -> bool:
    """Whether the amounts in a text stand there without "million" or the like."""
    named = len(re.findall(r"\$\s?[\d.,]+\s?(?:billion|million|thousand)\b", text, re.I))
    return len(BARE.findall(text)) > 4 * named


def unit_of(section: str, whole: str) -> str:
    """ " million" if a section leaves that out, like Elevance's "$301 at September 30".

    The company says it once in the `whole` report, and mostly in another section.
    """
    # "In millions, except per share data" is about all amounts. Costco also has one table with "shares in thousands".
    said = re.findall(r"\bin (million|thousand)s,? except\b", whole, re.I)
    said = {w.lower() for w in said or re.findall(r"\([^()]{0,40}\bin (million|thousand)s\b", whole, re.I)}
    if len(said) != 1 or len(BARE.findall(whole)) < 5 or not _leaves_out(whole) or not _leaves_out(section):
        return ""
    return f" {said.pop()}"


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
