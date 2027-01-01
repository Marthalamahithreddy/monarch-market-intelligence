"""What changed between a company's latest reports and the ones before them.

Annual reports repeat most of their wording every year. This finds the sentences that are new, gone or
reworded, and never claims more than that: if a section cannot be read reliably, it says so.
"""

import json
import logging
import re
from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher

from . import boasts, feeds, figures, market, measures
from .cache import ttl_cache
from .config import DATA, sec_identity
from .financials import filing_url, financials
from .lines import arrange
from .reading import BUSINESS, CUSTOMERS, DEBT, LEGAL, LIVES, PARTS, POLICIES, PRAISE, RESULTS, read
from .sentences import sentences

log = logging.getLogger(__name__)
SAVED = DATA / "changes"
VERSION = 20  # raise this when the comparison changes, so saved results are worked out again

SAME_SENTENCE = 0.6  # share of words two sentences have in common to count as one reworded
CONTAINED = 0.85  # or the share of the new sentence found in a single old one
SHORT = 1500  # characters. Below this, a section only points to another part of the report
MOST = 12  # passages kept of what is gone or reworded. New ones are all kept
LONGER, MORE_WORDS = 50, 100  # a footnote that grew by this many percent, and words, is pointed out

# What a passage is about, from the words in it. Only used to decide what to show first.
TOPICS = {
    "Legal": r"lawsuits?|class actions?|litigation|subpoenas?|investigations?|indict\w+|plaintiffs?"
    r"|jury|verdict|antitrust|department of justice|attorneys? general",
    "Debt and cash": r"indebtedness|credit ratings?|downgrad\w+|covenants?|going concern|senior notes|term loans?"
    r"|credit facilit\w+|borrow\w*|debt|additional capital|refinanc\w+",
    "Customers and demand": r"(?:lower|weaker|reduced|decreased|declin\w+(?: in)?) (?:consumer |customer )?demand"
    r"|largest customers?|loss of (?:a |any |one )?(?:\w+ )?customers?|cancell?ed (?:orders|contracts)",
    "Security": r"cyber\w*|data breach\w*|ransomware|unauthorized access|security incidents?",
    "Accounting": r"restatements?|restated (?:financial|results|earnings)|material weakness\w*"
    r"|impairments?|write-?downs?|write-?offs?",
    "Trade": r"tariffs?|export controls?|export licen[cs]es?|sanctions",
    "Jobs": r"layoffs?|restructuring|workforce reductions?|severance",
    "Supply": r"shortages?|supply constraints?|sole[- ]source\w*",
}
TOPICS = {name: re.compile(rf"\b(?:{words})\b", re.I) for name, words in TOPICS.items()}
# Companies polish their accounting policies every year. These words say that something is done in another way.
OTHERWISE = re.compile(
    r"\b(?:reclassif\w+|recast\w*|restate(?:d|ments?)|(?:revised|adjusted|conform\w*) (?:to conform )?(?:to|with) the"
    r" current|previously (?:presented|reported|included|classified|recorded|recognized|disclosed)"
    r"|(?:we|company) (?:have |has )?(?:changed|revised|reassessed|re-?evaluated|began|ceased|stopped)"
    r"|chang(?:e|es|ed) (?:in|to|our|its|the) (?:[\w-]+ ){0,4}(?:accounting (?:estimates?|principles?|polic(?:y|ies))"
    r"|useful li(?:fe|ves)|presentation|reportable segments?))\b",
    re.I,
)
NEW_RULE = re.compile(r"\bASU\b|Accounting Standards Update|\bFASB\b")  # these reach every company at once
MONTH = "January|February|March|April|May|June|July|August|September|October|November|December"
SPECIFIC = re.compile(rf"\$\s?\d|\b(?:{MONTH})(?: \d{{1,2}},)? 20\d\d\b")  # an amount or a date

PAGE_FURNITURE = re.compile(r"^(\W*\d{1,3}\W*|table of contents|part i{1,2}|.{0,60}\|\s*\d{1,3})$", re.I)
PAGE_FOOTER = re.compile(r"[A-Z][\w'’.&]* Corporation (?:19|20)\d\d Annual Report \d{1,3}\b")
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
WORD = re.compile(r"[a-z][a-z'’-]*")


def is_table(block: str) -> bool:
    """Rows of figures are covered by the numbers above the text, and read as new wording every time."""
    words = block.split()
    figures = sum(not re.search(r"[A-Za-z]", w) for w in words)
    return "──" in block or (len(words) >= 8 and figures / len(words) > 0.25)


def paragraphs(text: str) -> list[str]:
    """Paragraphs without page numbers or running headers, rejoined where a page break split them."""
    out: list[str] = []
    text = PAGE_FOOTER.sub(" ", text.replace("\xa0", " "))
    for block in re.split(r"\n\s*\n", text):
        block = " ".join(block.split())
        if not block or PAGE_FURNITURE.match(block) or is_table(block):
            continue
        # A long paragraph with no full stop was cut by a page break. A short one is a heading.
        cut = out and out[-1][-1] not in '.!?:;”"' and (block[0].islower() or len(out[-1]) > 200)
        if cut and block[0] != "•":
            out[-1] += " " + block
        else:
            out.append(block)
    return out


def _words(sentence: str) -> frozenset[str]:
    """Words only, so a changed year or amount alone does not count as a rewrite."""
    return frozenset(WORD.findall(sentence.lower()))


class Baseline:
    """The sentences of older documents, indexed so that a similar one is quick to find."""

    def __init__(self, texts: list[str]):
        self.sentences = [s for t in texts for p in paragraphs(t) for s in sentences(p)]
        self.words = [_words(s) for s in self.sentences]
        self.exact = set(self.words)
        self.index: dict[str, list[int]] = defaultdict(list)
        for i, words in enumerate(self.words):
            for w in words:
                self.index[w].append(i)

    def closest(self, sentence: str) -> tuple[str, str | None]:
        """('same' | 'reworded' | 'new', the old sentence it was reworded from)."""
        words = _words(sentence)
        if len(words) < 4 or words in self.exact:
            return "same", None
        shared: dict[int, int] = defaultdict(int)
        for w in words:
            for i in self.index.get(w, ()):
                shared[i] += 1
        best, found = 0.0, None
        # Equal ones keep their order in the text, so the same reports always give the same answer.
        for i in sorted(shared, key=lambda i: (-shared[i], i))[:40]:
            both = len(words & self.words[i])
            score = both / len(words | self.words[i])
            if len(words) >= 8 and both / len(words) >= CONTAINED:
                score = max(score, SAME_SENTENCE)
            if score > best:
                best, found = score, i
        return ("reworded", self.sentences[found]) if best >= SAME_SENTENCE else ("new", None)


def _is_heading(items: list[str], i: int) -> bool:
    """Risk factors are introduced by a short paragraph of one sentence, above a longer one."""
    text = items[i]
    return (
        len(text) < 420
        and not YEAR.search(text)
        and len(sentences(text)) == 1
        and not text.startswith("•")
        and i + 1 < len(items)
        and (len(items[i + 1]) > len(text) or items[i + 1].startswith("•"))
    )


def passages(text: str, base: Baseline) -> tuple[list[dict], list[dict], float]:
    """Paragraphs with new sentences, reworded sentences, and the percentage of wording unchanged.

    Each passage is a list of [text, is_new] pieces, so the page can mark exactly what is new.
    """
    items = paragraphs(text)
    found, reworded, heading, heading_new = [], [], None, False
    kept = total = 0
    for i, paragraph in enumerate(items):
        checked = [(s, *base.closest(s)) for s in sentences(paragraph)]
        for s, kind, old in checked:
            size = len(s.split())
            total += size
            kept += size if kind == "same" else 0
            if kind == "reworded":
                reworded.append({"heading": heading, "before": old, "after": s})
        if _is_heading(items, i):
            heading, heading_new = paragraph, checked[0][1] == "new"
            if heading_new:
                found.append({"heading": heading, "new_heading": True, "pieces": [], "words": 0})
            continue
        new = sum(len(s.split()) for s, kind, _ in checked if kind == "new")
        if not new:
            continue
        pieces: list[list] = []
        for s, kind, _ in checked:
            if pieces and pieces[-1][1] == (kind == "new"):
                pieces[-1][0] += " " + s
            else:
                pieces.append([s, kind == "new"])
        last = found[-1] if found else None
        if heading_new and last and last["heading"] == heading:
            last["pieces"] += [["\n", False]] * bool(last["pieces"]) + pieces
            last["words"] += new
        else:
            found.append({"heading": heading, "new_heading": False, "pieces": pieces, "words": new})
    for p in found:
        if not p["pieces"]:  # a new sentence that looked like a title, with nothing new under it
            title = p["heading"]
            p |= {"heading": None, "new_heading": False, "pieces": [[title, True]], "words": len(title.split())}
    found = [p for p in found if p["words"] >= 8]
    for p in found:  # a new title above mostly old text is a rewrite, not a new risk
        p["new_heading"] &= 2 * p["words"] >= sum(len(text.split()) for text, _ in p["pieces"])
    return found, reworded, 100 * kept / total if total else 100.0


def _marked(before: str, after: str) -> list[list]:
    """The new sentence as [text, changed] pieces."""
    old, new = before.split(), after.split()
    pieces = []
    for op, _, _, start, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if end > start:
            pieces.append([" ".join(new[start:end]), op != "equal"])
    return pieces


def _top(found: list[dict]) -> list[dict]:
    """The passages most likely to matter, first: serious subjects, with an amount or date, then new topics.

    Companies warn about everything that could happen. One that names an amount or a date is more
    often about something that did.
    """
    for p in found:
        text = " ".join(t for t, new in p["pieces"] if new)
        if p["new_heading"]:
            text = f"{p['heading']} {text}"
        p["topics"] = [name for name, words in TOPICS.items() if words.search(text)]
        p["specific"] = bool(SPECIFIC.search(text))

    def rank(p: dict) -> tuple:
        serious = 2 * bool(p["topics"]) + p["specific"] + p["new_heading"]
        return serious, len(p["topics"]), p["words"]

    return sorted(found, key=rank, reverse=True)[:MOST]


def _grown(now: str, before: str) -> int | None:
    """By how many percent a text became longer, if that is a lot. Tables do not count."""
    new, old = (sum(len(p.split()) for p in paragraphs(text)) for text in (now, before))
    if not old or new - old < MORE_WORDS or 100 * (new / old - 1) < LONGER:
        return None
    return round(100 * (new / old - 1))


def _says_otherwise(passage: dict) -> bool:
    new = " ".join(t for t, is_new in passage["pieces"] if is_new)
    return any(OTHERWISE.search(s) and not NEW_RULE.search(s) for s in sentences(new))


def lives_changed(now: dict, before: dict) -> list[dict]:
    """What is written off over other years than before. Only kinds that both reports name can be compared."""
    both = [kind for kind in now if kind in before and list(now[kind]) != list(before[kind])]
    return [{"kind": kind, "now": now[kind], "before": before[kind]} for kind in sorted(both)]


def big_customers(now: dict | None, before: dict | None, annual: bool) -> dict | None:
    """The share of sales of the biggest customers, now and a year before.

    A report usually gives both. If an annual one does not, or only gives a few customers together, the report of the
    year before may have it. Many quarterly
    reports leave the subject to the annual one, so nothing is said about it then.
    """
    now = now or {}
    if not now.get("until") or not annual and not (now["now"] or now["before"]):
        return None
    out = {k: now[k] for k in ("now", "before", "words", "none", "before_none")}
    single = any(not s["group"] for s in out["before"])
    if annual and not single and before and before.get("until"):
        apart = (date.fromisoformat(now["until"]) - date.fromisoformat(before["until"])).days
        if 350 <= apart <= 380:
            if any(not s["group"] for s in before["now"]) or not out["before"]:
                out["before"] = before["now"]
            out["before_none"] = not out["before"] and (out["before_none"] or before["none"])
    return out


def _begins(text: str) -> str:
    """The first whole sentences of a text, at least one."""
    first, *others = [s for p in paragraphs(text) for s in sentences(p)] or [""]
    for s in others:
        if len(first) + len(s) >= SHORT:
            break
        first += " " + s
    return first


def _moved(now: str, base: Baseline, reworded: list[dict], last: date | None) -> list[dict]:
    """The sentences in which a figure or a due date moved, also if every word is the same as before."""
    own = [s for p in paragraphs(now) for s in sentences(p)]
    same: dict[frozenset[str], str] = {}
    for s, words in zip(base.sentences, base.words, strict=True):
        same.setdefault(words, s)
    pairs = [(old, s) for s in own if (old := same.get(_words(s))) and old != s]
    pairs += [(r["before"], r["after"]) for r in reworded]
    found = figures.find(pairs, own, base.sentences, last)
    return [{**f, "pieces": _marked(f["sentence_before"], f["sentence"])} for f in found]


def _once(sections: list[dict]) -> None:
    """Drop a figure that moved in two sections of a report, because it says the same twice. The debt keeps its own."""
    seen = set()
    for section in sorted(sections, key=lambda s: s["name"] != DEBT):
        new = [f for f in section["figures"] if (f["before"], f["now"]) not in seen]
        seen |= {(f["before"], f["now"]) for f in new if f["what"] == "figure"}
        section["figures"] = new


def compare_section(
    name: str, now: str | None, before: str | None, extra: list[str], annual: bool, last: date | None = None
) -> dict:
    """Compare one section. `extra` holds other older text that also counts as already known, and `last` is the day
    for which the report before stands.

    The footnotes about debt and accounting policies are marked in the report itself, so they cannot have been cut
    wrongly. They are compared however short they are, and however much their length changed.
    """
    debt, marked = name == DEBT, name in (DEBT, POLICIES)
    out = {"name": name, "status": "compared", "unchanged_pct": None}
    out |= {
        "added": [],
        "removed": [],
        "reworded": [],
        "figures": [],
        "added_total": 0,
        "removed_total": 0,
        "reworded_total": 0,
    }
    if not now:
        return out | {"status": "gone" if debt and annual and before else "missing"}
    if not marked and len(now) < SHORT:
        return out | {"status": "short", "text": " ".join(paragraphs(now))[:SHORT]}
    if not before and not extra:
        return out | ({"status": "first", "text": _begins(now)} if debt else {"status": "missing"})
    # One text several times the length of the other usually means a section was cut wrongly.
    if annual and not marked and (len(before or "") < SHORT or not 1 / 3 <= len(now) / len(before) <= 3):
        return out | {"status": "unreliable"}
    known = [t for t in [before, *extra] if t]
    base = Baseline(known)
    added, reworded, unchanged = passages(now, base)
    moved = [] if name == RESULTS else _moved(now, base, reworded, last)  # there, every sentence is about figures
    shown = {f.pop("whole") for f in moved}
    reworded = [r for r in reworded if r["after"] not in shown]
    # A quarterly report may list only updates, so text it leaves out has not been dropped.
    removed = passages(before, Baseline([now]))[0] if annual else []
    removed_total = len(removed)
    if name == POLICIES:
        for p in added:
            p["otherwise"] = _says_otherwise(p)
    removed = _top(removed)
    if debt:  # every passage here is about debt, so saying it above each one tells nothing
        for p in removed:
            p["topics"] = [t for t in p["topics"] if t != "Debt and cash"]
    ranked = sorted(reworded, key=lambda r: len(_words(r["after"]) - _words(r["before"])), reverse=True)[:MOST]
    return out | {
        "unchanged_pct": round(unchanged, 1) if annual else None,
        "grown_pct": _grown(now, before) if annual and name in (DEBT, LEGAL) else None,
        "added": added,
        "removed": removed,
        "reworded": [{**r, "pieces": _marked(r["before"], r["after"])} for r in ranked],
        "added_total": len(added),
        "removed_total": removed_total,
        "reworded_total": len(reworded),
        "figures": moved,
    }


def boasts_gone(now: dict, before: dict, company: str) -> list[dict]:
    """What the company claimed about itself in the report before, and nowhere in the new one."""
    new, old = now.get(BUSINESS) or "", before.get(BUSINESS) or ""
    if min(len(new), len(old)) < SHORT or not 1 / 3 <= len(new) / len(old) <= 3:
        return []  # one of them was probably cut wrongly
    return boasts.gone(paragraphs(old), paragraphs(new), now.get(PRAISE) or [], company)


def measures_changed(now: dict, before: dict) -> list[dict]:
    """The company's own figures, such as adjusted EBITDA, that count something else than in the report before."""
    found = measures.changed(*(paragraphs(r.get(RESULTS) or "") for r in (now, before)))
    return [{**m, "pairs": [{"before": old, "pieces": _marked(old, new)} for new, old in m["pairs"]]} for m in found]


def _report(filing, cik: int) -> dict:
    return {
        "form": filing.form,
        "filed": str(filing.filing_date),
        # The SEC's list has the date. Asking the filing itself downloads everything sent with it.
        "period_end": str(getattr(filing, "report_date", None) or filing.period_of_report or "") or None,
        "url": filing_url(cik, filing.accession_no),
    }


def _latest(company, form: str) -> list:
    """The newest two reports of one kind."""
    recent = company.get_filings(form=form, amendments=False, trigger_full_load=False)
    found = list(recent.head(2)) if recent else []
    if len(found) < 2:  # Banks file so much that last year's report is outside the recent list.
        found = _older(company, form) or found
    if len(found) < 2:
        full = company.get_filings(form=form, amendments=False)
        found = list(full.head(2)) if full else []
    return found


def _older(company, form: str) -> list:
    """The same from the older lists, going back only as far as needed. JPMorgan has 73 of them, the newest first."""
    try:
        data = company.data
        while data._files and not data._loaded_all_filings:
            waiting = data._files
            data._files = waiting[:1]
            try:
                data._load_older_filings()
                waiting = waiting[1:]
            finally:
                data._files = waiting
            found = company.get_filings(form=form, amendments=False, trigger_full_load=False)
            if found and len(found) > 1:
                return list(found.head(2))
    except AttributeError:  # edgartools does this itself in a slower way
        log.warning("The older lists could not be read one by one", exc_info=True)
    return []


def _compare(company, form: str, now, before, extra: list) -> dict:
    ids = "_".join(f.accession_no for f in (now, before, *extra) if f)
    path = SAVED / f"v{VERSION}_{ids}.json"
    if path.exists():
        return json.loads(path.read_text())
    filings = [f for f in (now, before, *extra) if f]
    reports, noted = read(filings)
    sections = []
    ended = _report(before or [*extra, now][0], company.cik)["period_end"]
    last = date.fromisoformat(ended) if ended else None
    whole = "\n".join(text for text in reports[0].values() if isinstance(text, str))
    for name in PARTS:
        texts = [r.get(name) for r in reports]
        older = texts[1 + bool(before) :]
        parts = (texts[0], texts[1] if before else None, [t for t in older if t])
        found = compare_section(name, *parts, annual=form == "10-K", last=last)
        for f in found["figures"] if (unit := figures.unit_of(texts[0] or "", whole)) else []:
            f |= {k: f[k] + unit for k in ("before", "now") if figures.BARE.fullmatch(f[k])}
        found["from_note"] = name in (DEBT, POLICIES) or name == LEGAL and noted
        if name == POLICIES:
            if form == "10-Q" and found["status"] != "compared":
                continue  # many quarterly reports only point to the annual one
            if form == "10-K":
                found["lives"] = lives_changed(*(r.get(LIVES) or {} for r in reports[:2]))
        sections.append(found)
    _once(sections)
    # What a quarter reports began with the month in which the report before came out.
    since = date.fromisoformat(str((before or [*extra, now][0]).filing_date))
    arrange(sections, since.replace(day=1) if form == "10-Q" else since)
    result = {
        "now": _report(now, company.cik),
        "before": _report(before, company.cik) if before else None,
        "customers": big_customers(*(r.get(CUSTOMERS) for r in (reports + [{}])[:2]), annual=form == "10-K"),
        "measures": measures_changed(*reports[:2]) if before else [],
        "boasts": boasts_gone(*reports[:2], now.company) if before and form == "10-K" else [],
        "sections": sections,
    }
    SAVED.mkdir(exist_ok=True)
    feeds.keep(path, lambda to: to.write_text(json.dumps(result)))
    return result


# Line, how it is compared, and the size of change worth pointing out.
NUMBERS = [
    ("revenue", "percent", 10),
    ("gross_margin", "points", 2),
    ("operating_margin", "points", 2),
    ("net_margin", "points", 2),
    ("free_cash_flow", "percent", 20),
    ("debt", "percent", 20),
    ("cash", "percent", 30),
    ("shares", "percent", 3),
]


def number_changes(rows: list[dict]) -> dict | None:
    """The latest figures next to those a year before. `rows` are full years, or one quarter from each of two."""
    if len(rows) < 2:
        return None
    before, now = rows[-2:]
    if (date.fromisoformat(now["period_end"]) - date.fromisoformat(before["period_end"])).days > 400:
        return None
    lines = []
    for line, unit, notable in NUMBERS:
        new, old = now[line], before[line]
        if new is None or old is None:
            continue
        # A percentage change from zero or a loss has no meaning.
        change = new - old if unit == "points" else (new / old - 1) * 100 if old > 0 else None
        lines.append(
            {
                "line": line,
                "unit": unit,
                "now": new,
                "before": old,
                "change": change,
                "notable": abs(change) >= notable if change is not None else (new > 0) != (old > 0),
                "url": now["sources"].get(line),
            }
        )
    return {"period_end": now["period_end"], "before_end": before["period_end"], "lines": lines}


def _add_numbers(report: dict, rows: list[dict], currency: str | None = None) -> None:
    """The SEC publishes figures as data shortly after a report. Until then, show none rather than old ones."""
    found = number_changes(rows)
    end = report["now"]["period_end"]
    same = found and end and abs((date.fromisoformat(found["period_end"]) - date.fromisoformat(end)).days) <= 7
    report["numbers"] = {**found, "currency": currency or "USD"} if same else None


@ttl_cache(3600)
def changes(symbol: str) -> dict:
    if not sec_identity():
        raise market.DataUnavailable("Add your SEC contact in Settings to compare reports.")
    import edgar

    edgar.set_identity(sec_identity())
    try:
        company = edgar.Company(symbol)
        annual = _latest(company, "10-K")
        quarterly = _latest(company, "10-Q")
    except edgar.CompanyNotFoundError as exc:
        raise market.DataUnavailable(f"No company found for {symbol}.") from exc
    except Exception as exc:
        feeds.failed("SEC: filings", exc)
        log.warning("Reports unavailable for %s", symbol, exc_info=True)
        raise market.DataUnavailable(f"The SEC's reports for {symbol} could not be loaded.") from exc
    try:
        figures = financials(symbol)
    except Exception:
        log.warning("No figures for %s", symbol, exc_info=True)
        figures = {"annual": [], "quarters": []}  # the text is still worth reading
    # Republic Airways has the number that was Mesa's, so the reports before its own first one are about Mesa.
    since = figures.get("own_since")
    if since:
        annual, quarterly = ([f for f in found if str(f.filing_date) >= since] for found in (annual, quarterly))
    reports = []
    if quarterly and (not annual or quarterly[0].filing_date > annual[0].filing_date):
        before = quarterly[1] if len(quarterly) > 1 else None
        reports.append(_compare(company, "10-Q", quarterly[0], before, annual[:1]))
    if len(annual) > 1:
        reports.append(_compare(company, "10-K", annual[0], annual[1], []))
    if not reports:
        raise market.DataUnavailable(
            f"{symbol} has no two US annual reports {'of its own ' if since else ''}to compare."
        )
    for r in reports:
        for b in r.get("boasts") or []:
            b["phrase"] = boasts.core(b["before"])
        _add_numbers(r, figures["annual" if r["now"]["form"] == "10-K" else "quarters"], figures.get("currency"))
    return {"symbol": symbol, "own_since": since, "reports": reports}
