"""How an annual report splits its sales: by part of the business, by product and by region.

Companies mark each amount in the report with what it is about. A table can hold groups next to what is inside them,
such as "Google Services" and "YouTube ads", so adding everything up would count some sales twice. Only rows that add up
to all sales, this year and the year before, are used. Both years come from the same report, because a company that
renames its parts gives last year again under the new names.
"""

import re
from bisect import bisect_left
from collections import Counter
from datetime import date
from functools import cache

import lxml.html

from . import footnotes, profits
from .customers import contexts_of, period_of, spoken

SALES = re.compile(
    r"^(?:Revenues|RevenuesNetOfInterestExpense|RevenuesExcludingInterestAndDividends|SalesRevenueNet"
    r"|RegulatedAndUnregulatedOperatingRevenue|RevenueFromContractWithCustomer(?:Ex|In)cludingAssessedTax)$"
)
NO_PART = "Other"
APART = "RevenueNotFromContractWithCustomer"  # such as gains on currency hedges, which belong to no part at Google
AXES = {
    "parts": "StatementBusinessSegmentsAxis",
    "products": "ProductOrServiceAxis",
    "regions": "StatementGeographicalAxis",
}
WITHIN = "ConsolidationItemsAxis"  # says whether sales between a company's own parts are in a number
OWN_PARTS = re.compile(r"^(?:OperatingSegments|ReportableSegment\w*)Member$")
SEVERAL = re.compile(r"Aggregation|^Total|^ReportableSegments?Member$")  # members that hold other members
CORRECTION = re.compile(r"Elimination|Reconciling")
# Netflix marks its regions as "streaming" too, and Qualcomm marks its own as a risk. That does not change the amounts.
ALSO = {*AXES.values(), WITHIN, "ConcentrationRiskByTypeAxis", "ConcentrationRiskByBenchmarkAxis"}
MOST_ROWS = 24  # more than this cannot be tried in all combinations
LEAST_APART = 0.05  # of all sales. A larger row that belongs to no part may hide one whose profit is missing.
LEAST_INSIDE = 0.1  # of all sales. TKO splits only its head office, 2%, by product, which would look like the whole.
FINEST = 10  # rows. A finer split is harder to read than the one above it.
SAME_SALES = 0.03  # Chevron leaves out what it earns on trading with others, 2%

# Official names that say little, in the words of this app
PLAIN = {
    "CorporateNonSegment": "Corporate",
    "MaterialReconcilingItems": "Adjustments",
    "SegmentReconcilingItems": "Adjustments",
    "CorporateReconcilingItemsAndEliminations": "Corporate and adjustments",
    "IntersegmentElimination": "Sales between its own parts",
    "ConsolidationEliminations": "Sales between its own parts",
    "AllOtherSegments": "Other",
    "NonUs": "Outside the United States",
    "ProductAndServiceOther": "Other",
    "ServiceOther": "Other",
    "A.Pacific": "Asia Pacific",  # Coca-Cola
    "LowerFortyEight": "Lower 48",  # ConocoPhillips
    "LowerFortyEightSegment": "Lower 48",
}
ENDING = re.compile(
    r"\s+(?:segment (?:net )?sales|(?:reportable |operating |business )?segment|member|total)[s.]*$", re.I
)
# Entergy calls its part "Utility operating revenues" in the table with the sales. A product keeps such words.
PART_SALES = re.compile(r"(?:\s+(?:net|operating|total|segment))*\s+(?:sales|revenues?)$", re.I)
NOTE_MARK = re.compile(r"\s*(?:\(\w{1,2}\)|\[\w{1,2}\]|\*+|[¹²³⁴⁵⁶⁷⁸⁹†‡])+$")
BEFORE_NAME = re.compile(r"^(?:(?:total )?(?:net )?(?:sales|revenues?)\s*[:\u2013\u2014-]\s*|total\s+)", re.I)
SAYS_LITTLE = re.compile(
    r"\b(?:total|eliminat\w*|reconcil\w*|adjust\w*|topic \d+|20\d\d|years?|ended)\b"
    r"|^(?:(?:consolidated|net|operating) )*(?:sales|revenues?)"
    r"(?: and (?:other )?(?:operating )?(?:sales|revenues?))?\W*$",
    re.I,
)
NOTE_NUMBER = re.compile(r"(?<=[A-Za-z]) \d$")  # "EMEA 1" at DuPont
SOLD_BY = re.compile(r"^Net ([A-Z].*?) (?:sales|revenues?)$")  # "Net Aerospace Technologies sales" at Honeywell
OFTEN = {"and", "of", "the", "other", "products", "product", "services", "sales", "revenue", "revenues"}
SHORT = re.compile(r"^[A-Z]{3,5}$")
SMALL_WORDS = re.compile(r"(?<=\s)(?:And|Of|The|In|For)(?=\s)")


def _amount(fact) -> float | None:
    text = "".join(fact.itertext()).replace(",", "").strip()
    try:
        value = 0.0 if text in ("-", "\u2014", "\u2013") else float(text)
    except ValueError:
        return None
    value *= 10.0 ** int(fact.get("scale") or 0)
    return -value if fact.get("sign") == "-" else value


def _printed(fact) -> int:
    """-1 for an amount that stands in the report in brackets or with a minus, whatever its mark says."""
    cell = next(fact.iterancestors("td", "th"), None)
    text = "".join((fact if cell is None else cell).itertext()).strip(" $\u00a0\n")
    return -1 if text[:1] in ("(", "-", "\u2212", "\u2013") else 1


def _combinations(rows: list[tuple[float, float]]) -> list[tuple[float, float, int]]:
    """The sums of both years for every choice of rows, with the choice as bits."""
    out = [(0.0, 0.0, 0)]
    for i, (now, before) in enumerate(rows):
        out += [(a + now, b + before, bits | 1 << i) for a, b, bits in out]
    return out


def adding_up(rows: list[tuple[float, float]], now: float, before: float, unit: float) -> list[list[int]]:
    """Every choice of rows that adds up to all sales in both years, up to rounding."""
    half = len(rows) // 2
    left, right = _combinations(rows[:half]), sorted(_combinations(rows[half:]))
    sums = [r[0] for r in right]
    found = []
    for a, b, bits in left:
        i = bisect_left(sums, now - a - 2.5 * unit)
        while i < len(right) and right[i][0] <= now - a + 2.5 * unit:
            chosen = bits | right[i][2] << half
            loose = unit * min(2.5, 0.5 + 0.25 * chosen.bit_count())
            if abs(a + right[i][0] - now) <= loose and abs(b + right[i][1] - before) <= loose:
                found.append([k for k in range(len(rows)) if chosen >> k & 1])
            i += 1
    return found


def _year_before_that(split: list[dict], total: float | None, unit: float) -> bool:
    """Whether the rows also add up to all sales two years before. Parts that were renamed since then do not."""
    given = [r["earlier"] for r in split if r["earlier"] is not None]
    return bool(total and len(given) > 1) and abs(sum(given) - total) <= unit * min(2.5, 0.5 + 0.25 * len(split))


def _rank(split: list[dict]) -> tuple:
    """The finest split that is still easy to read comes first, if possible without sales that are taken off again."""
    corrections = sum(map(_is_correction, split))
    return (len(split) > FINEST, corrections, len(split) if len(split) > FINEST else -len(split))


def _summed(rows: list[dict], axis: str) -> list[dict]:
    """Chevron gives its parts only by region. Adding the regions up gives each part."""
    whole = {(r["member"], r["concept"]) for r in rows if set(r["also"]) <= {WITHIN}}
    sums: dict[tuple, dict] = {}
    for r in rows:
        also = {a: m for a, m in r["also"].items() if a != axis}
        if axis not in r["also"] or not set(also) <= {WITHIN} or (r["member"], r["concept"]) in whole:
            continue
        row = sums.setdefault(
            (r["member"], r["concept"], *also.values()),
            r | {"also": also, "now": 0.0, "before": 0.0, "earlier": 0.0, "summed": True},
        )
        for when in ("now", "before", "earlier"):
            row[when] += r[when] or 0.0
    return list(sums.values())


def _split(rows: list[dict], now: float, before: float, unit: float) -> list[dict] | None:
    """The rows to show. A company can give the same part several times, with other amounts in another table."""
    simple = [r for r in rows if set(r["also"]) <= {WITHIN}]
    groups: dict[object, list[dict]] = {"all": simple}
    for r in rows:
        groups.setdefault((r["concept"], tuple(sorted(r["also"].items()))), []).append(r)
    for r in simple:
        for table in r["tables"]:
            groups.setdefault(table, []).append(r)
    best = None
    for group in groups.values():
        different = {(r["member"], r["now"], r["before"]): r for r in reversed(group) if r["now"] or r["before"]}
        tried = list(different.values())[::-1]
        if not 2 <= len(tried) <= MOST_ROWS:
            continue
        for choice in adding_up([(r["now"] or 0.0, r["before"] or 0.0) for r in tried], now, before, unit):
            split = [tried[i] for i in choice]
            single = len({r["member"] for r in split}) == len(split) > 1
            if single and (best is None or _rank(split) < _rank(best)):
                best = split
    return best


def _of_one_part(apart: dict, parts: list[dict]) -> dict:
    """What Harley-Davidson lends its customers for: sales without a contract, but all of one part, which it names."""
    same = [r["member"] for r in parts if not r["also"] and (r["now"], r["before"]) == (apart["now"], apart["before"])]
    return apart | {"member": same[0]} if len(same) == 1 else apart


def _splits(
    given: dict[str, list[dict]], apart: dict, of_part: dict, now: float, before: float, unit: float
) -> dict[str, list[dict]]:
    some = apart["now"] or apart["before"]
    # Google gives products only inside one of its parts, so the other parts complete the list.
    inside = [r | {"also": {}} for r in given["products"] if set(r["also"]) == {AXES["parts"]}]
    whole = [r for r in given["parts"] if set(r["also"]) <= {WITHIN}]
    tries = {
        "parts": [given["parts"], _summed(given["parts"], AXES["regions"]) + whole],
        "products": [given["products"], inside + whole if inside else []],
        "regions": [given["regions"], _summed(given["regions"], AXES["parts"])],
    }
    found = {}
    for kind, lists in tries.items():
        others = [apart if kind == "regions" else of_part] if some else []
        for rows in lists:
            split = _split(rows, now, before, unit) or (others and _split(rows + others, now, before, unit))
            if split and rows is tries["products"][1]:
                parts = {r["member"] for r in whole}
                if sum(r["now"] or 0 for r in split if r["member"] not in parts) < LEAST_INSIDE * now:
                    continue
            if split:
                found[kind] = split
                break
    if [r["member"] for r in found.get("products", [])] == [r["member"] for r in found.get("parts", [])]:
        found.pop("products", None)
    return found


def _letters(text: str) -> str:
    return re.sub(r"[\W_]|\band\b", "", text.lower())


def _tidy(name: str) -> str:
    """Without marks for footnotes, "Total" and "segment", and with a capital."""
    name = SOLD_BY.sub(r"\1", NOTE_MARK.sub("", " ".join(name.split())))
    name = BEFORE_NAME.sub("", ENDING.sub("", name)).strip(" :,")
    if name.endswith(".") and not re.search(r"\b(?:[A-Z]|Inc|Corp|Co|Ltd)\.$", name):
        name = name[:-1]
    name = re.sub(r"\bU ?s\b", "U.S.", name, flags=re.I) if re.search(r"\bU ?[Ss]\b(?!\.)", name) else name
    if name.isupper() and " " in name:
        name = name.capitalize()
    if name.count("(") > name.count(")"):
        name += ")"
    return name if name[1:2].isupper() else name[:1].upper() + name[1:]


def _name(row: dict, words) -> str:
    name = _called(row, words)
    return _in_full(name, words) if SHORT.search(name) else name


def _called(row: dict, words) -> str:
    """The name of a row as the company writes it: beside the amount in its table, or else somewhere in its text."""
    official = row["member"].rpartition(":")[2].removesuffix("Member")
    if row["concept"] == APART:
        return next((x for x in map(_tidy, row["labels"]) if not SAYS_LITTLE.search(x)), "Other")
    if official.endswith(("Elimination", "Eliminations")) and official in PLAIN and (row["now"] or 0) > 0:
        return "Other and adjustments"  # Enbridge adds sales here that belong to none of its parts
    given = row["labels"] if re.search(r"\d", official) else [NOTE_NUMBER.sub("", x) for x in row["labels"]]
    labels = sorted(map(_tidy, given), key=str.isupper)  # Rivian writes "AUTOMOTIVE" in one table only
    if official.endswith("ReconcilingItems") and (row["now"] or 0) > 0:  # GE has its "Corporate & Other" there
        return next((x for x in labels if not SAYS_LITTLE.search(x)), PLAIN.get(official, "Other"))
    if official == "CorporateNonSegment" and (row["now"] or 0) < 0:  # what is taken off again at UnitedHealth
        official = "CorporateReconcilingItemsAndEliminations"
    if official == "CorporateNonSegment" and any(x.lower() in ("other", "all other") for x in labels):
        return "Other"  # Cencora has its animal health there, a business and not a head office
    if official == "CorporateNonSegment":  # UPS has its Supply Chain Solutions there, and writes "SCS"
        short = next((x for x in labels if SHORT.search(x) and _in_full(x, words) != x), None)
        if short:
            return short
    if official in PLAIN:
        return PLAIN[official]
    name = ENDING.sub("", spoken(row["member"]))
    if (longer := _head_with_more(row, name)) is not None:
        return longer
    known = {w.removesuffix("s") for w in name.lower().split() if w not in OFTEN}
    for label in labels:
        said = _letters(label)
        close = said and (said in _letters(name) or _letters(name) in said)
        in_label = set(re.findall(r"[a-z]+", label.lower()))
        if (
            close
            or known & {w.removesuffix("s") for w in in_label}
            or any(len(w) > 5 and w in _letters(name) for w in in_label - OFTEN)
        ):
            return label
    counted = Counter(_written(name, words()))
    if not counted:
        # Delta's "Ticket" is officially "Passenger Air Traffic", which it writes nowhere.
        # A row that was added up can stand beside the name of a region.
        if len({x.lower() for x in labels}) == 1 and not row.get("summed") and not SAYS_LITTLE.search(labels[0]):
            return labels[0]
        return _tidy(SMALL_WORDS.sub(lambda m: m[0].lower(), name))
    # A name is capitalised in some places and not in others.
    return _tidy(max(counted, key=lambda m: (sum(w[0].isupper() for w in m.split()), counted[m])))


def _head_with_more(row: dict, name: str) -> str | None:
    """Carnival marks its "Cruise Support" as "Cruise", which it is not. The words above the column are the name."""
    heads = {_tidy(h) for h in row.get("heads", ())}
    head = heads.pop() if len(heads) == 1 else ""
    more = head[len(name) :].split() if head.lower().startswith(f"{name.lower()} ") else []
    return head if len(more) == 1 and more[0].isalpha() and more[0].lower() not in OFTEN else None


def _in_full(short: str, words) -> str:
    """ "Cloud Memory Business Unit" for CMBU, if the report explains it."""
    for found in re.finditer(r"((?:[\w&,-]+\s+){2,8})\(\W?" + short + r"\W?\)", words()):
        said = found[1].split()
        for start in range(len(said) - 2, -1, -1):
            first = iter(w[0] for w in said[start:] if w[0].isupper())
            if said[start][0] == short[0] and all(letter in first for letter in short):  # in this order
                return " ".join(said[start:])
    return short


def _written(name: str, text: str) -> list[str]:
    parts = [r"(?:and|&)" if w.lower() == "and" else r"\W{0,2}".join(w) for w in name.split()]
    if sum(map(len, name.split())) < 3:
        return []
    return [
        " ".join(f.split()) for f in re.findall(r"\b" + r"\W{0,3}(?:and\W{1,2})?".join(parts) + r"\b\.?", text, re.I)
    ]


def _country(row: dict, name: str) -> str | None:
    """The code of a region that is one country, unless the report calls it by the name above its column."""
    kind, _, code = row["member"].partition(":")
    return code if kind == "country" and name not in map(_tidy, row["heads"]) else None


def _is_correction(row: dict) -> bool:
    apart = row["concept"] == APART and row["member"] == NO_PART
    return bool(CORRECTION.search(row["member"])) or apart or (row["now"] or 0) < 0


def _label(fact) -> str:
    """What stands at the start of the line of the table."""
    line = next(fact.iterancestors("tr"), None)
    cells = [] if line is None else [" ".join("".join(c.itertext()).split()) for c in line.iter("td", "th")]
    first = next((c for c in cells if c), "")
    return first if any(c.isalpha() for c in first) and len(first) < 90 else ""


def _head(fact) -> str:
    """The words above an amount in its table, where the parts stand side by side and not below each other."""

    def cells(line) -> list[tuple[int, int, str]]:
        out, at = [], 0
        for c in line.iter("td", "th"):
            wide = int(c.get("colspan") or 1) if (c.get("colspan") or "1").isdigit() else 1
            out.append((at, at + wide, " ".join(" ".join(c.itertext()).split())))
            at += wide
        return out

    line, cell = next(fact.iterancestors("tr"), None), next(fact.iterancestors("td", "th"), None)
    table = next(fact.iterancestors("table"), None)
    if line is None or cell is None or table is None:
        return ""
    place = next((i for i, c in enumerate(line.iter("td", "th")) if c is cell), 0)
    start, end, _ = cells(line)[place]
    above = []
    for row in table.iter("tr"):
        if row is line:
            break
        above.append(row)
    for row in reversed(above):
        # The first column names the lines.
        named = [c for c in cells(row) if c[0] and c[1] - c[0] <= 6 and any(x.isalpha() for x in c[2])]
        # A "$" can have a column of its own before the amount, and the words can stand above that one.
        for first in (start, start - 1):
            for left, right, text in named:
                if left < end and right > first:
                    return "" if SAYS_LITTLE.search(text) or len(text) > 60 else text
    return ""


def _names(split: list[dict], words) -> list[str]:
    """The names of the rows. Where that is only a country's code, the words above its column are used instead.

    Broadridge marks Europe as GB, so the code can be wrong too.
    """
    names = [_name(r, words) for r in split]
    # Best Buy's products are followed by its other part, "International revenue".
    of_parts = [r.get("kind") == "parts" and not name.startswith("Net ") for r, name in zip(split, names, strict=True)]
    short = [PART_SALES.sub("", name) if part else name for name, part in zip(names, of_parts, strict=True)]
    names = short if len(set(short)) == len(short) else names
    out = [
        _tidy(Counter(r["heads"]).most_common(1)[0][0])
        if len(name) == 2 and r["member"].startswith("country:") and r["heads"]
        else name
        for r, name in zip(split, names, strict=True)
    ]
    return out if len(set(out)) == len(out) else names


def _year(ago: int) -> str | None:
    """Which of the three years of a report ended so many days before its last day."""
    return "now" if abs(ago) <= 10 else "before" if 350 <= ago <= 380 else "earlier" if 715 <= ago <= 745 else None


def _profits(report, contexts: dict, last: date, split: list[dict] | None, words, unit: float) -> dict | None:
    """What each part of the business earned, from the same report."""
    if not split:
        return None
    # UPS has its Supply Chain Solutions, a business of its own, where others have their head office.
    big = LEAST_INSIDE * sum(r["now"] or 0.0 for r in split)
    beside = {r["member"] for r in split if not r["also"] and (r["now"] or 0.0) >= big and not _is_correction(r)}
    facts = []
    for fact in report.iter("ix:nonfraction"):
        concept = (fact.get("name") or "").rpartition(":")[2]
        context = contexts.get(fact.get("contextref"))
        sold = bool(SALES.search(concept))
        if not (sold or profits.kind_of(concept)) or not context or (value := _amount(fact)) is None:
            continue
        if fact.get("scale") == "-2":  # a margin in percent
            continue
        (start, until), about = context["days"], context["about"]
        when = _year((last - until).days)
        if when and 340 <= (until - start).days <= 380 and set(about) <= {profits.PARTS, WITHIN}:
            part, within = about.get(profits.PARTS, ""), about.get(WITHIN, "")
            if not part and within in beside:
                part, within = within, ""
            where = {"part": part, "within": within, "when": when, "printed": _printed(fact)}
            shown = {"tables": [*fact.iterancestors("table")][-1:], "label": _label(fact)}
            facts.append({"concept": concept, "sales": sold, "amount": value} | where | shown)
    parts = {f["part"] for f in facts if f["part"]}
    rows = [
        r | {"name": name, "part": r["member"] in parts and not _is_correction(r)}
        for r, name in zip(split, _names(split, words), strict=True)
    ]
    found = profits.of_parts(facts, rows, unit)
    hidden = sum(r["now"] or 0.0 for r in split if r["concept"] == APART and r["member"] == NO_PART)
    return None if found and not found["checked"] and hidden >= big / LEAST_INSIDE * LEAST_APART else found


def from_page(page: str, sales: dict[str, float]) -> dict:
    """The splits in a report's page, or only the end of its year if there are none."""
    parser = lxml.html.HTMLParser(encoding="utf-8", huge_tree=True)
    report = lxml.html.document_fromstring(page.encode(), parser=parser)
    text = cache(lambda: footnotes._together([report], {}) or "")
    from .ownloans import own_loans  # it needs this module

    found = read(report, text, sales) or {"until": None, "now": None, "before": None, "splits": {}}
    return found | {"own_loans": own_loans(report)}


def read(report, words, sales: dict[str, float] | None = None) -> dict | None:
    """The splits that add up to all sales. `words` gives the text of the whole report, to spell names like the company.

    A report can have several totals, with and without rent, interest or what its parts sell to each other. `sales`
    holds the sales known from elsewhere, by the last day of the year. Only a total that agrees with them is used.
    """
    contexts = contexts_of(report)
    period = period_of(report, contexts)
    if not period or (period[1] - period[0]).days < 340:
        return None
    totals: dict[str, dict[str, float]] = {}
    rows: dict[str, dict[tuple, dict]] = {kind: {} for kind in AXES}
    lent: dict[str, dict] = {}  # what each part has without a contract
    apart = {"member": NO_PART, "concept": APART, "also": {}, "tables": [], "labels": []}
    apart |= {"now": None, "before": None, "earlier": None}
    unit = 0.0
    for fact in report.iter("ix:nonfraction"):
        concept = (fact.get("name") or "").rpartition(":")[2]
        context = contexts.get(fact.get("contextref"))
        if not (SALES.search(concept) or concept == APART) or not context or (value := _amount(fact)) is None:
            continue
        start, until = context["days"]
        ago = (period[1] - until).days
        if not (when := _year(ago)) or not 340 <= (until - start).days <= 380:
            continue
        about = context["about"]
        if concept == APART:
            if not about:
                apart[when] = value
                apart["labels"] += [label] if (label := _label(fact)) else []
            elif set(about) == {AXES["parts"]}:
                part = about[AXES["parts"]]
                lent.setdefault(part, {"member": part, "also": {}, "now": None, "before": None})[when] = value
            continue
        if not about:
            totals.setdefault(concept, {}).setdefault(when, value)
            unit = max(unit, 10.0 ** int(fact.get("scale") or 0))
        if not about or not set(about) <= ALSO:
            continue
        within = about.get(WITHIN, "").rpartition(":")[2]
        for kind, axis in AXES.items():
            also = {a: m for a, m in about.items() if a != axis}
            member = about.get(axis)
            if not member and kind == "parts" and set(about) == {WITHIN} and not OWN_PARTS.search(within):
                member, also = about[WITHIN], {}  # what is taken off again, or belongs to no part
            if not member or SEVERAL.search(member.rpartition(":")[2]):
                continue
            row = rows[kind].setdefault(
                (member, concept, tuple(sorted(also.items()))),
                {"member": member, "concept": concept, "also": also, "tables": [], "labels": [], "heads": []}
                | {"kind": kind, "now": None, "before": None, "earlier": None},
            )
            if row[when] is None:
                row[when] = value
            row["tables"] += [t for t in [*fact.iterancestors("table")][-1:] if t not in row["tables"]]
            if (label := _label(fact)) and label not in row["labels"]:
                row["labels"].append(label)
            row["heads"] += [head] if (head := _head(fact)) else []
    known = [{"earlier": None} | t for t in totals.values() if {"now", "before"} <= t.keys() and t["now"] > 0]
    if sales is not None:
        same_year = [s for d, s in sales.items() if abs((date.fromisoformat(d) - period[1]).days) <= 10]
        known = [t for t in known if any(abs(t["now"] - s) <= SAME_SALES * s for s in same_year)]
    given = {kind: list(r.values()) for kind, r in rows.items()}
    of_part = _of_one_part(apart, [*lent.values()])
    for total in sorted(known, key=lambda t: -t["now"]):
        splits = _splits(given, apart, of_part, total["now"], total["before"], unit)
        if splits:
            third = {kind for kind, split in splits.items() if _year_before_that(split, total["earlier"], unit)}
            earned = _profits(report, contexts, period[1], splits.get("parts"), words, unit)
            return {"until": period[1].isoformat(), **total, "profits": earned} | {
                "splits": {
                    kind: [
                        {"name": name, "now": r["now"], "before": r["before"]}
                        | ({"earlier": r["earlier"]} if kind in third else {})
                        | ({"country": code} if (code := _country(r, name)) else {})
                        | ({"correction": True} if _is_correction(r) else {})
                        for r, name in zip(split, _names(split, words), strict=True)
                    ]
                    for kind, split in splits.items()
                }
            }
    return {"until": period[1].isoformat(), "now": None, "before": None, "splits": {}}
