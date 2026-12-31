"""What each part of a business earns, as the company itself counts it.

There is no common rule for this figure. Apple gives operating income, Tesla gross profit and Enbridge earnings before
interest, tax and depreciation, so the company's own name for it is shown too. If the report gives a total, the parts
must add up to it, in both years. A part without a figure, or a total that does not fit, means that nothing is shown.
"""

import re
from itertools import product

from .customers import spoken

PARTS, WITHIN = "StatementBusinessSegmentsAxis", "ConsolidationItemsAxis"
OF_PARTS = {"", "OperatingSegmentsMember"}  # how a part's own figure is marked, apart from the part
HEAD_OFFICE = {"CorporateNonSegmentMember"}
SEVERAL = re.compile(r"Aggregation|^Total|^ReportableSegments?Member$")
OTHERS = re.compile(r"^(?:AllOther|Other|Corporate)", re.I)  # may lack a figure, because it is no business of its own
REST = re.compile(r"^(?:AllOther|Other)", re.I)  # the same without a head office
NO_PROFIT = re.compile(
    r"PerShare|Percent|^Other|^Noninterest|Tax(?:es)?(?:Expense|Benefit|Portion)|^IncomeLossFromEquityMethod|Nonoperating|Discontinued"
    r"|AttributableTo\w*NoncontrollingInterest|ComprehensiveIncome"
)
# In the order in which they are taken, if a report gives several
KINDS = {
    "operating": re.compile(r"Operating(?:Income|Profit|Earnings)"),
    "ebitda": re.compile(r"EBITDA|(?:Income|Earnings|Profit)\w*Before\w*Interest\w*Depreciation", re.I),
    "pretax": re.compile(r"^IncomeLossFromContinuingOperationsBefore"),
    "own": re.compile(
        r"Segment\w*(?:Profit|Income|Earnings|EBIT|Contribution)|Adjusted\w*(?:Income|Earnings|Profit|EBIT)"
        r"|Contribution(?:Margin|Profit)|(?:Income|Earnings|Profit)\w*Before\w*Interest|^\w*EBIT\b"
    ),
    "net": re.compile(r"^(?:NetIncomeLoss|ProfitLoss|IncomeLossFromContinuingOperations$)"),
    "gross": re.compile(r"^GrossProfit$|Adjusted\w*Gross(?:Margins?|Profit)$"),  # the second is Axon's
}
SAYS_WHAT = re.compile(r"income|profit|earnings|EBIT|contribution|margin|loss", re.I)
SHORT_FORM = re.compile(r"\s*(?:\(\w{1,2}\)|\[\w{1,2}\]|\*+|[\u00b9\u00b2\u00b3\u2070-\u2079]+|(?<=[a-z)]) ?\d)+$")
OR_LOSS = re.compile(r"\s*/?\s*\((?:loss|losses|benefit|deficit|expense)\)", re.I)  # "Operating income/(loss)"
BEFORE_TAX = re.compile(r"^IncomeLossFromContinuingOperationsBefore(Interest)?")
NO_NAME = re.compile(r"^(?:adjusted|net|operating|segment|gross|total|income|profit|earnings|loss)$")
YEARS = ("now", "before", "earlier")
MOST_TRIES = 256
LEAST = 2  # parts


def kind_of(concept: str) -> str | None:
    if NO_PROFIT.search(concept):
        return None
    return next((kind for kind, words in KINDS.items() if words.search(concept)), None)


def _fits(values: list[float], others: list[float], totals: list[float], loose: float) -> bool:
    """Whether the parts are a total that the report gives, alone or with what belongs to no part."""
    # AMD marks what its head office cost as a gain, beside the right total.
    sums = [sum(values), sum(values) + sum(others), sum(values) - sum(others)]
    return any(abs(s - t) <= loose for s in sums for t in totals)


def _year(found: dict, members: list[str], optional: set[str], unit: float) -> dict[str, float | None] | None:
    """Each part's figure for one year. A report can have two for one part. Then the one that adds up is right."""
    given = {m: sorted(found["parts"].get(m, ())) for m in members}
    if any(not v for m, v in given.items() if m not in optional):
        return None
    named = [m for m in members if given[m]]
    tries = 1
    for m in named:
        tries *= len(given[m])
    if tries > MOST_TRIES:
        return None
    choices = list(product(*(given[m] for m in named)))
    totals, others = found["totals"], found["others"]
    if totals:
        loose = unit * (0.5 + 0.5 * len(members))
        core = [i for i, m in enumerate(named) if m not in optional]
        choices = [
            c
            for c in choices
            if _fits(list(c), others, totals, loose) or _fits([c[i] for i in core], [], totals, loose)
        ]
    if len(choices) != 1:
        return None
    return {m: None for m in members} | dict(zip(named, choices[0], strict=True))


def _as_printed(given: list[dict]) -> list[dict]:
    """PPL marks what its parts earn as a loss, and what its head office costs as a gain. The page has it right.

    Only if every figure of a part has the wrong sign: a company can also write "Loss" and give it without a minus.
    """
    parts = [f for f in given if f["part"] and f["amount"]]
    wrong = [f for f in parts if (f["amount"] < 0) != (f["printed"] < 0)]
    plain = [f for f in wrong if f["printed"] > 0]
    if (
        not plain
        or len(wrong) < len(parts)
        or any(re.search(r"loss", OR_LOSS.sub("", f["label"]), re.I) for f in plain)
    ):
        return given
    return [f | {"amount": -f["amount"]} if f["part"] else f for f in given]


def _called(labels: list[str], names: list[str], concept: str) -> str:
    """The company's name for this figure, unless its table has the names of the parts there."""
    parts = {re.sub(r"\W", "", n.lower()) for n in names}
    # UPS writes "U.S. Domestic Operating Profit" beside the part that it calls "U.S. Domestic Package".
    first = {n.lower().split()[0] for n in names if n.strip()}
    first = {w for w in first if not NO_NAME.search(w)}
    for label in labels:
        tidy = " ".join(OR_LOSS.sub(" ", SHORT_FORM.sub("", label)).split()).strip(" :,")
        letters = re.sub(r"\W", "", tidy.lower())
        if not SAYS_WHAT.search(tidy) or tidy.lower().split()[0] in first | {"total", "other"}:
            continue
        if not any(p in letters for p in parts):
            return tidy
    if before := BEFORE_TAX.search(concept):
        return "Income before interest and taxes" if before[1] else "Income before taxes"
    return spoken(concept.removesuffix("Loss")).capitalize()


def of_parts(facts: list[dict], split: list[dict], unit: float) -> dict | None:
    """The profit of each part in `split`, or None if it cannot be told for sure.

    `facts` are the yearly amounts of a report that are about the whole company or a part of it: the official name, the
    year, the part, how it is marked, the amount, its tables and its label.
    """
    rows = [r for r in split if r["part"]]
    members = [r["member"] for r in rows]
    optional = {m for m in members if OTHERS.search(m.rpartition(":")[2])}
    # DaVita has one large part, and calls all the rest "Other". Its own total then has to confirm both.
    alone = len(set(members) - optional) < LEAST
    if alone and (len(set(members)) < LEAST or optional != {m for m in members if REST.search(m.rpartition(":")[2])}):
        return None
    by_name: dict[str, list[dict]] = {}
    for f in facts:
        if kind_of(f["concept"]):
            by_name.setdefault(f["concept"], []).append(f)
    by_name = {concept: _as_printed(given) for concept, given in by_name.items()}
    order = list(KINDS)
    for concept in sorted(by_name, key=lambda c: order.index(kind_of(c))):
        years, checked = {}, True
        for when in YEARS:
            found = {"parts": {}, "totals": [], "others": []}
            for f in by_name[concept]:
                within = f["within"].rpartition(":")[2]
                if f["when"] != when:
                    continue
                if f["part"] in members and within in OF_PARTS:
                    found["parts"].setdefault(f["part"], set()).add(f["amount"])
                elif not f["part"] or SEVERAL.search(f["part"].rpartition(":")[2]):
                    found["totals"].append(f["amount"])
                    if within and within not in OF_PARTS and f["amount"] not in found["others"]:
                        found["others"].append(f["amount"])
                elif within in OF_PARTS | HEAD_OFFICE and OTHERS.search(f["part"].rpartition(":")[2]):
                    if f["amount"] not in found["others"]:  # LyondellBasell marks its head office as a part
                        found["others"].append(f["amount"])
            years[when] = _year(found, members, optional, unit)
            checked = checked and (bool(found["totals"]) or when == "earlier")
        if not years["now"] or not years["before"] or not any(years["now"].values()):
            continue
        if alone and (not checked or None in (*years["now"].values(), *years["before"].values())):
            continue
        mine = [f for f in by_name[concept] if f["part"] in members]
        whole = {f["when"]: f["amount"] for f in by_name[concept] if not f["part"] and not f["within"]}
        told = sum(v for v in years["now"].values() if v is not None)
        return {
            "kind": kind_of(concept),
            "called": _called([f["label"] for f in mine if f["label"]], [r["name"] for r in rows], concept),
            "together": told,
            "whole": whole["now"] if "now" in whole and abs(whole["now"] - told) > 3 * unit else None,
            "checked": checked,
            "rows": [
                {"name": r["name"]}
                | {when: years[when] and years[when][r["member"]] for when in YEARS}
                | {"sales": {when: _sales(facts, mine, r, when) for when in YEARS}}
                for r in rows
            ],
        }
    return None


def _sales(facts: list[dict], profits: list[dict], row: dict, when: str) -> float | None:
    """The sales that a part's profit was made with: those in the same table, which can count sales to other parts."""
    tables = {id(t) for f in profits for t in f["tables"]}
    beside = [
        f["amount"]
        for f in facts
        if f["sales"]
        and f["part"] == row["member"]
        and f["when"] == when
        and tables & {id(t) for t in f["tables"]}
        and f["within"].rpartition(":")[2] in OF_PARTS
    ]
    return max([*beside, row[when] or 0.0]) or None
