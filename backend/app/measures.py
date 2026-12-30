"""Whether a company's own figures, such as "adjusted EBITDA", still mean the same as a year before.

No rule says what an adjusted profit leaves out, so a company can change it. What it names is compared, and not its
wording: "charges" that become "charges, merger and acquisition costs" are a change, "attributable" that becomes
"available" is none. A report can explain one figure in several places, so all of them count together.
"""

import re

from .sentences import sentences

# What is no figure of the accounting rules, but one of the company's own.
OWN = (
    r"adjusted|non-?GAAP|EBITDA\w*|EBIT|core|organic|identical|comparable|same[- ]store|constant[- ]currency"
    r"|free cash flow|funds from operations|A?FFO|cash earnings|net debt|leverage ratio"
)
VERB = r"(?:as|is|are|represents?|excludes?)\b"
# "gross profit, non-GAAP" and "adjusted EBITDA (loss)" are names too.
NAME = (
    rf"(?P<name>(?:[\w&'’/-]+ |\([\w ]+\) ){{0,5}}?(?:{OWN})\b"
    rf"(?:,? (?!{VERB})[\w&()'’/-]+){{0,6}}?)"
)
START = r"^\W*(?:\(\w\)\W*)?(?:our |the )?"
SAYS = [
    re.compile(rf"\b(?:define|calculate|compute)s? (?:our |its |the )?{NAME},? (?:as|by|to exclude|excluding)\b", re.I),
    re.compile(rf"{START}{NAME},? (?:is|are) (?:[\w-]+ ){{0,8}}?(?:defined|calculated|computed) (?:as|by)\b", re.I),
    re.compile(rf"{START}{NAME} (?:represents?|excludes?|means)\b", re.I),
    re.compile(r"^\W*We (?:include|exclude) (?=.*\b(?P<name>(?:identical|comparable|same[- ]store) sales))", re.I),
]
CUT = re.compile(
    r"[,;:•]|\((?:[ivx]+|[a-z\d])\)|\b(?:and|or|plus|minus|less|excluding|including|such as|as well as|adjusted for)\b",
    re.I,
)
BRACKETS = re.compile(r"\((?![ivx]+\)|[a-z\d]\))[^()]*\)|[\"“”]")
# "restructuring charges, which primarily include severance" explains one thing, and names no second one.
WHICH = re.compile(r",? which\b[^;•]*(?=[;•]|$)")
WORD = re.compile(r"\b[a-z][a-z'’-]+")
# Words that say how something is counted, and not what is counted.
PLAIN = set(
    """a an the of in on to for from by with at as is are was were be been that this these those which it its our we us
    their they not no nor such each any all both other others certain various related relating associated attributable
    available applicable respective same total net gross amount amounts expense expenses cost costs charge charges
    income loss losses gain gains item items earnings before after per share shares basis company corporation inc
    consolidated financial measure measures defined define calculated calculate represents represent excludes exclude
    excluded includes include included excluding including adjusted adjustment adjustments adjust non-gaap gaap ebitda
    previously further connection earned incurred week weeks revenue revenues
    remove impact impacts effect effects straight-line straight-lining common stockholders shareholders primarily
    purchase acquire provided used using activities year years period periods fiscal quarter quarters statement
    statements below above following described discussed note notes see presented reported if when where also only
    """.split()
)


# EBITDA is these four by its name. A definition can name it, or spell it out.
SPELLED = ("interest", "taxes", "depreciation", "amortization")
LONGEST = 6  # words in the name of a thing


def _stem(word: str) -> str:
    word = word.replace("’", "'").removesuffix("'s")
    return re.sub(r"(?:ations?|ates?|ments?|ings?|ed|es|s|e)$", "", word)


def _content(item: str) -> frozenset[str]:
    return frozenset(_stem(w) for w in WORD.findall(item.lower()) if w not in PLAIN)


def _items(body: str) -> dict[frozenset[str], str]:
    """What a definition names, one by one."""
    found = {}
    body = BRACKETS.sub(" ", body)
    for part in CUT.split(WHICH.sub(" ", body) if "•" in body else body):
        words = re.sub(
            r"^(?:which|that) (?:includes?|is|are) (?:our )?", "", " ".join((part or "").split()).strip(" .")
        )
        words = re.sub(r" of \$[\d.,]+.*$", "", words)  # "initiatives of $11 million"
        if (key := _content(words)) and not re.fullmatch(r"[A-Z][a-z]+", words):  # a town, or the start of a sentence
            found.setdefault(key, words)
    if re.search(r"\bEBITDA\b", body):
        for word in SPELLED:
            found.setdefault(_content(word), word)
    return found


def _key(name: str) -> str:
    return " ".join(
        w
        for w in re.sub(r"\([^)]*\)|[^\w -]", " ", name.lower()).split()
        if w not in ("our", "the", "a", "also", "consolidated")
    )


def definitions(paragraphs: list[str]) -> list[dict]:
    """Every sentence that says what one of the company's own figures is, with the list that follows a colon."""
    found = []
    for i, paragraph in enumerate(paragraphs):
        for s in sentences(paragraph):
            if len(s) > 2500 or not (m := next((m for p in SAYS if (m := p.search(s))), None)):
                continue
            if re.search(r"^we\b|\b(?:measures|that)$", m["name"], re.I):
                continue  # "we present certain non-GAAP financial measures that exclude" is about all of them
            whole = s
            if s.endswith(":"):
                for more in paragraphs[i + 1 : i + 25]:
                    if not re.match(r"[•*●▪-]|\(", more) and not more.endswith(";"):
                        break
                    whole += " " + more
            found.append(
                {
                    "name": re.sub(r"\(\d\)|,? which$", "", " ".join(m["name"].split())),
                    "key": _key(m["name"]),
                    "sentence": whole,
                    "items": _items(whole[m.end() :]),
                }
            )
    return found


def _missing(items: dict, others: list[frozenset[str]]) -> list[str]:
    """What is named here and nowhere there. Half of its words are enough, so that other wording is no change."""
    return [text for key, text in items.items() if not any(2 * len(key & o) >= len(key) for o in others)]


def _pair(of: dict, others: list[dict]) -> dict:
    """The explanation of the same figure that names the most of the same things."""
    return max(others, key=lambda d: len(of["items"].keys() & d["items"].keys()) / (len(d["items"]) or 1))


def _shown(items: list[str]) -> list[str]:
    """Only what is short enough to stand as a name. The sentences say the rest."""
    return [i for i in items if len(i.split()) <= LONGEST]


def changed(now: list[str], before: list[str]) -> list[dict]:
    """The company's own figures that count something else than before. Both are the paragraphs of a report."""
    new, old = definitions(now), definitions(before)
    found = []
    for key in dict.fromkeys(d["key"] for d in new):
        ours, theirs = [d for d in new if d["key"] == key], [d for d in old if d["key"] == key]
        a, b = ({k: v for d in ds for k, v in d["items"].items()} for ds in (ours, theirs))
        added, gone = _missing(a, list(b)), _missing(b, list(a))
        # If less than half is the same, these are two figures with one name, or a sentence was cut wrongly.
        if not added and not gone or 2 * len(added) > len(a) or 2 * len(gone) > len(b) or len(a) - len(added) < 2:
            continue
        if added and gone and len(added) + len(gone) > 2:
            continue  # mostly one thing under two names, such as "reimbursed" and "other" costs at Hilton
        pairs = [(d, _pair(d, theirs)) for d in ours if set(added) & set(d["items"].values())]
        told = [old["sentence"] for _, old in pairs]
        pairs += [
            (_pair(d, ours), d) for d in theirs if set(gone) & set(d["items"].values()) and d["sentence"] not in told
        ]
        found.append(
            {
                "name": re.sub(r"^(?:because|while|although|these|this|such) | also$", "", ours[0]["name"], flags=re.I),
                "added": _shown(added),
                "gone": _shown(gone),
                "pairs": list(dict.fromkeys((n["sentence"], o["sentence"]) for n, o in pairs)),
            }
        )
    return found
