"""One line per fact for each new passage of a report, and which passages come first.

A line is always the company's own sentence, never a summary. Fixed rules choose it: a sentence scores more if it
says that something happened, on a serious subject, with an amount or a new date, and less if it warns, explains or
points elsewhere. Nothing is left out: a passage that only warns, or only repeats another one, is marked as such, and
the page folds it away.
"""

import math
import re
from datetime import date

from .reading import LEGAL
from .sentences import sentences

WORTH_A_LINE = 4.5  # a second, third or fourth sentence of a passage needs this score to get a line too
MOST_LINES = 4
GENERAL = -3  # a passage whose best sentence scores less mostly warns or explains
CUT = 30  # words of a sentence that are shown before the passage is opened
A_FEW = 4  # words. Fewer are not worth cutting off
ALIKE = 0.6  # share of words two sentences have in common to count as saying the same


def _any(words: str) -> re.Pattern:
    return re.compile(words, re.I)


OFFICER = r"chief (?:executive|financial|operating) officer|\bCEO\b|\bCFO\b|chair(?:man|woman)?\b|president\b"
GOVERNMENT = (
    r"(?:FTC|Federal Trade Commission|Department of Justice|DOJ|SEC\b|Securities and Exchange Commission"
    r"|U\.?S\.? Attorney|Attorneys? General|grand jury|Public Prosecutor|Department of Commerce|BIS\b|OEE\b|FDA"
    r"|States? of [A-Z]|(?:\w+ )?states (?:joined|filed|intervened)|European Commission|CMA\b|EPA\b)"
)
# What a sentence reports, and how much that weighs. The first that fits counts.
KINDS = [
    (
        "accounts",
        9,
        _any(
            r"\brestate(?:d|ment of)\b.{0,80}(?:financial|statements|results)"
            r"|(?:financial statements|statements).{0,120}\b(?:restated|relied (?:up)?on)|material weakness"
            r"|going concern|not (?:be|been) effective|unsupported (?:manual )?journal"
            r"|accounting (?:irregularit|error)|chapter 11|bankruptcy (?:petition|protection)"
            r"|event of default (?:occurred|exist)|covenant waiver|waivers?.{0,60}covenant"
            r"|not in compliance with.{0,60}covenant|delist"
        ),
    ),
    (
        "leadership",
        8,
        _any(
            r"accepted .{0,40}\bresignation\b|\breinstated (?:Mr|Ms|Mrs|Dr)\b"
            rf"|(?:{OFFICER}|director\b|chief accounting officer).{{0,160}}\b(?:resign|step(?:ped|s|ping)? down|depart"
            r"|terminated|retire[ds]?\b|removed|appointed|succeed|no longer|transition)"
            r"|\b(?:resign(?:ed|ation)|stepp(?:ed|ing) down|appointed|succeed|no longer an employee)"
            rf".{{0,160}}(?:{OFFICER}|director)"
        ),
    ),
    (
        "investigation",
        8,
        re.compile(  # with capitals, because of the names of authorities
            r"\bindict|subpoena|civil investigative demand|criminal (?:charge|complaint)"
            r"|(?:completed|conducted|commenced|opened|initiated) an? (?:\w+ )?investigation"
            r"|the investigation (?:was|concluded|did not find)"
            rf"|{GOVERNMENT}.{{0,120}}\b(?:filed (?:a |an )?(?:\w+ )?(?:complaint|lawsuit|suit|action)|sued|intervened"
            r"|joined|penalt|enjoin|Second Request|Complete Response|CRL\b)"
        ),
    ),
    (
        "dividend",
        8,
        _any(
            r"\bdividends?\b.{0,160}\b(?:reset|suspend|reduc|eliminat|discontinu|determined not to|not to declare|cut\b"
            r"|lower)|\b(?:reset|suspend(?:ed)?|reduced?|eliminated?|discontinued?|determined not to|cut)\b.{0,80}"
            r"\b(?:quarterly |cash |regular )*dividends?"
        ),
    ),
    (
        "breakup",
        7,
        _any(
            r"\b(?:the separation|separat(?:e|ing) (?:our|the|its) (?:company|business)|spin-?off"
            r"|split.{0,30}(?:companies|compan)|two independent|strategic (?:review|alternatives)|rights agreement"
            r"|poison pill|hostile|unsolicited|proxy contest)"
        ),
    ),
    (
        "loss",
        7,
        _any(
            r"\bimpairments?\b|\bwrit(?:e|ten|ing)[- ]?(?:off|down)s?\b|reach-forward loss"
            r"|\bloss(?:es)? on (?:debt )?(?:extinguishment|classified|the disposal|sale)"
            r"|recognized (?:a |an )?(?:\w+ )?(?:loss|losses)\b|termination fees"
            r"|\bnet income\b.{0,60}\b(?:down|decreased|declined)|\bnet loss\b"
        ),
    ),
    (
        "trade",
        4,
        _any(
            r"\bIEEPA\b|International Emergency Economic Powers|\btariffs? .{0,80}Supreme Court"
            r"|Supreme Court.{0,80}tariff"
        ),
    ),
    (
        "ruling",
        5.5,
        _any(
            r"\b(?:jury|verdict|court of appeals|circuit|supreme court|tribunal|\bCAT\b|court|judge)\b.{0,160}"
            r"\b(?:reversed|reversing|reverse|affirmed|reached|awarded|issued (?:a|an) (?:decision|opinion|ruling)"
            r"|ruled|struck|found|vacated|denied the (?:company|defendant)|dismissed|revived|granted final)|\bverdict\b"
            r"|settlement agreement|agreed to (?:settle|pay)"
            r"|\bsettled\b(?! in (?:cash|shares)).{0,80}\b(?:litigation|lawsuits?|claims?|action|matter)"
        ),
    ),
    (
        "lawsuit",
        5,
        _any(
            r"class action|derivative(?:ly| action| lawsuit| complaint| suit)|plaintiffs?.{0,30}(?:assert|seek)"
            r"|\blawsuits?\b|\bfiled (?:a |an )?(?:\w+ ){0,3}(?:complaint|suit|petition|action)|alleg(?:es|ing|ed)"
        ),
    ),
    (
        "deal",
        5.5,
        _any(
            r"\b(?:complet|clos|consummat|enter|announc|agree|acquir|sold|divest|purchas)\w*\b.{0,140}"
            r"\b(?:acqui(?:re|red|sition|ring)|merger|divest\w*|sale of (?:our|the|its)|business combination"
            r"|(?:shares|stake|interests?) (?:of|in))|\bacquired\b"
        ),
    ),
    (
        "customers",
        5,
        _any(
            r"\b(?:customers?|contracts?|programs?|sales|purchases)\b.{0,140}\b(?:terminat(?:ed|ion)|cancel\w*"
            r"|reduced (?:its|their)|discontinued|declined|lost\b)|\b(?:terminat(?:e|ed|ion)|cancel\w*)\b.{0,60}"
            r"\b(?:contracts?|programs?|production|deliver\w+|supply|distribution)|reduced its purchase|take-or-pay"
            r"|customer deposits|customer agreements.{0,60}deposits"
        ),
    ),
    (
        "jobs",
        5,
        _any(
            r"workforce|restructuring|layoff|severance|reduction in force|plant clos"
            r"|clos(?:e|ure) (?:of )?(?:our|the|its) .{0,40}(?:plant|facility|factory)"
        ),
    ),
    ("trade", 4, _any(r"\btariffs?\b|export control|export licen")),
    (
        "debt",
        2.5,
        _any(r"\bnotes\b|\bloan|credit (?:agreement|facility)|borrow|indebtedness|commercial paper"),
    ),
]
NAMED = [(name, words) for name, _, words in KINDS]
GRAVE = ("accounts", "leadership", "investigation", "dividend")  # rarely routine, so other marks count less
UNFINISHED = ("accounts", "leadership", "investigation")  # what a later sentence can undo

# Happens to every company
ROUTINE = _any(
    r"\bFASB\b|accounting standards? update|\bASU\b|OBBBA|One Big Beautiful|Pillar Two|deferred tax|tax rate"
    r"|valuation allowance|interest rate swap|capped call|commitment fee|upfront fees?|financing costs"
    r"|matur(?:es|ity date|ities)|in accordance with (?:its|their) terms|\bASC \d|amortiz|unrecognized tax"
    r"|answer(?:ed)? and counterclaims|lead (?:plaintiff|counsel)"
    r"|filed (?:its|their|a|an) (?:\w+ ){0,3}(?:motions?|brief|answer|repl\w+|petition|opposition|amended complaint)"
    r"|\bmoved (?:for|to)|motion to (?:stay|transfer|consolidat)|oral argument|scheduling order|hearing"
    r"|(?:were|was|been) consolidated|consolidated (?:with|into|the cases)|stayed\b|transferred the case|with prejudice"
    r"|deconsolidat|cost of sales as a|sustainab|assessed using|quantitative approach|qualitative approach"
)
OTHERS = _any(
    r"\bfor example, (?!we|our|in|on|the company)[A-Z]\w+ (?:acquired|announced)|competitors? (?:have|has|acquired)"
    r"|acquired by|industry"
)
HAPPENED = _any(
    r"\b(?:recorded|recognized|received|filed|unsealed|entered into|completed|acquired|announced|decided|determined"
    r"|reset|suspended|terminated|settled|reversed|reversing|denied|granted|affirmed|issued|reached|awarded|resigned"
    r"|appointed|stepped down|paused|joined|intervened|concluded|identified|remediated|sold|closed|repaid|reduced"
    r"|declined|decreased|increased|incurred|includes?|resulted|agreed|authorized|launched|found|named|notified|accrued"
    r"|paid|enacted|imposed|adopted|was|were|is no longer|has been|have been|implementing)\b"
)
MAYBE = re.compile(r"\b(?:may(?! \d{1,2},| 20\d\d)|could|might|would|can|cannot|if)\b|^If\b")
USUALLY = _any(
    r"\b(?:in the past|historically|from time to time|have been subject|often|typically|generally|periodically"
    r"|frequently|sometimes|companies (?:that|in|like)|many companies|at any time|any (?:such|of these)"
    r"|(?:is|are) (?:recorded|recognized) (?:when|if|as)|for example,? (?:if|when))\b"
)
ELSEWHERE = _any(
    r"^(?:refer to|see|for (?:more|additional|further)|please|as (?:described|discussed))\b"
    r"|\b(?:refer to|see) (?:note|part|item)\b"
)
LEANS_ON_THE_ONE_BEFORE = _any(
    r"^(?:this|these|those|it|they|such|he|she|however|in addition|additionally|as a result|also|further(?:more)?"
    r"|accordingly|the (?:foregoing|complaint|plaintiffs?|court|rule|company also))\b"
)
NOT = _any(r"\b(?:no|not|none|neither|without)\b")
NO_LOSS = re.compile(
    r"\b(?:no|not|nor|without|exceeded|exceeds)\b.{0,60}(?:impair|loss|carrying)"
    r"|impairment (?:test|assessment|analysis)|after recognizing"
)
LENDERS = re.compile(r"credit facilit|credit agreement|indenture")
# "Deposits rose 6% from the third quarter of 2025": the older date is only what the news is compared with
COMPARED = _any(
    r"\b(?:increas|decreas|declin|improv|grew|rose|fell|higher|lower|up|down|compared (?:to|with))\w*\b.{0,160}"
    r"\b(?:from|compared (?:to|with)|versus|over|than)\b"
)
MEANS = re.compile(r"^\W*[“\"][^”\"]{2,60}[”\"] (?:means|refers to|has the meaning)\b")
KNOWN = re.compile(r"\bpreviously (?:identified|disclosed|reported)\b")
UNDONE = _any(
    r"\b(?:reinstat|reversed|dismissed|withdr[ae]w|vacated|overturned|remediated|settled|rescinded|resumed|terminated"
    r"|affirmed|granted|denied|concluded that)\w*|\bpaus(?:e|ed|ing)\b|\brevers\w+|\bfound\b"
)
ASKED = _any(
    r"\b(?:moved|motions?|mov(?:e|ing)|petition\w*|seek\w*|request\w*|asked|plan\w*|intend\w*|demurrer\w*|appeal\w*"
    r"|due)\b"
)
DECIDED = re.compile(r"\b(?:granted|dismissed|denied|revers\w+)\b")

MONTHS = "January February March April May June July August September October November December".split()
MONTH = {name: i for i, name in enumerate(MONTHS, 1)}
DATED = re.compile(rf"\b({'|'.join(MONTHS)})(?: \d{{1,2}})?,? (20\d\d|19\d\d)\b")
YEAR = re.compile(r"\b(19\d\d|20[0-3]\d)\b")
SPECIFIC = re.compile(rf"\$\s?\d|\b(?:{'|'.join(MONTHS)})(?: \d{{1,2}},)? 20\d\d\b")
MONEY = re.compile(r"[$€£](\d[\d,]*(?:\.\d+)?)\s*(billion|million|trillion)?")
UNIT = {"": 1, "million": 1e6, "billion": 1e9, "trillion": 1e12}
BULLET = re.compile("^\\s*[\u2022\u25e6\u25aa\u25a0\u25cf\u2013\u2014-]\\s*")
# Too common in filings to tell that two sentences speak about the same person or case
COMMON = frozenset(
    "The Company Our We In On As Court District United States Inc Corp LLC Board Directors Northern Southern Eastern"
    " Western California Delaware New York Texas Circuit Federal Superior County Supreme Class Action Plaintiffs"
    " Plaintiff Defendants Following".split()
) | set(MONTHS)
FILLERS = frozenset(
    "the a an of and or to in for on with our we us its by from as at that which is are was were be been has have had"
    " not this these their it any other may could".split()
)


def _kind(s: str) -> str:
    return next((name for name, words in NAMED if words.search(s)), "")


def _amount(s: str) -> float:
    """The largest amount of money in a sentence, if it is above a million."""
    found = [float(n.replace(",", "")) * UNIT[unit] for n, unit in MONEY.findall(s)]
    return max((x for x in found if x > 1e6), default=0)


def _newest(s: str) -> date | None:
    """The latest date in a sentence. A month or a year alone counts until it ends."""
    if dates := [date(int(year), MONTH[month], 28) for month, year in DATED.findall(s)]:
        return max(dates)
    years = [int(y) for y in YEAR.findall(s)]
    return date(max(years), 12, 31) if years else None


def _before(s: str, since: date) -> bool:
    """Whether a sentence only speaks of the time before the last report."""
    newest = _newest(s)
    if not newest:
        return False
    # A report filed in December already covered the year that was ending.
    return newest < since or since.month == 12 and newest.year <= since.year and not DATED.search(s)


def _is_a_point(s: str) -> bool:
    """A point in a list often has no full stop. It counts when it says what happened, with a figure."""
    return bool(
        BULLET.match(s)
        and re.search(r"[$€£%]", s)
        and HAPPENED.search(s)
        and re.search(r"[\w%]$", s.rstrip())
        and not re.search(r"\b(?:and|or)$", s.rstrip())
    )


def score(s: str, since: date) -> float:
    """How likely a sentence is to be news. `since` is when the report before was filed."""
    size = len(s.split())
    if size < 6 or s.rstrip()[-1:] not in '.”)"' and not _is_a_point(s):
        return -9
    kind, weight, words = next((k for k in KINDS if k[2].search(s)), ("", 1, None))
    amount, newest = _amount(s), _newest(s)
    total = weight + bool(SPECIFIC.search(s))
    if amount:
        much = min(3, max(0, math.log10(amount) - 7))
        total += much * (1 if kind in ("loss", "deal", "ruling", "customers", "dividend") else 0.4)
    total += 1.5 * bool(newest and newest >= since)
    total -= 3 * (not HAPPENED.search(s))
    total -= 4 * bool(USUALLY.search(s))
    if maybe := MAYBE.search(s):  # "In October 2026, our shares fell, which may ...": the event itself is a fact
        first = s[: maybe.start()]
        fact = DATED.search(first) and HAPPENED.search(first) and newest >= since
        total -= 1.5 if fact else 4
    total -= 3 * bool(ELSEWHERE.search(s)) + 2 * bool(LEANS_ON_THE_ONE_BEFORE.match(s))
    total -= 3 * (bool(NOT.search(s)) and kind not in ("dividend", "accounts", "leadership", "ruling"))
    if kind == "loss":
        total -= 8 * bool(NO_LOSS.search(s)) + 2.5 * (not amount)
    if kind in ("loss", "ruling", "deal", "customers"):  # said in passing, late in a long sentence
        total -= 3 * (len(s[: words.search(s).start()].split()) > 24)
    if kind == "customers":
        total -= 5 * bool(LENDERS.search(s))
    total -= (2 if COMPARED.search(s) else 6) * _before(s, since)
    total -= 4 * bool(OTHERS.search(s)) + 6 * bool(MEANS.search(s))
    if ROUTINE.search(s):
        total -= 1.5 if kind in GRAVE else 2 if kind == "ruling" else 4
    total -= bool(KNOWN.search(s))
    return total - max(0, size - 45) / 20


def _bag(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$%.]+", s.lower()) if w not in FILLERS and len(w) > 2}


def same(a: str, b: str) -> bool:
    one, other = _bag(a), _bag(b)
    return len(one & other) / max(1, min(len(one), len(other))) >= ALIKE


def new_sentences(passage: dict) -> list[str]:
    return [s for text, new in passage["pieces"] if new and text != "\n" for s in sentences(text)]


def _candidates(passage: dict, since: date) -> list[tuple[float, str]]:
    """The new sentences of a passage, and its title if that is new and says something, best first."""
    found = [(score(s, since), s) for s in new_sentences(passage)]
    title = passage["heading"]
    if passage["new_heading"] and title and len(title.split()) > 5:
        found.append((score(title.rstrip(".") + ".", since), title))
    return sorted(found, key=lambda x: -x[0])


def _chosen(candidates: list[tuple[float, str]]) -> list[str]:
    """The best sentence, and up to three more that are worth a line and say something else."""
    out = [candidates[0][1]]
    for points, s in candidates[1:]:
        if points < WORTH_A_LINE or len(out) == MOST_LINES:
            break
        if not any(same(s, x) for x in out):
            out.append(s)
    return out


def _names(s: str) -> set[str]:
    return {w for w in re.findall(r"\b[A-Z][A-Za-z.&-]{2,}", s[1:]) if w not in COMMON}


def _undone(passage: dict, s: str) -> str | None:
    """What the same passage says later about how it ended: a director who came back, a case that was dismissed."""
    everything, kind = new_sentences(passage), _kind(s)
    if kind not in UNFINISHED or s not in everything:
        return None
    at = everything.index(s)
    for i in range(len(everything) - 1, at, -1):
        x = everything[i]
        if not UNDONE.search(x) or MAYBE.search(x) or ASKED.search(x) and not DECIDED.search(x) or same(x, s):
            continue
        if kind == "accounts" or i == at + 1 or _names(x) & _names(s):
            return x
    return None


def shorten(s: str) -> str:
    """The start of a sentence, but never less than the words that make it news."""
    s = BULLET.sub("", s)
    words, most = s.split(), CUT
    if found := next((m for _, p in NAMED if (m := p.search(s))), None):
        most = max(most, len(s[: found.end()].split()) + A_FEW)
    return s if len(words) <= most + A_FEW else " ".join(words[:most]).rstrip(".,;:") + "..."


def _add_lines(passage: dict, chosen: list[str], since: date) -> None:
    title = passage["heading"] if passage["new_heading"] else None
    if title and len(chosen) > 1:  # the title stands above them already
        chosen = [s for s in chosen if not same(s, title) or _amount(s) or DATED.search(s)] or chosen[:1]
    order = new_sentences(passage)
    chosen = sorted((s for s in chosen if s != title), key=lambda s: order.index(s))
    ends = (_undone(passage, s) for s in chosen)
    passage["lines"] = [shorten(s) for s in chosen]
    passage["later"] = next((x for x in ends if x and not any(same(x, s) for s in chosen)), None)


def arrange(sections: list[dict], since: date) -> None:
    """Give each new passage its lines and its place, and put what happened first.

    The place is "first", "general" for one that mostly warns or explains, or "repeat" if all of its lines were in
    another passage of the same report.
    """
    seen: list[str] = []
    for section in sections:
        found = [(_candidates(p, since), p) for p in section["added"]]
        found.sort(key=lambda x: (not x[1].get("otherwise"), -x[0][0][0]))
        for candidates, p in found:
            chosen = _chosen(candidates)
            fresh = [s for s in chosen if not any(same(s, x) and _amount(s) == _amount(x) for x in seen)]
            seen += fresh
            # A policy that says it changed is always shown, wherever else the report says so.
            if p.get("otherwise"):
                p["place"] = "first"
            elif not fresh:
                p["place"], chosen = "repeat", new_sentences(p)[:1]
            else:
                # New lawsuits can be a list, such as "we shared data without consent;" at Progressive.
                listed = section["name"] == LEGAL and chosen[0].rstrip().endswith((";", "; and", "; or"))
                p["place"] = "general" if candidates[0][0] < GENERAL and not listed else "first"
            _add_lines(p, chosen, since)
        section["added"] = [p for _, p in found]
