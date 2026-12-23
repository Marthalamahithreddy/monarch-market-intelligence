"""Sorts a company's description, which arrives as one long paragraph, into a summary, a few facts and topics.

The wording stays Yahoo's. A sentence that fits no topic is listed with the products, not dropped.
"""

import re

OFFERS, PARTS, BRANDS, SALES, PLACES, PARTNERS = (
    "Products and services",
    "Divisions",
    "Brands",
    "Customers and sales",
    "Where it operates",
    "Partners",
)
ORDER = (OFFERS, PARTS, BRANDS, SALES, PLACES, PARTNERS)

# After "Inc." or "U.S." a new sentence starts only with one of these, or with the company's own name.
OPENERS = set("The It Its In Further Furthermore Additionally Moreover This These As Since".split())
SHORTENED = re.compile(
    r"(?:\b(?:Inc|Corp|Co|Cos|Ltd|Bros|St|Mr|Dr|Jr|No|Nos|vs|Intl|plc|PLC)|(?<!/)\b(?:[A-Za-z]\.)*[A-Za-z])\.$"
)

SUBJECT = re.compile(
    r"^(?:(?:In addition|Further|Furthermore|Additionally|Moreover),? )?"
    r"(?:the (?:company|firm)|it)(?: also| primarily)? "
    r"(?!also |primarily |is |are |was |were |has |had |have |does |did )(?=[a-z])",
    re.I,
)
JOINING = re.compile(r"^(?:In addition|Further|Furthermore|Additionally|Moreover),? ")
VERB = re.compile(
    r"^(?:acquires|builds|conducts|creates|delivers|designs|develops|distributes|engages|explores|franchises|generates|holds|"
    r"installs|invests|involved|leases|licenses|maintains|makes|manages|manufactures|markets|offers|operates|originates|owns|"
    r"processes|produces|provides|publishes|purchases|refines|rents|retails|sells|serves|services|stores|supplies|supports|"
    r"transmits|transports|underwrites|writes)\b",
    re.I,
)
SEGMENT = re.compile(
    r"^(?:The company's|The|Its|Our) (?P<name>[A-Z0-9][^.;:]{0,90}?) "
    r"(?:reportable |business |operating )?segment(?: also)? (?=[a-z])"
)
SAME_SEGMENT = re.compile(r"^(?:In addition, )?(?:this|the) segment(?: also)? (?=[a-z])", re.I)
PLACE = (
    r"(?:the |various |over |approximately |more than |\d)?"
    r"(?:United|U\.S|North|South|Latin|Central|Eastern|Western|Asia|Europe|Americas|Africa|"
    r"Middle|Canada|China|Mexico|Japan|India|Australia|[\w,]+ (?:countries|states))"
)
TOPICS = (
    (
        PARTS,
        re.compile(
            r"\b(?:operates|organized|operating|reports|conducts \w+ \w+) (?:through|in|under|into)\b"
            r".{0,250}\bsegments?\b",
            re.I,
        ),
    ),
    (
        PARTNERS,
        re.compile(r"\b(?:collaborat\w+|partnerships?|alliance|joint venture|agreement) (?:\w+ ){0,3}with\b", re.I),
    ),
    (BRANDS, re.compile(r"^(?:\w+ ){1,8}?its [^;]{0,80}? under (?:the |its |various |\w+ ).*\bbrand", re.I)),
    (PLACES, re.compile(rf"^(?:has (?:operations|offices) in|operates (?:primarily )?in|operates \S+ \S+ in) {PLACE}")),
    (
        SALES,
        re.compile(
            r"^(?:primarily )?serves\b|^Its customers\b"
            r"|^(?:\w+,? ){1,6}?its (?:[^;]{0,120}?) (?:to|through|via|directly) ",
            re.I,
        ),
    ),
)

FORMER = re.compile(
    r"^.{0,90}?was (?:formerly|previously) known as (?P<old>.+?)"
    r"(?: and changed its name to .+?(?: in (?P<when>(?:[A-Z][a-z]+ )?\d{4}))?)?\.?$"
)
BEGAN = re.compile(r"\bwas (?P<how>founded|incorporated|established|formed) in (?P<year>\d{4})\b")
BASED = re.compile(r"\b(?:headquartered|based) in (?P<place>[A-Z][^.;]*(?:\.[A-Z]\.?)?[^.;]*)\.$")
ENDING = re.compile(
    r"^.{0,90}?was (?:founded|incorporated|established|formed) in \d{4}(?: in [A-Z][\w ]+?)?"
    r"(?: and (?:is|was) incorporated in [A-Z][\w ]+?)?(?: and is (?:headquartered|based) in [^;]+)?\.$"
    r"|^.{0,90}? is (?:headquartered|based) in [^;]+\.$"
)


def sentences(text: str, name: str = "") -> list[str]:
    own = name.split()[0].rstrip(",") if name.split() else ""
    out, start = [], 0
    text = " ".join(text.replace("\x96", "\u2013").split())
    for stop in re.finditer(r"[.!?] (?=[\"“]?([A-Z0-9][\w'’&-]*))", text):
        piece = text[start : stop.start() + 1]
        if SHORTENED.search(piece) and stop[1] not in OPENERS and stop[1] != own:
            continue
        out.append(piece)
        start = stop.end()
    return [*out, text[start:]] if text[start:] else out


def _unstopped(sentence: str) -> str:
    """Without its full stop, unless that belongs to a last word such as "Inc."."""
    return sentence if SHORTENED.search(sentence) else sentence.rstrip(".")


def _capital(text: str) -> str:
    """Leaves names such as iPhone alone."""
    first = re.match(r"[\w-]+", text)
    return text[0].upper() + text[1:] if first and first[0].islower() else text


def items(sentence: str) -> list[str]:
    """One long list with semicolons becomes one line for each part."""
    parts, depth, piece = [], 0, ""
    for c in _unstopped(sentence):
        depth += (c == "(") - (c == ")")
        if c == ";" and depth <= 0:
            parts.append(piece)
            piece = ""
        else:
            piece += c
    parts = [re.sub(r"^(?:and|as well as)(?: also)? ", "", p.strip()) for p in [*parts, piece]]
    offered = re.sub(r"^(?:offers|provides) (?!and |its |to |for )", "", parts[0], flags=re.I)
    if offered == parts[0] and not all(VERB.match(p) for p in parts):
        return [_capital(_unstopped(sentence))]  # the parts mean little without the words before them
    parts[0] = offered
    return [_capital(p) for p in parts if p]


def _full_name(label: str, text: str) -> str:
    """`FoA` is written out once, as `Family of Apps (FoA)`."""
    if " " in label:
        return label
    known = re.search(rf"((?:[A-Z][\w&'-]*|and|of|&|,)(?: (?:[A-Z][\w&'-]*|and|of|&))*) \({re.escape(label)}\)", text)
    return re.sub(r"^(?:and|of|&|,) ", "", known[1]) if known else label


def _division(sentence: str, listed: str) -> re.Match | None:
    """Some descriptions leave out the word "segment", so then the name must be one already listed."""
    word = r"[A-Z][\w&',-]*"
    bare = re.match(rf"^(?:The|Its) (?P<name>{word}(?: (?:&|and|of|{word}))*)(?: also)? (?=[a-z])", sentence)
    return SEGMENT.match(sentence) or (bare if bare and bare["name"] in listed else None)


def sort(text: str | None, name: str = "", fund: bool = False) -> dict | None:
    """The summary sentence, what the closing sentences say about its history, and the rest by topic.

    The American state it is registered in is left out."""
    if not text or not text.strip():
        return None
    lead, *rest = sentences(text, name)
    facts = {"began": None, "year": None, "base": None, "former": None, "renamed": None}
    if fund:
        return {"lead": lead, **facts, "topics": [{"label": None, "items": rest}] if rest else []}
    topics: dict[str, list[str]] = {}
    divisions: dict[str, list[str]] = {}
    current, listed = None, ""
    for s in rest:
        if former := FORMER.match(s):
            old = former["old"] + "."
            facts |= {"former": old if SHORTENED.search(old) else former["old"], "renamed": former["when"]}
            continue
        if ENDING.match(s):
            if began := BEGAN.search(s):
                facts |= {"began": began["how"], "year": int(began["year"])}
            if based := BASED.search(s):
                facts["base"] = based["place"]
            continue
        if segment := _division(s, listed):
            current = _full_name(segment["name"], text)
            divisions.setdefault(current, []).extend(items(s[segment.end() :]))
            continue
        if current and (same := SAME_SEGMENT.match(s)):
            divisions[current].extend(items(s[same.end() :]))
            continue
        plain = JOINING.sub("", SUBJECT.sub("", s))
        label = next((label for label, pattern in TOPICS if pattern.search(plain)), OFFERS)
        listed += s if label == PARTS else ""
        topics.setdefault(label, []).extend(items(plain) if label == OFFERS else [_capital(_unstopped(plain))])
    out = []
    for label in ORDER:
        if label in topics:
            out.append({"label": label, "items": topics[label]})
        if label == PARTS:
            out += [{"label": k, "items": v} for k, v in divisions.items()]
    return {"lead": lead, **facts, "topics": out}
