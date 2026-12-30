"""What a company said in praise of itself a year ago, and no longer says.

"The leader in online therapy" that becomes "a leading provider" is a small change of words and a large one of meaning.
Only what a company says about itself counts, and only when it is gone from the whole new report, not just from the
place where it was. Why it is gone is never claimed.
"""

import html
import re

from .sentences import sentences

# A place ahead of others. "World-class" and the like claim nothing that could be lost.
MARKET = (
    r"(?:market|industry|category|global|world(?:['’]s)?|national|nation['’]s|technology|innovation|cost"
    r"|recogni[sz]ed|clear|undisputed)"
)
FIELD = r"(?:(?!in\b|of\b|to\b)[\w'’&-]+ ){0,4}?"
MOST_OF_ALL = r"most (?:trusted|recogni[sz]ed|popular|valuable|advanced|innovative|respected|loved)\b"
ALONE = r"number one|No\. 1|dominant|unmatched|unparalleled|unrivall?ed"
FIRST = re.compile(  # "the leader in online therapy", "the largest", "number one"
    rf"\bthe {FIELD}leader (?:in|for|of)\b"
    rf"|\b(?:the|world['’]s|nation['’]s) {FIELD}(?:leader|leading|premier|largest|fastest)\b"
    rf"|\b(?:{ALONE})\b|#1|\bthe {MOST_OF_ALL}",
    re.I,
)
PRAISE = re.compile(
    rf"\b{MARKET}[- ]lead(?:er|ers|ing|ership)\b|\b(?:an?|the|as) {FIELD}leaders? (?:in|for|of)\b"
    rf"|\bleadership position|\b(?:leading|largest|fastest|premier|{ALONE})\b|#1|\b{MOST_OF_ALL}"
    r"|\b(?:an?|the|as) (?:(?!we\b)\w+ )?pioneers?\b|\bwe pioneered\b"
    r"|\bcompetitive advantages?\b",
    re.I,
)
ONE_OF = re.compile(
    r"\bone of (?:the|our)(?: [\w'’-]+){0,3} (?:leading|leaders|largest|fastest|premier|most \w+)\b", re.I
)
KINDS = ("lead", "largest", "fastest", "premier", "pioneer", "advantage")
SELF = re.compile(r"\b(?:[Ww]e|WE|[Oo]ur|OUR|us|ourselves)\b|\b[Tt]he [Cc]ompany(?:['’]s)?\b")  # and not "US"
# "In partnership with TerraCycle, a leader in recycling"
PARTNER = re.compile(r"\b(?:with|by|from|to|of|at) (?:[A-Z][\w&.'’-]+ ?)+(?:\([^)]*\))?, (?:an?|the|one) ")
# A warning, a plan or a purchase that was news a year ago is no claim about how good the company is.
NO_CLAIM = re.compile(
    r"\b(?:adverse\w*|may|might|could|would|risks?|completed|acquired|goals?"
    r"|(?:striv\w+|aspir\w+|aim\w*|seek\w*|want) to (?:be|become)|to (?:be|become) an? (?:\w+ ){0,3}leader)\b",
    re.I,
)
# "Leading Change", a course, and "2024 Most Innovative Companies", a list
TITLE = re.compile(r"(?<=[a-z\d] )(?:Leading|Most \w+) [A-Z]\w+|[“\"]Leading [A-Z]\w+")
# "Sharing data for competitive advantage" claims nothing yet, and "it gives us a competitive advantage" does.
HAS_EDGE = re.compile(
    r"\bour (?:\w+ ){0,3}competitive advantages?\b|\bcompetitive advantage is\b"
    r"|\b(?:provides?|gives?|offers?|creates?|have|has|is|are)\b[^,;.]{0,40}\bcompetitive advantages?\b",
    re.I,
)
# An award belongs to its year. It only tells something if the new report names a lesser one.
AWARD = re.compile(
    r"\b(?:recogni\w+|ranked|named|awarded|voted|rated)\b.*\b20\d\d\b|\b20\d\d\b.*\b(?:recogni\w+|ranked|named)\b", re.I
)
ITSELF = re.compile(
    r"\b(?:lead(?:ers?|ing|ership)|largest|fastest|premier|pioneer\w*|dominant|unmatched|unparalleled|unrivall?ed|most)\b",
    re.I,
)
# Praise for a manager's old employer, for a partner or a supplier, and a list of the company's own things by size.
OTHERS = re.compile(
    r"\b(?:Mr|Ms|Mrs|Dr)\.|\bs?he (?:is|was|has|also)\b"
    r"|\b(?:served|serves|joined|joining|appointed|employed) (?:as|by|at|the|our)\b"
    r"|\b(?:competitors?|customers?|suppliers?|clients?|partners?|organi[sz]ations?) (?:include|are|is|such as)\b"
    r"|\b(?:these|those|portfolio) companies (?:are|include)\b|\bleading (?:them|you|us|customers|users)\b"
    r"|\bleading (?:\w+ologists|experts|scientists|researchers|universities|institutions)\b"
    r"|\blargest (?:companies|categor\w+|industr\w+ sectors)\b|\blargest\b[^.;]{0,40}\bto date\b"
    r"|\bleading (?:organi[sz]ation for|causes?|to|up to|indicators?)\b|\bleading[- ]edge\b"
    r"|\bleading [\w-]*-?generating\b"
    r"|\b(?:with|from|by|via|other|many|the world['’]s) leading\b"
    r"|\b(?:our|its|the company['’]s) (?:\w+ )?(?:largest|fastest|most)\b|\bone of (?:its|our) (?:largest|fastest)\b"
    r"|\b(?:most \w+|largest|leading) (?:\w+ )?of (?:our|its)\b|\binvest\w*\b[^.;]{0,140}\bleading\b"
    r"|\bmost popular (?:\w+ )?(?:devices|browsers|platforms|languages)\b"
    r"|\blargest (?:customers?|shareholders?|stockholders?|and most|sources?|shares?|portions?|expenses?)\b",
    re.I,
)
WORD = re.compile(r"[a-z][a-z']+")
SMALL = set(
    """the a an of in and to for is are be was were we our us that with by as on at from it its which this these those
    have has had company also more than most one can will their they them not or such other all through across
    including into within both each any""".split()
)
POSITION = re.compile(
    r"\b(?:market |industry )?leadership position\b|\bmarket[- ]lead(?:er|ership)\b|\bleading market position\b", re.I
)
FIELD_OF = re.compile(r"\bleaders? (?:in|for|of) ((?:[\w'’&-]+ ?){1,6})", re.I)
ANY_FIELD = {"industry", "market", "category", "global", "world", "space", "field", "area", "united", "state"}
SAME = 4  # words, besides the praise, that two sentences share when they say the same
MOST = 6
CORE = 7  # words of a claim that are looked for in older reports
BLOCK_END = re.compile(r"</(?:p|div|li|tr|td|h[1-6])>|<br\s*/?>", re.I)


def _name(company: str) -> str:
    """How a company calls itself inside its report: the first word that is a name."""
    words = [w for w in re.findall(r"[\w'’&.-]+", company) if w.lower() not in ("the", "inc", "corp")]
    return words[0].strip(".,") if words else ""


def _praise(sentence: str) -> set[str]:
    """The kinds of praise in a sentence, and "first" if it claims a place that only one company can have."""
    words = [m[0].lower() for m in PRAISE.finditer(sentence)]
    found = {next((k for k in KINDS if k in w), w) for w in words}
    return found | ({"first"} if found and FIRST.search(ONE_OF.sub(" ", sentence)) else set())


def core(sentence: str) -> str | None:
    """The few words that make the claim, to look for in older reports. The rest of a sentence changes every year."""
    found = FIRST.search(sentence) or PRAISE.search(sentence)
    if not found:
        return None
    start = found.start()
    if article := re.search(r"\b(?:an?|the) $", sentence[:start], re.I):
        start = article.start()
    # Up to the next pause. The full stops in "U.S." are none.
    said = re.split(r"[,;:()“”\"]|[.!?](?= [A-Z]|$)| [-–—] ", sentence[start:])[0]
    # The search misses words with an apostrophe, so of "the world's largest maker of anvils" the end is kept.
    runs = [run.split() for run in re.split(r"\S*\w['’]\S*", said)]
    words = runs[0] if len(runs[0]) > 1 else max(runs, key=len)
    if cut := next((i for i, w in enumerate(words) if i > 1 and w.lower() in ("with", "by", "that", "which")), None):
        words = words[:cut]  # what follows is a number that changes every year
    words = words[: max(CORE, len(found[0].split()))]
    while words and words[-1].lower() in SMALL:
        words.pop()
    return " ".join(words) if len(words) > 1 else None


def _words(sentence: str) -> set[str]:
    """What a sentence is about: its words without the praise itself, and "stores" is the same as "store"."""
    words = (
        w.removesuffix("'s").rstrip("s") for w in WORD.findall(ITSELF.sub(" ", sentence).lower().replace("’", "'"))
    )
    return {w for w in words if w not in SMALL and len(w) > 2}


def everywhere(page: str) -> list[str]:
    """Every sentence with praise in the whole report, whoever it is about."""
    page = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", page)
    text = html.unescape(re.sub(r"<[^>]+>", "", BLOCK_END.sub("\0", page)))
    blocks = (" ".join(b.split()) for b in text.split("\0"))
    return list(dict.fromkeys(s for b in blocks if PRAISE.search(b) for s in sentences(b) if PRAISE.search(s)))


def _claims(sentence: str) -> bool:
    """Whether a sentence claims a place ahead of others, for the company itself."""
    sentence = TITLE.sub(" ", sentence)
    if not (kinds := _praise(sentence)) or any(p.search(sentence) for p in (OTHERS, NO_CLAIM, PARTNER)):
        return False
    return kinds != {"advantage"} or bool(HAS_EDGE.search(sentence))


def said(paragraphs: list[str], company: str) -> list[str]:
    """The sentences in which a company praises itself."""
    own = _name(company)
    found = []
    for s in (s for p in paragraphs for s in sentences(p)):
        about = SELF.search(s) or own and re.search(rf"\b{re.escape(own)}\b", s, re.I)
        if about and len(s) < 700 and _claims(s):
            found.append(s)
    return list(dict.fromkeys(found))


def _fields(sentence: str) -> set[str]:
    """What a sentence says that somebody leads in."""
    return {w for m in FIELD_OF.finditer(sentence) for w in _words(m[1])} - ANY_FIELD


def _still(sentence: str, others: list[str]) -> bool:
    """Whether some sentence of the new report still claims as much, in whatever words.

    "A leading provider" is less than "the leader". A bare "leadership position" is the same one wherever it stands.
    """
    praise, words = _praise(sentence), _words(sentence)
    first = "first" in praise
    bare = bool(POSITION.search(sentence))
    fields = _fields(sentence)
    for o in others:
        its = _praise(o)
        if not (praise - {"first"}) & its or first and "first" not in its:
            continue
        shared, least = len(words & _words(o)), min(len(words), len(_words(o)))
        if (
            shared >= min(SAME, len(words))
            or shared >= 2
            and 3 * shared >= least
            or bare
            and POSITION.search(o)
            or fields & _fields(o)
        ):
            return True
    return False


def _instead(sentence: str, others: list[str]) -> str | None:
    """What the new report says about the same thing, if anything."""
    words = _words(sentence)
    best = max(others, key=lambda o: len(words & _words(o)) / (len(words | _words(o)) or 1), default=None)
    if best is None or len(words & _words(best)) < SAME or 3 * len(words & _words(best)) < len(words):
        return None
    return best


def gone(before: list[str], now: list[str], praised_now: list[str], company: str) -> list[dict]:
    """Praise that is in the older text and nowhere in the new report. `before` and `now` are paragraphs."""
    new = [s for p in now for s in sentences(p)]
    kept = {s.lower() for s in new}
    out = []
    for s in said(before, company):
        if s.lower() not in kept and not _still(s, [*praised_now, *new]):
            instead = _instead(s, new)
            if (instead or not AWARD.search(s)) and not _still(s, [b["before"] for b in out]):  # each claim once
                out.append({"before": s.lstrip("•*● "), "now": instead, "first": "first" in _praise(s)})
    return sorted(out, key=lambda b: not b["first"])[:MOST]
