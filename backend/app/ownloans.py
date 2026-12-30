"""Loans on the balance sheet that the official names do not show to be due within a year.

The SEC's data has only the figures with an official name. Essential Utilities gives its short-term loans as
"LoansPayableCurrentNotIncludedInCurrentPortionOfLongTermDebt", so its debt that is due would lack them without a word.
Evergy borrows against its customers' unpaid bills. The official name for that says nothing about when it is due: at
Evergy it stands among the current liabilities, and at Olin among the long-term debt. So the balance sheet decides.
"""

import re
from types import SimpleNamespace

from . import due
from .breakdown import _amount, _label

DEBT = re.compile(
    r"\b(loans?|borrowings?|notes?|commercial paper|debt|credit (?:facility|line|agreement)|lines? of credit"
    r"|debentures?|bonds?)\b",
    re.I,
)
# OPENLANE calls $1.8 billion of loans "obligations collateralized by finance receivables". Its official name says more.
NAMED = re.compile(r"Borrowings|LoansPayable|NotesPayable|NotesAndLoans|CommercialPaper|DebtCurrent|LinesOfCredit")
# What is bought from suppliers on credit, what customers left with it, and what is owed on other loans.
NO_DEBT = re.compile(
    r"accounts|trade|deposit|lease|interest|(?<!finance )receivable|suppl|\(note|\bless\b|net of|premium|exclud"
    r"|non-?current",
    re.I,
)
# What stands before the current liabilities: what the company has, and at a utility also its equity and long-term debt.
ABOVE = re.compile(r":(?:Assets|AssetsCurrent)$|StockholdersEquity|MinorityInterest|Capitalization|Noncurrent")
OFFICIAL = {*due.LONG_DUE, *due.ALL_DUE, *due.SHORT, *due.ON_TOP, *due.CONVERTIBLE_DUE, due.BY_YEAR[0]}


def _days(report) -> dict[str, str]:
    """The day of each balance, by its mark. Those of a part of the company are left out."""
    return {
        c.get("id"): (day.text or "").strip()[:10]
        for c in report.iter("xbrli:context")
        if (day := next(c.iter("xbrli:instant"), None)) is not None
        and next(c.iter("xbrldi:explicitmember", "xbrldi:typedmember"), None) is None
    }


def own_loans(report) -> list[dict]:
    """What the balance sheet lists as a loan due within a year, and the official names do not have."""
    days = _days(report)
    facts = [f for f in report.iter("ix:nonfraction") if f.get("contextref") in days]
    ends = [f for f in facts if f.get("name") == "us-gaap:LiabilitiesCurrent"]
    if not ends:
        return []
    last = max(days[f.get("contextref")] for f in ends)
    of_day = [f for f in facts if days[f.get("contextref")] == last]
    end = next(f for f in ends if f in of_day)
    sheet = [f for f in of_day if [*f.iterancestors("table")][-1:] == [*end.iterancestors("table")][-1:]]
    names = [f.get("name") or "" for f in sheet[: sheet.index(end)]]
    start = max((i + 1 for i, name in enumerate(names) if ABOVE.search(name)), default=0)
    # The notes to the accounts can give the same amount under a name that is counted already, alone or in a sum.
    day: dict[str, SimpleNamespace] = {}
    for f in of_day:
        tag = (f.get("name") or "").rpartition(":")[2]
        if tag in due.WANTED and (amount := _amount(f)) is not None:
            day.setdefault(tag, SimpleNamespace(numeric_value=amount))
    known = [v.numeric_value for tag, v in day.items() if tag in OFFICIAL]
    known += [v for v in (due._loans(day), due._within_a_year(day)) if v]
    found = []
    for fact, name in zip(sheet[start:], names[start:], strict=False):
        label, amount = _label(fact), _amount(fact) or 0.0
        tag = name.rpartition(":")[2]
        if tag in OFFICIAL or amount <= 0 or not (DEBT.search(label) or NAMED.search(tag)) or NO_DEBT.search(label):
            continue
        if not any(abs(amount - k) <= due.SAME * amount for k in known):
            found.append({"name": label, "amount": amount, "date": last})
    return found
