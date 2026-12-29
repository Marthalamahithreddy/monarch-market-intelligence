"""How strong each company's business is: its sales, profit, cash and debt, for all companies at once.

The SEC gives one figure of every company in a single answer (its "frames"). About 200 answers cover the market, and
they go through the same rules as the company page, so both agree. A small helper program asks for them once a week and
keeps a short table. It ends afterwards, which gives the computer back the memory that the figures took.
"""

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import requests

from . import feeds
from .config import DATA, sec_identity

log = logging.getLogger(__name__)
FIELDS = ["sales_growth", "sales_growth_3y", "margin", "profit_run", "cash_margin", "debt_years"]
FEED = "SEC: all companies"
SAVED = DATA / "saved" / "strength.json"
FRAMES = "https://data.sec.gov/api/xbrl/frames/us-gaap/{}/{}/{}.json"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
WEEK = 7 * 86400
AGAIN = 3600  # seconds until the next try after one that failed
LONGEST = 15 * 60  # seconds for the helper
AT_ONCE = 3  # requests. The SEC allows ten a second, and other pages ask it too
FEWEST = 2000  # companies. With fewer, something is wrong with the answers, and the last table stays
RUN = 10  # years of profit that are counted
OLDEST = timedelta(days=490)  # a company whose last full year ended before this has stopped reporting

SALES = [
    "Revenues",
    "RevenuesNetOfInterestExpense",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "RevenuesExcludingInterestAndDividends",
    "RegulatedAndUnregulatedOperatingRevenue",
    "RevenueFromRelatedParties",
    # Together, these are all sales of a bank
    "InterestIncomeExpenseNet",
    "NoninterestIncome",
]
PROFIT = [
    "NetIncomeLoss",
    "ProfitLoss",
    "NetIncomeLossAttributableToNoncontrollingInterest",
    "NetIncomeLossAvailableToCommonStockholdersBasic",
]
CASH = [
    "NetCashProvidedByUsedInOperatingActivities",
    "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsToAcquireOtherProductiveAssets",
    "PaymentsToAcquireOtherPropertyPlantAndEquipment",
    "PaymentsForConstructionInProcess",
]
DEBT = [
    "LongTermDebt",
    "LongTermDebtNoncurrent",
    "LongTermDebtAndCapitalLeaseObligations",
    "LongTermDebtCurrent",
    "LongTermDebtAndCapitalLeaseObligationsCurrent",
    "DebtCurrent",
    "ShortTermBorrowings",
    "CommercialPaper",
]
# What a company with loans pays for them, borrows or pays back in a year. One without debt gives none of these.
LOAN_COSTS = [
    "InterestExpense",
    "InterestExpenseDebt",
    "InterestExpenseNonoperating",
    "InterestPaidNet",
    "InterestPaid",
    "AmortizationOfFinancingCosts",
    "RepaymentsOfDebt",
    "RepaymentsOfLongTermDebt",
    "RepaymentsOfSecuredDebt",
    "ProceedsFromIssuanceOfLongTermDebt",
    "ProceedsFromIssuanceOfLongTermDebtAndCapitalSecuritiesNet",
]
# Loans under names that the company page does not add up, because they can be a part of the others.
OTHER_LOANS = [
    "ConvertibleDebtNoncurrent",
    "ConvertibleLongTermNotesPayable",
    "ConvertibleNotesPayable",
    "NotesPayable",
    "NotesAndLoansPayable",
    "LoansPayable",
    "SeniorNotes",
    "SecuredDebt",
    "LineOfCredit",
    "LinesOfCreditCurrent",
    "LongTermLineOfCredit",
    "OtherLongTermDebt",
    "DebtInstrumentCarryingAmount",
    "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree",
]
EPS, SHARES = "EarningsPerShareDiluted", "WeightedAverageNumberOfDilutedSharesOutstanding"
# Companies that report in these give dollars only as a rough help, at another rate each year.
OTHER_MONEY = ["CNY", "HKD", "CAD", "JPY", "SGD", "EUR"]
# These hold money for others, so their debt and the cash that comes in say little about them.
HOLDS_MONEY = re.compile(
    r"Bank|Insurance$|Reinsurance|Capital Markets|Brokerage|Asset Management|Consumer (Finance|Lending)|Mortgage"
    r"|Multi-Sector Holdings|Specialty Finance"
)


# Companies whose new parent took over the business in 2026, and the SEC number with their earlier reports.
MOVED = {
    2115436: 34088,  # Exxon Mobil
    2134688: 96021,  # Sysco
}


def wanted(today: date) -> list[tuple[str, str, str]]:
    """(tag, unit, period) of every answer that is needed. A year that has only begun is nearly empty."""
    years = range(today.year, today.year - RUN - 2, -1)
    this = today.year * 4 + (today.month - 1) // 3
    quarters = [f"CY{q // 4}Q{q % 4 + 1}I" for q in range(this, this - 8, -1)]
    out = [(tag, "USD", f"CY{y}") for tag in PROFIT for y in years]
    out += [(tag, "USD", f"CY{y}") for tag in SALES for y in years[:6]]
    out += [(tag, "USD", f"CY{y}") for tag in CASH + LOAN_COSTS for y in years[:3]]
    out += [(EPS, "USD-per-shares", f"CY{y}") for y in years[:3]] + [(SHARES, "shares", f"CY{y}") for y in years[:3]]
    out += [(tag, money, f"CY{y}") for tag in PROFIT[:2] for money in OTHER_MONEY for y in years[1:3]]
    return out + [(tag, "USD", q) for tag in DEBT + OTHER_LOANS for q in quarters]


def _profit(own: dict[tuple[str, date], float], end: date) -> float | None:
    """The profit that belongs to the shareholders.

    An answer holds the last figure of a report, and for profit that can be a rounded one in the text, or one that
    includes the part of other owners. The whole group's profit less that part is exact.
    """
    ours, group, others, common = (own.get((tag, end)) for tag in PROFIT)
    if None not in (group, others) and others != ours:  # Keurig Dr Pepper gives its own profit as that of the others
        return group - others
    per_share, shares = own.get((EPS, end)), own.get((SHARES, end))
    if ours and per_share and shares:
        # Arista's profit reads 3,511 there, in millions.
        off_by = abs(per_share * shares / ours)
        unit = next((u for u in (1e3, 1e6) if 0.8 < off_by / u < 1.25), None)
        if unit and abs(ours) * unit > 1e6:
            return abs(ours) * unit * (1 if per_share > 0 else -1)
    return next((v for v in (ours, group, common) if v is not None), None)


def _full_years(rows: list[dict]) -> list[dict]:
    """Amazon's quarterly reports also give the last twelve months, which are not one of its years."""
    out: list[dict] = []
    for row in rows:
        end = date.fromisoformat(row["period_end"])
        if not out or (end - date.fromisoformat(out[-1]["period_end"])).days > 330:
            out.append(row)
    return out


def _run(rows: list[dict]) -> int | None:
    """Years with a profit in a row, up to the last full one. A missing year ends the count, and a new year end not."""
    if rows[-1]["net_income"] is None:
        return None
    count, after = 0, None
    for r in reversed(rows[-RUN:]):
        end = date.fromisoformat(r["period_end"])
        if (r["net_income"] or 0) <= 0 or (after and (after - end).days > 600):
            break
        count, after = count + 1, end
    return count


def _three_years(rows: list[dict]) -> float | None:
    """Growth of sales a year over the last three years, in percent."""
    if len(rows) < 4 or any(r["revenue_growth"] is None for r in rows[-3:]):
        return None
    first, last = rows[-4]["revenue"], rows[-1]["revenue"]
    return ((last / first) ** (1 / 3) - 1) * 100 if first > 0 and last > 0 else None


def _figures(rows: list[dict], debt: float | None) -> dict:
    last = rows[-1]
    before = rows[-2]["net_income"] if len(rows) > 1 else None
    sales, cash = last["revenue"], last["operating_cash_flow"]
    growth, margin = last["revenue_growth"], last["net_margin"]
    # Comfort Systems gave one quarter's sales as the year's, and Medline's are in thousands. Sales do not halve while
    # the profit grows, and a profit above all sales says nothing about the business.
    odd = growth is not None and growth < -50 and before and (last["net_income"] or 0) > before > 0
    fits = not odd and (margin is None or margin <= 100)
    kept = last["free_cash_flow"]
    found = {
        "sales_growth": growth if fits else None,
        "sales_growth_3y": _three_years(rows) if fits else None,
        "margin": margin if fits else None,
        "profit_run": _run(rows),
        "cash_margin": kept / sales * 100 if fits and kept is not None and sales and sales > 0 else None,
        "debt_years": debt / cash if debt is not None and cash and cash > 0 else None,
    }
    out = {k: None if v is None else round(v, 1) for k, v in found.items()}
    if found["debt_years"] and not out["debt_years"]:
        out["debt_years"] = 0.1  # a little is not none
    return {"year_end": last["period_end"], **out}


def compute(answers: dict[tuple[str, str, str], list], today: date) -> dict[int, dict]:
    """SEC number → figures. Each answer is a list of (company, start, end, value)."""
    import pandas as pd

    from .financials import BEFORE, add_ratios, annual_from_facts, join_before

    given: dict[int, dict[tuple[str, date], float]] = defaultdict(dict)
    foreign: set[int] = set()
    for (tag, unit, _), found in answers.items():
        if unit in OTHER_MONEY:
            foreign.update(cik for cik, *_ in found)
            continue
        for cik, start, end, value in found:
            day = date.fromisoformat(end)
            if not start or 340 <= (day - date.fromisoformat(start)).days <= 380:
                given[cik][tag, day] = value

    for new, old in MOVED.items():
        given[new] = {**given.get(old, {}), **given.get(new, {})}

    def years(cik: int) -> list[dict]:
        own = given.get(cik, {})
        for end in {e for tag, e in own if tag in PROFIT and tag != PROFIT[2]}:
            own["NetIncomeLoss", end] = _profit(own, end)
        facts = [
            SimpleNamespace(
                concept=tag,
                numeric_value=value,
                period_start=None if tag in DEBT else end - timedelta(days=364),
                period_end=end,
                filing_date=today,
                accession="-",
                form_type="10-K",
                dimensions=None,
            )
            for (tag, end), value in own.items()
            if tag not in (EPS, SHARES, *LOAN_COSTS, *OTHER_LOANS)
        ]
        return _full_years(annual_from_facts(facts, cik, pd.Series(dtype=float)))

    out = {}
    for cik in given.keys() - foreign:
        rows = years(cik)
        if not rows or today - date.fromisoformat(rows[-1]["period_end"]) > OLDEST:
            continue
        for number in BEFORE.get(cik, ()):
            rows = join_before(years(number), rows)
        out[cik] = _figures(add_ratios(rows), _debt(given[cik], rows[-1]))
    return out


def _debt(own: dict[tuple[str, date], float], last: dict) -> float | None:
    """The debt in the newest report, which can be a quarterly one. Compass had none at the end of 2025, and then
    borrowed 3 billion.

    No figure does not mean no debt. It counts as none only if nothing says that there are loans.
    """
    from .financials import CONCEPTS, total_debt

    end, sales = date.fromisoformat(last["period_end"]), last["revenue"] or 0
    for day in sorted({d for tag, d in own if tag in DEBT and d > end}, reverse=True):
        lines = {name: next((own[t, day] for t in tags if (t, day) in own), None) for name, tags in CONCEPTS.items()}
        if (debt := total_debt(lines)[0]) is not None:
            break
    else:
        debt = last["debt"]
    if last["debt"] and debt < last["debt"] / 2:
        debt = last["debt"]  # Knight-Swift's quarterly reports name only a part of it
    if debt:
        # PulteGroup gives 44 million as its long-term debt, and 1.6 billion of notes beside it.
        named = max((v for (tag, day), v in own.items() if tag in OTHER_LOANS and day >= end), default=0)
        return debt if named <= 1.5 * debt else None
    since = [(tag, abs(value)) for (tag, day), value in own.items() if (day - end).days > (-400 if debt is None else 0)]
    if any(value > 0 for tag, value in since if tag in OTHER_LOANS):
        return None
    # A little is paid even for a bank loan that is ready and not used.
    paid = any(value > 0.001 * sales for tag, value in since if tag in LOAN_COSTS)
    return None if debt is None and (paid or sales <= 0) else 0


def _ask(session: requests.Session, what: tuple[str, str, str]) -> list:
    """One answer. The SEC says "not found" where no company gave such a figure."""
    for wait in (2, 10, 30, None):
        try:
            answer = session.get(FRAMES.format(*what), timeout=60)
            if answer.status_code == 404:
                return []
            answer.raise_for_status()
            return [(d["cik"], d.get("start"), d["end"], d["val"]) for d in answer.json()["data"]]
        except (requests.RequestException, ValueError, KeyError):
            if wait is None:
                raise
            time.sleep(wait)
    raise AssertionError


def build(today: date) -> dict:
    """Ask the SEC for everything and work out the table. One failed answer stops it, because a gap misleads."""
    session = requests.Session()
    session.headers["User-Agent"] = sec_identity() or ""
    listed = session.get(TICKERS, timeout=60)
    listed.raise_for_status()
    asked = wanted(today)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = list(pool.map(lambda what: _ask(session, what), asked))
    figures = compute(dict(zip(asked, found, strict=True)), today)
    if len(figures) < FEWEST:
        raise ValueError(f"the SEC sent figures of only {len(figures)} companies")
    companies = {c["ticker"]: figures[c["cik_str"]] for c in listed.json().values() if c["cik_str"] in figures}
    return {"made": today.isoformat(), "companies": companies}


_lock = threading.Lock()
_tried = 0.0
_kept: tuple[float, dict] = (0.0, {})


def table() -> dict:
    """The saved table, or an empty one."""
    global _kept
    try:
        written = SAVED.stat().st_mtime
        if written != _kept[0]:
            _kept = (written, json.loads(SAVED.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}
    return _kept[1]


def keep_current() -> bool:
    """Make the table if there is none, or if it is a week old. Returns whether it was made."""
    global _tried
    if not sec_identity() or not _lock.acquire(blocking=False):
        return False
    try:
        fresh = SAVED.exists() and time.time() - SAVED.stat().st_mtime < WEEK
        if fresh or time.time() - _tried < AGAIN:
            return False
        _tried = time.time()
        quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        done = subprocess.run(
            [sys.executable, "-m", "app.strength"],
            cwd=Path(__file__).resolve().parent.parent,
            env={**os.environ, "SEC_IDENTITY": sec_identity()},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=LONGEST,
            **quiet,
        )
        if done.returncode:
            raise RuntimeError(done.stderr.strip().rsplit("\n", 1)[-1] or "the helper stopped")
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        feeds.failed(FEED, exc)
        raise
    finally:
        _lock.release()
    feeds.worked(FEED)
    return True


def state() -> dict:
    """What the Market page says about these figures."""
    made = table().get("made")
    if made:
        return {"state": "ready", "made": made}
    if not sec_identity():
        return {"state": "contact", "made": None}
    return {"state": "coming" if _lock.locked() or not _tried else "failed", "made": None}


def add(rows: list[dict]) -> None:
    """Put the figures into the rows of the screener. A company without them gets nulls."""
    companies = table().get("companies", {})
    for row in rows:
        own = companies.get(row["symbol"], {})
        for field in FIELDS:
            row[field] = own.get(field)
        if HOLDS_MONEY.search(row["industry"]) and row["sector"] in ("Financials", "Real Estate"):
            row["cash_margin"] = row["debt_years"] = None


def _helper() -> None:
    made = build(date.today())
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    partial = SAVED.with_suffix(".partial")
    partial.write_text(json.dumps(made), encoding="utf-8")
    partial.replace(SAVED)


if __name__ == "__main__":
    _helper()
