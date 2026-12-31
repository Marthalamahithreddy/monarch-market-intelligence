"""How much of a company's sales depends on its biggest customers, as its report says.

Companies mark these percentages with official names inside the report. The same names also cover countries, unpaid
bills, suppliers and investments, so only a share of all sales that belongs to a customer counts. Each report gives the
year before too. Its own words are shown with the numbers.
"""

import re
from datetime import date

from .sentences import sentences

SHARE = re.compile(r"^ConcentrationRiskPercentage\d*$")
CUSTOMER, KIND, OF, SEGMENT = (
    "MajorCustomersAxis",
    "ConcentrationRiskByTypeAxis",
    "ConcentrationRiskByBenchmarkAxis",
    "StatementBusinessSegmentsAxis",
)
SALES = re.compile(r"^(?:(?:Total|Net|Consolidated|Gross)?(?:Sales|Revenues?))")
PART_OF_SALES = re.compile(r"Segment|ProductLine")
# Marks for one segment or product are also used for a share of all sales, as at NVIDIA and Monster. The words decide.
ALL_SALES = re.compile(
    r"\b(?:total|consolidated|our|company[’']s)\s"
    r"(?:(?:total|consolidated|worldwide|net|gross|operating|annual|fiscal|(?:year\s)?20\d\d)\s)*(?:revenues?|sales)\b",
    re.I,
)
BUYERS = re.compile(r"^(?:Customer|GovernmentContracts)ConcentrationRisk")
# A member that stands for several customers at once
GROUP = re.compile(
    r"\b(?:top|largest (?:two|three|four|five|six|seven|eight|nine|ten|\d+)"
    r"|(?:two|three|four|five|ten|twenty|\d\d?) (?:\w+ )?(?:largest|customers)"
    r"|customers|distributors|carriers|wholesalers|retailers|resellers|organizations|members|others?)\b",
    re.I,
)
BUYER = r"(?:customer|client|bottler|distributor|wholesaler|reseller|retailer|partner|licensee)s?"
# "Customer One", "Revenue Customer 3" and "Customer A" name nobody, and can be someone else the year after.
NOBODY = re.compile(
    r"^(?:(?:one|two|three|four|five|a|single|major|largest|significant|direct|revenue|first|second|third|the"
    r"|related|party|external|affiliated|unaffiliated|non) )*"
    rf"{BUYER}(?: (?:number|no))?(?: (?:[a-z]|[ivx]+|\d+|one|two|three|four|five|six|seven|eight|nine|ten))*$",
    re.I,
)
# What comes before a number that no customer reached
DENIED = re.compile(
    r"\b(?:no|none|neither|never)\b|\b(?:not|n[’']t)\b.{0,60}\b(?:any|exceed|more than|represent|account)"
    r"|\b(?:less than|fewer than|below|under)\s\W{0,3}$",
    re.I | re.S,
)
TEN = r"\b(?:10|ten|5|five)(?:\.0+)?\s?(?:%|percent)"
SOLD = re.compile(r"\b(?:revenues?|sales)\b", re.I)
# "No single customer accounted for ten percent or more of total revenue"
NO_ONE = re.compile(
    rf"\b(?:no|none|not have (?:any|a)|neither)\b.{{0,140}}\b(?:customers?|clients?)\b.{{0,200}}?{TEN}", re.I | re.S
)
# "No other customer" says that there is one, and Berkshire only says it of a company it owns.
NOT_ALL = re.compile(
    r"\bno other\b|\bexcept|\bbesides\b|\b(?:apart|aside) from\b|\bcustomers? other than\b"
    r"|\b(?:segment|business)(?:[’']s)?\s(?:\w+\s)?(?:revenues?|sales)\b",
    re.I,
)
OWNER = re.compile(r"\b([A-Z][\w&.-]+)[’']s?\s(?:[a-z]+\s){0,3}(?:revenues?|sales)\b")
ITSELF = {"company", "group", "corporation", "firm", "partnership", "registrant", "trust", "bank"}
ABOUT = re.compile(r"\b(?:customers?|clients?)\b.*(?:%|percent)", re.I | re.S)
# "Sales to our largest customer, Walmart, were 26% of consolidated net sales": some companies only write it.
WRITTEN = re.compile(
    r"\b(?:(?:largest|major|primary|principal|significant|single|top|one|two|three|four|five|six|ten)\s(?:\w+\s){0,2}"
    r"(?:customers?|wholesalers?|distributors?)"
    r"|(?<!non-)U\.?S\.?\s(?:federal\s)?(?:government|navy|army|air force)|department of (?:defense|war))\b",
    re.I,
)
# "No other customer exceeded 10 percent of net sales" ends a paragraph that names one
NO_OTHER = re.compile(rf"\bno other\b.{{0,40}}\bcustomers?\b.{{0,60}}{TEN}", re.I | re.S)
MOST_WRITTEN = 3
OWN_LINE = {"p", "div", "li"}
MOST_WORDS = 1200  # characters of the company's own words
MARK = "\ue000"  # put in front of a number to find it again in its sentence


def spoken(member: str) -> str:
    """ "WalmartIncMember" as words."""
    prefix, _, name = member.rpartition(":")
    name = re.sub(rf"^{re.escape(prefix)}_", "", name.removesuffix("Member"), flags=re.I)  # "alle:Alle_Americas"
    name = re.sub(r"(?<=[a-z]s)(?<!Thous)and(?=[A-Z])", "And", name)  # "ProductsandServicesOther" at ManpowerGroup
    return " ".join(re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name))


LEGAL_FORM = r"(?: (?:Inc|Incorporated|Corp|Corporation|Company|Co|Ltd|LLC|LP|Plc|And|Affiliates|Subsidiaries))+$"


def as_written(name: str, text: str) -> str | None:
    """The name as the report spells it. "Mc Kesson Corp" is how it looks when taken from the official name."""
    for tried in (name, re.sub(LEGAL_FORM, "", name)):
        letters = re.sub(r"\W", "", tried)
        if len(letters) >= 2 and (found := re.search(r"\b" + r"\W{0,2}".join(letters) + r"\b\.?", text, re.I)):
            return " ".join(found[0].split())
    return None


def contexts_of(report) -> dict[str, dict]:
    """What each marked number is about, and from when to when."""
    found = {}
    for context in report.iter("xbrli:context"):
        about = {
            (m.get("dimension") or "").rpartition(":")[2]: (m.text or "").strip()
            for m in context.iter("xbrldi:explicitmember", "xbrldi:typedmember")
        }
        days = [(d.text or "").strip()[:10] for d in context.iter("xbrli:startdate", "xbrli:enddate")]
        if len(days) == 2:
            try:
                found[context.get("id")] = {"about": about, "days": tuple(map(date.fromisoformat, days))}
            except ValueError:
                continue
    return found


def _is_a_customers_share(about: dict[str, str]) -> bool:
    member = {axis: name.rpartition(":")[2] for axis, name in about.items()}
    return (
        CUSTOMER in member
        and bool(SALES.search(member.get(OF, "")))
        and bool(BUYERS.search(member.get(KIND, "CustomerConcentrationRisk")))
        and set(member) <= {CUSTOMER, KIND, OF, SEGMENT}
    )


def _percent(fact) -> float | None:
    try:
        shown = float("".join(fact.itertext()).replace(MARK, "").replace(",", "").strip())
    except ValueError:
        return None
    value = shown * 10.0 ** int(fact.get("scale") or 0) * 100
    return round(value, 1) if 0 < value <= 100.05 else None


def _plain(element) -> str:
    return " ".join("".join(element.itertext()).split())


def _around(fact) -> str:
    """The paragraph with a number in it. For a number in a table, the paragraph above the table."""
    inside, table = fact, None
    for parent in fact.iterancestors():
        if parent.tag == "table":
            table = parent
    if table is None:
        while inside.getparent() is not None and inside.tag not in OWN_LINE:
            inside = inside.getparent()
        return _plain(inside)
    for before in table.xpath(
        "preceding::*[self::p or self::div][not(.//p or .//div or .//table)][not(ancestor::table)]"
    )[::-1][:4]:
        if len(text := _plain(before)) > 60:
            return text
    return ""


def _row(fact) -> str:
    """The line of the table that a number is in."""
    return next((_plain(e) for e in fact.iterancestors() if e.tag == "tr"), "")


def _denied(text: str) -> bool:
    """ "No customer exceeded 10.0%" is marked as 10% at Enbridge."""
    return any(MARK in s and DENIED.search(s[: s.index(MARK)]) for s in sentences(text))


def _of_all_sales(text: str) -> bool:
    """What the sentence with the number says it is a share of. A table is explained by what is above it."""
    return any(ALL_SALES.search(s) for s in sentences(text) if MARK in s or MARK not in text)


def _marked(text: str) -> str:
    """The sentence with the number in it, or nothing if the number is in a table."""
    return next((s.strip() for s in sentences(text) if MARK in s), "")


def _quoted(texts: list[tuple[tuple, str]]) -> list[str]:
    """The company's sentences, from the paragraphs with each customer's share.

    Reports say the same in several places, so one sentence for each share is enough. Others about customers and their
    shares are added if they give a number or a year that is not there yet.
    """
    found, seen, done, length = [], set(), set(), 0
    for share, text in texts:
        if share in done:
            continue
        for s in sentences(text):
            said = s.replace(MARK, "").strip()
            # It only introduces a table, is a part of one, or is the second half of a sentence cut by a page break.
            if said.endswith(":") or len(said.split()) < 5 or said[0].islower():
                continue
            tells = set(re.findall(r"\d+(?:\.\d+)?(?=\s?(?:%|percent))|\b20\d\d\b", said))
            if MARK in s:
                done.add(share)
            elif not (ABOUT.search(said) and SOLD.search(said)) or tells <= seen:
                continue
            if said not in found and length + len(said) <= MOST_WORDS:
                found.append(said)
                seen |= tells
                length += len(said)
    return found


def _is_of_the_company(sentence: str, company: str) -> bool:
    """Not of another company that it owns."""
    return all(o.lower() in ITSELF or o.lower() in company.lower() for o in OWNER.findall(sentence))


def _is_for_now(sentence: str, end: date) -> bool:
    """A sentence that names years, but not this one, is about the past. A year to January can have either number."""
    named = set(map(int, re.findall(r"\b20\d\d\b", sentence)))
    return not named or end.year in named or end.month <= 2 and end.year - 1 in named


def _written(paragraphs: list[str], company: str, end: date) -> list[str]:
    """Sentences that give a customer's share without marking it."""
    told: list[str] = []
    seen: set[str] = set()
    parts = [sentences(p) for p in paragraphs]
    beside = [p for p in parts if any(NO_OTHER.search(s) for s in p)]
    for s, sure in [(s, True) for p in beside for s in p] + [(s, False) for p in parts for s in p]:
        shares = set(re.findall(r"\d+(?:\.\d+)?(?=\s?(?:%|percent\b))", s))
        fits = SOLD.search(s) if sure else WRITTEN.search(s) and ALL_SALES.search(s)
        if not fits or not shares - seen or NOT_ALL.search(s):
            continue
        if _is_of_the_company(s, company) and _is_for_now(s, end):
            told.append(s.strip())
            seen |= shares
    return told[:MOST_WRITTEN]


def _says_none(sentence: str, company: str) -> bool:
    """The company says that no customer is a tenth of all its sales."""
    if not NO_ONE.search(sentence) or not SOLD.search(sentence) or NOT_ALL.search(sentence):
        return False
    return _is_of_the_company(sentence, company)


def _company(report) -> str:
    names = [_plain(f) for f in report.iter("ix:nonnumeric") if (f.get("name") or "").endswith(":EntityRegistrantName")]
    return " ".join(names)


def period_of(report, contexts: dict) -> tuple[date, date] | None:
    """The year or the quarter that the report is about."""
    for fact in report.iter("ix:nonnumeric"):
        if (fact.get("name") or "").endswith(":DocumentPeriodEndDate") and fact.get("contextref") in contexts:
            return contexts[fact.get("contextref")]["days"]
    return None


def _named(name: str, near: str, paragraphs) -> str | None:
    if NOBODY.search(name) or GROUP.search(name) or name.lower() in ITSELF:
        return None
    # In a table, the name can be above the number and not beside it.
    return as_written(name, near) or as_written(name, "\n".join(paragraphs()))


def _shares(facts: list[dict], near: str, paragraphs) -> list[dict]:
    """The largest first. The same customer can be given in a sentence and in a table."""
    found = {}
    for f in facts:
        found.setdefault((f["member"], f["percent"]), f)
    out = []
    for f in sorted(found.values(), key=lambda f: -f["percent"]):
        name = spoken(f["member"])
        out.append(
            {
                "percent": f["percent"],
                "name": _named(name, near, paragraphs),
                "group": bool(GROUP.search(name)),
            }
        )
    return out


def read(report, paragraphs) -> dict:
    """`now` and `before` hold each customer's share of sales in percent, and `words` what the company says about it.

    `paragraphs` gives the text of the whole report. It is only asked for when needed, such as to look for a sentence
    that says there is no big customer. Then `none` is true. `before_none` says the same of the year before. If there is
    no such sentence either, `words` can still have a share that the company only writes down and does not mark.
    """
    contexts = contexts_of(report)
    out = {"now": [], "before": [], "words": [], "none": False, "before_none": False, "until": None}
    period = period_of(report, contexts)
    if not period:
        return out
    out["until"] = period[1].isoformat()
    facts = []
    for fact in report.iter("ix:nonfraction"):
        context = contexts.get(fact.get("contextref"))
        # A number that is only in the page's code has no sentence that could explain it.
        if any(e.tag == "ix:hidden" for e in fact.iterancestors()):
            continue
        if not context or not SHARE.search((fact.get("name") or "").rpartition(":")[2]):
            continue
        percent = _percent(fact)
        if percent and _is_a_customers_share(context["about"]):
            part = SEGMENT in context["about"] or bool(PART_OF_SALES.search(context["about"][OF]))
            facts.append((fact, {**context, "percent": percent, "member": context["about"][CUSTOMER], "part": part}))
    kept, words = {"now": [], "before": []}, {"now": [], "before": []}
    spelled: list[str] = []
    said_already: dict[str, dict] = {"now": {}, "before": {}}
    # A quarterly report's own quarter, not the months since the year began.
    length = min((period[1] - period[0]).days, 366)
    quarter = [d for d in ((f["days"][1] - f["days"][0]).days for _, f in facts) if 80 <= d <= 100]
    if length < 340 and quarter:
        length = min(quarter)
    for fact, about in facts:
        start, end = about["days"]
        ago = (period[1] - end).days
        when = "now" if abs(ago) <= 10 else "before" if 350 <= ago <= 380 else None
        if not when or abs((end - start).days - length) > 15:
            continue
        fact.text = MARK + (fact.text or "")
        text = _around(fact)
        fact.text = fact.text[1:]
        if _denied(text) or about["part"] and not _of_all_sales(text):
            continue
        # Monster gives a customer two official names, in two places with the same sentence. That is one customer. But
        # one number can stand for two customers, as in "sales to each of them were 11%" at Hasbro.
        sentence = _marked(text)
        place = [e for e in (fact, *fact.iterancestors()) if e.tag == fact.tag][-1]
        if sentence and said_already[when].setdefault(sentence, place) is not place:
            continue
        kept[when].append(about)
        spelled += [text, _row(fact)]
        words[when].append(((when, about["member"], about["percent"]), text))
    out |= {when: _shares(found, " ".join(spelled), paragraphs) for when, found in kept.items()}
    if out["now"] or out["before"]:
        out["words"] = _quoted(words["now"] + words["before"])
    company = _company(report)
    if out["now"] and not out["words"]:  # the shares are in a table, and a sentence elsewhere can say more
        out["words"] = _written(paragraphs(), company, period[1])
    if out["now"] and not out["before"]:  # "No customers represented 10% or more for 2024", beside this year's share
        year = str(period[1].year)
        out["before_none"] = any(
            _says_none(s, company) and str(int(year) - 1) in s and year not in s for s in out["words"]
        )
    if not out["now"]:
        text = paragraphs()
        said = [s for p in text for s in sentences(p) if _says_none(s, company) and _is_for_now(s, period[1])]
        if said:
            out["none"] = True
            out["words"] = list(dict.fromkeys([min(said, key=len), *out["words"]]))[:3]
        else:
            out["words"] = list(dict.fromkeys([*_written(text, company, period[1]), *out["words"]]))
    return out
