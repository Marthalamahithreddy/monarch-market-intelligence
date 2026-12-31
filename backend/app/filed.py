"""What a filing says happened, in plain words.

The SEC's own headings are too broad for two events. "Notice of Delisting" also covers a company that
chose to move to another exchange, and "Changes in Certifying Accountant" covers routine changes as well
as an auditor that walked away. For those the text is read. A filing is only called harmless when its
text clearly says so. Anything unclear is called unclear.
"""

import html
import json
import logging
import re
import sqlite3
from contextlib import closing

import lxml.html

from .config import DATA

log = logging.getLogger(__name__)
DB = DATA / "filings.db"
VERSION = 4  # raise this when the rules change, so saved answers are worked out again

ITEMS_8K = {
    "1.01": "Signed a major agreement",
    "1.02": "Ended a major agreement",
    "1.03": "Reported a bankruptcy, its own or a subsidiary's",
    "1.05": "Reported a cybersecurity incident",
    "2.01": "Completed a purchase or sale of assets",
    "2.02": "Reported results",
    "2.03": "Took on a major financial obligation",
    "2.04": "Triggered early repayment of a debt",
    "2.05": "Announced restructuring costs",
    "2.06": "Wrote down asset values",
    "3.01": "Filed a notice about its stock exchange listing",
    "3.02": "Sold unregistered shares",
    "3.03": "Changed shareholders' rights",
    "4.01": "Changed auditor",
    "4.02": "Said past financials should not be relied on",
    "5.01": "Changed who controls the company",
    "5.02": "Changed directors or executives",
    "5.03": "Changed its bylaws or fiscal year",
    "5.07": "Reported shareholder vote results",
    "7.01": "Shared information with investors",
    "8.01": "Reported another event",
}
LISTING = {
    "problem": "Reported a problem with its stock exchange listing",
    "fixed": "Said its stock exchange closed a listing problem",
    "moving": "Is moving its shares to another stock exchange",
    "takeover": "Changed its stock exchange listing as part of a merger",
    "unclear": "Filed a notice about its stock exchange listing",
}
AUDITOR = {
    "resigned": "Said its auditor resigned",
    "merged": "Changed auditor, because audit firms merged",
    "stopped": "Changed auditor, because its audit firm stopped this work",
    "changed": "Changed auditor",
    "unclear": "Filed a notice about its auditor",
}
FORMS = {
    "10-Q": "Published a quarterly report",
    "10-K": "Published an annual report",
    "NT 10-Q": "Said its quarterly report would be late",
    "NT 10-K": "Said its annual report would be late",
}


def filing_url(cik: int, accession: str) -> str:
    folder = accession.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"


def plain(page: str) -> str:
    """A filing's words on one line, without its markup."""
    page = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", page)
    page = re.sub(r"[​‌﻿]", "", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    page = " ".join(page.split())
    # Defined terms leave gaps, such as (the “ Company ”).
    return re.sub(r"“ (?=\w)", "“", re.sub(r"(?<=\w) ”", "”", page))


WRAPPER = re.compile(rb"\s*<DOCUMENT>.{0,3000}?<TEXT>\n?", re.S)


def let_go() -> None:
    """edgartools keeps the last four filings it read, with everything sent with them. MMI saves what it needs."""
    from edgar import Filing

    if forget := getattr(Filing.html, "cache_clear", None):
        forget()


def read_page(url: str) -> str:
    """One document of a filing, without the lines the SEC puts around old ones."""
    from edgar.httprequests import get_with_retry, inspect_response

    answer = get_with_retry(url)
    inspect_response(answer)
    body = answer.content
    if start := WRAPPER.match(body):
        body = body[start.end() :].rpartition(b"</TEXT>")[0]
    return body.decode(errors="replace")


def page_of(filing) -> str:
    """The main document of a filing.

    edgartools downloads everything that was sent with it, often 50 MB, and keeps the last four in memory. So the one
    page is asked for by itself. Whenever that is not possible, edgartools does it.
    """
    name = str(getattr(filing, "primary_document", None) or "")
    if name.lower().endswith((".htm", ".html")):
        try:
            page = read_page(filing_url(filing.cik, filing.accession_no).rsplit("/", 1)[0] + "/" + name)
            if len(page) > 300:
                return page
        except Exception:
            log.warning("The page of %s could not be read by itself", filing.accession_no, exc_info=True)
    try:
        return filing.html() or ""
    finally:
        let_go()


ACCOUNTS = re.compile(r"name=[\"']us-gaap:Assets[\"']")
BODY = re.compile(r"<body\b[^>]*>(.*)</body>", re.I | re.S)


def exhibits_in(index: str) -> list[str]:
    """The files of exhibit 13 in the SEC's list of what was sent with a report."""
    found = []
    for row in lxml.html.fromstring(index).iter("tr"):
        kinds = [" ".join(c.text_content().split()) for c in row.iter("td")]
        name = next((a.get("href") or "" for a in row.iter("a")), "").rpartition("/")[2]
        if any(k.startswith("EX-13") for k in kinds) and name.lower().endswith((".htm", ".html")):
            found.append(name)
    return found


def with_accounts(filing) -> tuple[str, str]:
    """The main document of a report, and what an annual one leaves to exhibit 13: nothing at most companies.

    IBM and Wells Fargo send their accounts, and what the management says about them, as a file of their own.
    """
    page = page_of(filing)
    if not filing.form.startswith("10-K") or "<ix:" not in page or ACCOUNTS.search(page):
        return page, ""
    index = filing_url(filing.cik, filing.accession_no)
    return page, "\n".join(read_page(f"{index.rsplit('/', 1)[0]}/{name}") for name in exhibits_in(read_page(index)))


def joined(page: str, exhibit: str) -> str:
    """Both as one page. Only one of them explains the marks: the first at IBM, and the second at Wells Fargo."""
    if not exhibit:
        return page
    inside = "\n".join(b[1] for b in BODY.finditer(exhibit)) or exhibit
    before, end, after = page.rpartition("</body>")
    return before + inside + end + after if end else page + inside


HEADING = re.compile(
    r"\b(?i:item)\s*\d\.\d\d\s*(?:\([a-z]\)\s*)?[.:–—-]?\s*(?=[A-Z“\"])"
    r"|\b(?i:signatures?)\b(?= (?i:pursuant))"
)
TITLES = re.compile(
    r"(?i)^\W*(?:\(\w\)\W*)?(?:notice of (?:a )?delisting.{0,100}?(?:transfer of listing|rule or standard(?!;))"
    r"|changes? (?:in|to) (?:the )?(?:registrant|company) ?['’]? ?s certifying accountants?"
    r"|non-reliance on previously.{0,120}?(?:interim (?:review|report)|audit report(?! or)|statements(?! or)))\W*"
)


def section(text: str, item: str) -> str:
    """The passage under an 8-K item. The item is also named in lists and references, which have no title after it."""
    best, titled = "", False
    for m in re.finditer(rf"(?i)\bitem\s*{re.escape(item)}", text):
        rest = text[m.end() :]
        end = HEADING.search(rest)
        found = rest[: end.start() if end else 8000].lstrip(" .:–—-")
        body = TITLES.sub("", found)
        if (body != found, len(body)) > (titled, len(best)):
            best, titled = body, body != found
    return re.sub(r"^\W*[a-e]\) ", "", best.strip())


NOT_MET = re.compile(
    r"(?i)not (?:currently |then |yet )?(?:in|regained|regain|maintained) compliance|no longer (?:in compliance|"
    r"meets?|met|complie[sd]|compl(?:y|ied)|satisf\w+)|non-?complian|deficien|fail(?:ed|ure|s) to|"
    r"(?:did|does|do|has|had|was|is|were|are) not (?:meet|met|compl\w+|satisf\w+|maintain\w*|been|yet)|"
    r"(?:fallen|fell|was|is|been|closed?|trad\w+) (?:at )?(?:below|less than)|minimum (?:bid|closing|stockholders|"
    r"shareholders|market)|determin(?:ed|ation) to (?:delist|commence)|"
    r"grant\w* .{0,120}?(?:exception|extension|additional)|commence\w* (?:delisting )?proceedings|"
    r"staff determination|delist\w* (?:notice|determination|proceeding)|chapter 11|bankruptcy"
)
# Words that belong to a dispute with an exchange. They do not prove one, but nothing with them is called harmless.
DISPUTE = re.compile(r"(?i)listing rule \d|hearings? panel|appeal|regain|grace period|qualifications (?:dep|staff)")
MOVE = re.compile(
    r"(?i)transfer\w*\b.{0,160}?\blist\w+.{0,200}?\bto (?:the )?(?:New York Stock Exchange|NYSE\b(?! American| Arca)"
    r"|Nasdaq(?! Capital)|The Nasdaq(?! Capital))"
)
CLOSED = re.compile(r"(?i)matter (?:is|was|has been) (?:now |therefore |thus )?closed")
REGAINED = re.compile(r"(?i)(?:has|had|have) regained compliance|now complies|(?:is|was) (?:now |back )?in compliance")
TAKEOVER = re.compile(
    r"(?i)(?:merger|acquisition|arrangement).{0,400}?(?:consummat|complet|effective time|closing date|became effective)"
    r"|(?:consummat|complet|effective time|closing date|as a result).{0,400}?(?:merger|acquisition|arrangement)"
)
LEAVES = re.compile(
    r"(?i)form 25|removal from listing|suspend\w* trading|cease\w* (?:to be )?trad|no longer be (?:listed|traded)"
    r"|delist|right to receive"
)
BREACH = re.compile(r"(?i)bid price|listing rule \d|deficien|compliance with .{0,80}?(?:listing|Nasdaq|NYSE)")
POINTER = re.compile(r"(?i)(?:set forth|contained|included|described|disclos\w+|information).{0,200}incorporated")
ANOTHER = re.compile(r"(?i)remains? (?:subject|not)|(?:other|second|separate) (?:notice|def)")


def listing(text: str, items: set[str]) -> str:
    body = section(text, "3.01")
    # A short section often only points to the start of the filing, which describes the deal.
    if items & {"2.01", "5.01"} and len(body) < 700 and POINTER.search(body) and not NOT_MET.search(body):
        deal = TAKEOVER.search(text) and LEAVES.search(text) and not BREACH.search(text)
        return "takeover" if deal else "unclear"
    if len(body) < 60:
        return "unclear"
    if CLOSED.search(body) and REGAINED.search(body):
        # One problem being closed does not mean another is.
        return "problem" if ANOTHER.search(body) else "fixed"
    if NOT_MET.search(body):
        return "problem"
    if DISPUTE.search(body):
        return "unclear"
    if TAKEOVER.search(body) and LEAVES.search(body):
        return "takeover"
    if re.search(r"(?i)voluntar|board|elected|intention|determined", body) and MOVE.search(body):
        return "moving"
    return "unclear"


LEFT = re.compile(
    r"(?i)\bresign(?:ed|ation|ing|s)?\b|declin\w+ to (?:stand|be re|continue|seek)|not (?:to )?stand(?:ing)? for re"
    r"|ceased operations|withdr[ae]w\w* (?:as|from)"
)
DENIED = re.compile(r"(?i)(?:\bno\b|\bnot\b|neither|\bnor\b|without)[^.;]{0,60}$")
FIRM = r"(?:LLP|LLC|PLLC|P\.?C\.?|P\.?A\.?|CPAs?|PLC|L\.L\.P)"
MERGED = re.compile(
    rf"(?i)(?:acquired|acquisition of|merged|merger|combined|joined)\b[^.]{{0,160}}"
    rf"\b(?:{FIRM}|attest\w*|audit practice)"
    rf"|\b{FIRM}\b[^.]{{0,100}}(?:acquired|merged|combined with|joined)\b"
    r"|\b(?:audit|attest) practice\b[^.]{0,60}\b(?:was|were) (?:acquired|merged|combined)\b"
)
# The firm closed, or gave up auditing public companies at all. That says nothing about this company.
STOPPED = re.compile(
    r"(?i)(?<!company )(?<!company has )(?<!registrant )(?<!registrant has )(?<!\bwe )(?<!\bwe have )ceased operations"
    r"|(?:transition\w* away from|exit\w*|discontinu\w+|withdr[ae]w\w* from|ceas\w+|stop\w*|no longer)\b[^.]{0,60}"
    r"\b(?:audit|attest|assurance)\w*[^.]{0,60}"
    r"\b(?:public(?:ly[- ]\w+)? (?:compan|client|issuer)|SEC (?:regist|client|issuer))"
)
SINCE_THEN = re.compile(r"(?i)\b(?:date|time|day) of (?:(?:its|the|their|such|said) )?(?:\w+(?: \w+)?['’]s? )?$")
EARLIER = re.compile(
    r"(?i)(?:previously|as) (?:disclosed|reported|announced)|current report on form 8-k (?:filed|disclos)"
)
HEADED = re.compile(r"(?i)^resignation of (?:the )?(?:previous )?independent registered public accounting firm\W")


def resigned_at(body: str) -> re.Match | None:
    """Where the text says the auditor left. A company replacing its auditor may also recall how the last one left.

    Once the text says that the company dismissed it, "up to the date of resignation" is only loose wording, and
    a firm that had closed did not walk away from this company.
    """
    replaced = re.search(r"(?i)\bdismiss", body)
    heading = HEADED.match(body) if replaced else None  # some use a form's heading whatever happened
    for m in LEFT.finditer(body, heading.end() if heading else 0):
        before = body[max(0, m.start() - 350) : m.start()]
        loose = SINCE_THEN.search(before) or m.group().lower() == "ceased operations"
        if not DENIED.search(before[-80:]) and not (replaced and (loose or EARLIER.search(before))):
            return m
    return None


def auditor(text: str) -> str:
    body = section(text, "4.01")
    if len(body) < 150:
        body = text
        if not resigned_at(body):
            return "unclear"
    left = resigned_at(body)
    if not left:
        return "changed"
    near = body[max(0, left.start() - 700) : left.end() + 700]
    if MERGED.search(near):
        return "merged"
    return "stopped" if STOPPED.search(near) else "resigned"


ANY = re.compile(r".{60}")  # any full sentence
SENTENCE = re.compile(r"(?<=[.!?”])\s+(?=[A-Z“])")
SHORT_FORM = re.compile(r"(?:\b(?:Inc|Corp|Co|Ltd|Nos?|Mr|Ms|Mrs|Dr|Jr|St|[A-Z])|\.[A-Z])\.$")


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for part in SENTENCE.split(text):
        if out and SHORT_FORM.search(out[-1]):
            out[-1] += f" {part}"
        else:
            out.append(part)
    return out


def quote(text: str, pattern: re.Pattern, most: int = 420) -> str | None:
    """The first sentence that says it, exactly as filed. A long one is cut and marked."""
    found = next((s.strip() for s in sentences(text) if pattern.search(s)), None)
    if not found:
        return None
    return found if len(found) <= most else f"{found[:most].rsplit(' ', 1)[0]} …"


REPORT = re.compile(
    r"(?i)report of (?:the )?independent registered(?: public)? accounting firm"
    r"|\bopinions? on the (?:consolidated )?financial statements"
)
REPORT_END = re.compile(r"(?i)auditors? since|auditor of the (?:company|partnership|trust) since")
DOUBT = re.compile(r"(?i)substantial doubt (?:about|regarding|as to|exists|that)|raises? (?:a )?substantial doubt")
RESOLVED = re.compile(r"(?i)alleviat\w+|mitigat\w+")
ASIDE = re.compile(
    r"(?i)\bwhether\b|other auditors?|predecessor|\bno (?:longer )?(?:any )?substantial doubt|not raise"
)  # not this auditor's own doubt
NO_DOUBT = re.compile(r"(?i)substantial doubt[^.]{0,100}alleviat|alleviat\w+[^.]{0,80}substantial doubt")


def concern(text: str) -> str | None:
    """The sentence in the auditor's own report that doubts the company can stay in business.

    Annual reports also explain the accounting rule, and warn that such a doubt might arise one day, so
    only the auditor's report counts.
    """
    for m in REPORT.finditer(text):
        report = text[m.end() : m.end() + 12000]
        end = REPORT_END.search(report)
        if not end and not re.search(r"(?i)we have audited|our audits?", report[:3000]):
            continue  # a contents page or a reference
        report = report[: end.start() if end else 6000]
        # A heading with the same words comes first, so the sentence that explains it is preferred.
        found = [s for s in sentences(report) if DOUBT.search(s) and re.search(r"(?i)rais\w+|exist|express", s)]
        found = [s for s in found if not RESOLVED.search(s) and not ASIDE.search(s)]
        if found and not NO_DOUBT.search(report):
            return quote(re.sub(r"^.*(?=\bAs (?:discussed|described|more fully))", "", found[0]), DOUBT)
    return None


NO_LONGER = re.compile(r"(?i)(?:no longer|not) be relied|(?:further|preclude) reliance|not rely")
TITLE_LEFT = re.compile(r"^(?:Dismissal|Resignation|Termination) of .{0,90}? Firm\W+")
SAYS = {
    "3.01": NOT_MET,
    "4.02": re.compile(r"(?i)rel(?:y|ied|iance)|restat|error"),
    "late": re.compile(r"(?i)unable to file|not (?:be )?(?:able|filed|received|completed?)|additional time|delay"),
}


def _reason(text: str) -> str | None:
    """Why a report is late: the sentence that says so and the next one, which holds the reason."""
    # The form's own instruction, printed above the company's answer.
    asked = re.search(
        r"(?i)state below in reasonable detail.{0,260}?prescribed time period\.?(?: ?\(attach[^)]*\))?", text
    )
    start = asked or re.search(r"(?i)part iii\b.{0,20}narrative", text)
    body = text[start.end() :] if start else text
    body = re.split(r"(?i)\bpart iv\b|other information \(1\)", body)[0]
    parts = [s.strip() for s in sentences(body)]
    at = next((i for i, s in enumerate(parts) if SAYS["late"].search(s) and len(s) > 40), None)
    if at is None:
        at = next((i for i, s in enumerate(parts) if len(s) > 60), None)
    if at is None:
        return None
    if re.search(r"(?i)described below|reasons? below|following reasons?", parts[at]) and len(parts) > at + 1:
        at += 1  # that sentence only points to the reason
    both = " ".join(parts[at : at + 2])
    return both if len(both) <= 700 else f"{both[:700].rsplit(' ', 1)[0]} …"


def _understand(form: str, items: set[str], text: str) -> dict:
    """{listing, auditor, words}: which kind of notice it is, and the company's own words for each."""
    out: dict = {"listing": None, "auditor": None, "words": {}}
    if "3.01" in items:
        out["listing"] = listing(text, items)
        body = section(text, "3.01")
        wanted = CLOSED if out["listing"] == "fixed" else NOT_MET
        out["words"]["listing"] = quote(body, wanted) or quote(body, ANY)
    if "4.01" in items:
        out["auditor"] = auditor(text)
        body = section(text, "4.01")
        left = resigned_at(body)
        said = re.compile(re.escape(left.group())) if left else ANY
        words = quote(body, said)
        out["words"]["auditor"] = words and TITLE_LEFT.sub("", words)
    if "4.02" in items:
        body = section(text, "4.02")
        out["words"]["restated"] = quote(body, NO_LONGER) or quote(body, SAYS["4.02"])
    if form.startswith("NT "):
        out["words"]["late"] = _reason(text)
    if form == "10-K":
        out["words"]["concern"] = concern(text)
    return out


def items_of(filing) -> set[str]:
    return {c.strip() for c in (getattr(filing, "items", "") or "").split(",") if c.strip()}


def understand(filing) -> dict | None:
    """What the text says. It never changes, so each filing is read once. None if it could not be read."""
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS understood (id TEXT PRIMARY KEY, found TEXT NOT NULL)")
        key = f"{VERSION} {filing.accession_no}"
        row = con.execute("SELECT found FROM understood WHERE id=?", (key,)).fetchone()
    if row:
        return json.loads(row[0])
    try:
        text = plain(joined(*with_accounts(filing)))
        if len(text) < 300:
            raise ValueError("the filing is empty")
    except Exception:
        log.warning("Filing %s could not be read", filing.accession_no, exc_info=True)
        return None
    found = _understand(filing.form, items_of(filing), text)
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.execute("INSERT OR REPLACE INTO understood VALUES (?, ?)", (key, json.dumps(found)))
    return found


def events_of(filing) -> list[str]:
    """What happened, in plain words. Only the two broad headings need the text, so few filings are read."""
    if filing.form in FORMS:
        return [FORMS[filing.form]]
    codes = items_of(filing)
    names = {c: ITEMS_8K[c] for c in sorted(codes) if c in ITEMS_8K}
    if codes & {"3.01", "4.01"}:
        read = understand(filing) or {"listing": "unclear", "auditor": "unclear"}
        if "3.01" in codes:
            names["3.01"] = LISTING[read["listing"]]
        if "4.01" in codes:
            names["4.01"] = AUDITOR[read["auditor"]]
    return list(names.values()) or ["Reported an event"]


def harmless(filing) -> set[str]:
    """Item codes whose text shows an ordinary event, so they are not worth an alert by themselves."""
    if "3.01" not in items_of(filing):
        return set()
    read = understand(filing)
    return {"3.01"} if read and read["listing"] in ("moving", "takeover") else set()
