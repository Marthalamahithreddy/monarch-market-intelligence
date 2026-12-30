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

from . import footnotes
from .customers import contexts_of, period_of, spoken

SALES = re.compile(
    r"^(?:Revenues|RevenuesNetOfInterestExpense|RevenuesExcludingInterestAndDividends|SalesRevenueNet"
    r"|RegulatedAndUnregulatedOperatingRevenue|RevenueFromContractWithCustomer(?:Ex|In)cludingAssessedTax)$"
)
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
}
ENDING = re.compile(
    r"\s+(?:segment (?:net )?sales|(?:reportable |operating |business )?segment|member|total)[s.]*$", re.I
)
NOTE_MARK = re.compile(r"\s*(?:\(\w{1,2}\)|\[\w{1,2}\]|\*+|[¹²³⁴⁵⁶⁷⁸⁹†‡])+$")
BEFORE_NAME = re.compile(r"^(?:(?:total )?(?:net )?(?:sales|revenues?)\s*[:\u2013\u2014-]\s*|total\s+)", re.I)
SAYS_LITTLE = re.compile(
    r"\b(?:total|eliminat\w*|reconcil\w*|adjust\w*|20\d\d|years?|ended)\b"
    r"|^(?:net |operating )?(?:sales|revenues?)$",
    re.I,
)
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


def _rank(split: list[dict]) -> tuple:
    """The finest split that is still easy to read comes first, if possible without sales that are taken off again."""
    corrections = sum(bool(CORRECTION.search(r["member"])) for r in split)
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
            (r["member"], r["concept"], *also.values()), r | {"also": also, "now": 0.0, "before": 0.0, "summed": True}
        )
        row["now"] += r["now"] or 0.0
        row["before"] += r["before"] or 0.0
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


def _splits(given: dict[str, list[dict]], apart: dict, now: float, before: float, unit: float) -> dict[str, list[dict]]:
    others = [apart] if apart["now"] or apart["before"] else []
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
    name = BEFORE_NAME.sub("", ENDING.sub("", NOTE_MARK.sub("", " ".join(name.split())))).strip(" :,")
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
        return next(map(_tidy, row["labels"]), "Other")
    if official.endswith(("Elimination", "Eliminations")) and official in PLAIN and (row["now"] or 0) > 0:
        return "Other and adjustments"  # Enbridge adds sales here that belong to none of its parts
    labels = sorted(map(_tidy, row["labels"]), key=str.isupper)  # Rivian writes "AUTOMOTIVE" in one table only
    if official.endswith("ReconcilingItems") and (row["now"] or 0) > 0:  # GE has its "Corporate & Other" there
        return next((x for x in labels if not SAYS_LITTLE.search(x)), PLAIN.get(official, "Other"))
    if official == "CorporateNonSegment" and (row["now"] or 0) < 0:  # what is taken off again at UnitedHealth
        official = "CorporateReconcilingItemsAndEliminations"
    if official in PLAIN:
        return PLAIN[official]
    name = ENDING.sub("", spoken(row["member"]))
    known = set(name.lower().split()) - OFTEN
    for label in labels:
        said = _letters(label)
        close = said and (said in _letters(name) or _letters(name) in said)
        in_label = set(re.findall(r"[a-z]+", label.lower()))
        if close or known & in_label or any(len(w) > 5 and w in _letters(name) for w in in_label - OFTEN):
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


def _is_correction(row: dict) -> bool:
    return bool(CORRECTION.search(row["member"])) or row["concept"] == APART or (row["now"] or 0) < 0


def _label(fact) -> str:
    """What stands at the start of the line of the table."""
    line = next(fact.iterancestors("tr"), None)
    cells = [] if line is None else [" ".join("".join(c.itertext()).split()) for c in line.iter("td", "th")]
    first = next((c for c in cells if c), "")
    return first if any(c.isalpha() for c in first) and len(first) < 90 else ""


def from_page(page: str, sales: dict[str, float]) -> dict:
    """The splits in a report's page, or only the end of its year if there are none."""
    parser = lxml.html.HTMLParser(encoding="utf-8", huge_tree=True)
    report = lxml.html.document_fromstring(page.encode(), parser=parser)
    text = cache(lambda: footnotes._together([report], {}) or "")
    return read(report, text, sales) or {"until": None, "now": None, "before": None, "splits": {}}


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
    apart = {"member": "Other", "concept": APART, "also": {}, "tables": [], "labels": [], "now": None, "before": None}
    unit = 0.0
    for fact in report.iter("ix:nonfraction"):
        concept = (fact.get("name") or "").rpartition(":")[2]
        context = contexts.get(fact.get("contextref"))
        if not (SALES.search(concept) or concept == APART) or not context or (value := _amount(fact)) is None:
            continue
        start, until = context["days"]
        ago = (period[1] - until).days
        when = "now" if abs(ago) <= 10 else "before" if 350 <= ago <= 380 else None
        if not when or not 340 <= (until - start).days <= 380:
            continue
        about = context["about"]
        if concept == APART:
            if not about:
                apart[when] = value
                apart["labels"] += [label] if (label := _label(fact)) else []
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
                {"member": member, "concept": concept, "also": also, "tables": [], "labels": []}
                | {"now": None, "before": None},
            )
            if row[when] is None:
                row[when] = value
            row["tables"] += [t for t in [*fact.iterancestors("table")][-1:] if t not in row["tables"]]
            if (label := _label(fact)) and label not in row["labels"]:
                row["labels"].append(label)
    known = [t for t in totals.values() if len(t) == 2 and t["now"] > 0]
    if sales is not None:
        same_year = [s for d, s in sales.items() if abs((date.fromisoformat(d) - period[1]).days) <= 10]
        known = [t for t in known if any(abs(t["now"] - s) <= SAME_SALES * s for s in same_year)]
    given = {kind: list(r.values()) for kind, r in rows.items()}
    for total in sorted(known, key=lambda t: -t["now"]):
        splits = _splits(given, apart, total["now"], total["before"], unit)
        if splits:
            return {"until": period[1].isoformat(), **total} | {
                "splits": {
                    kind: [
                        {"name": _name(r, words), "now": r["now"], "before": r["before"]}
                        | ({"country": r["member"].partition(":")[2]} if r["member"].startswith("country:") else {})
                        | ({"correction": True} if _is_correction(r) else {})
                        for r in split
                    ]
                    for kind, split in splits.items()
                }
            }
    return {"until": period[1].isoformat(), "now": None, "before": None, "splits": {}}
