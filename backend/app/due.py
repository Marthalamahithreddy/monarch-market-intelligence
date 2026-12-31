"""When a company's debt is due, next to the cash it has.

The annual report gives the long-term debt by the year in which it must be paid back. That table is up to a year old,
so what is due within a year comes from the newest balance sheet, which can be a quarterly one. The report before gave
some of the same years, which shows what was paid back, put off or added since.
"""

import re
from datetime import date, timedelta

from .filed import filing_url

BY_YEAR = [
    f"LongTermDebtMaturitiesRepaymentsOfPrincipal{when}"
    for when in ("InNextTwelveMonths", "InYearTwo", "InYearThree", "InYearFour", "InYearFive")
]
LATER = "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"
ALL_LONG = ("LongTermDebt",)
LONG_LATER = ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations")
LONG_DUE = ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent")
ALL_DUE = ("DebtCurrent",)
ALL_SHORT = ("ShortTermBorrowings",)
SHORT = (*ALL_SHORT, "CommercialPaper", "ShortTermBankLoansAndNotesPayable")
# Other loans for less than a year, which come on top where no figure has all of them. The first is NextEra's and
# Charter's, and Delta has its fuel card under the second. IDEXX has a line of credit.
CREDIT = ("LinesOfCreditCurrent",)
ON_TOP = ("OtherShortTermBorrowings", "ShortTermNonBankLoansAndNotesPayable", *CREDIT)
LOANS = ("ShortTermBorrowings", "ShortTermBankLoansAndNotesPayable", "ShortTermNonBankLoansAndNotesPayable")
# Loans against what customers owe. The name does not say when they are due: soon at Evergy, in two years at Olin.
UNSURE = ("TransfersAccountedForAsSecuredBorrowingsAssociatedLiabilitiesCarryingAmount",)
OFTEN = 5  # days. CREDIT also stands for the size of a credit line. A real balance is in every report
CASH = ("CashAndCashEquivalentsAtCarryingValue",)
# About one company in seven gives its cash only together with money that is set aside for something.
CASH_ALL = ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",)
ASIDE = ("RestrictedCashCurrent", "RestrictedCashAndCashEquivalentsAtCarryingValue")
ASIDE_LONG = ("RestrictedCashNoncurrent", "RestrictedCashAndCashEquivalentsNoncurrent")
CASH_AND_MORE = ("CashCashEquivalentsAndShortTermInvestments",)
# What a company can sell within days. Some give one total, others what is for sale and what is held until it is paid.
INVESTED = ("MarketableSecuritiesCurrent", "ShortTermInvestments")
FOR_SALE = (
    "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent",
    "OtherShortTermInvestments",
    "AvailableForSaleSecuritiesCurrent",  # until 2018
)
HELD = (
    "DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossCurrent",
    "HeldToMaturitySecuritiesCurrent",
)
# LyondellBasell gives the funds that are in its cash a second time, as investments. Its totals do not show that.
COUNTED_TWICE = {(1489393, "MarketableSecuritiesCurrent")}
# What else a company can turn into money within a year. With the cash it cannot be more than the total.
CURRENT, STOCK, OWED_SOON = ("AssetsCurrent",), ("InventoryNet",), ("LiabilitiesCurrent",)
OWED_TO_IT = ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent")
# Teladoc has nothing but convertible notes, and gives them under no other name.
CONVERTIBLE_DUE = ("ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent")
CONVERTIBLE_LATER = ("ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable")
# Dropbox gives its bank loan as a line of credit, the part due soon as CREDIT and the rest as this.
CREDIT_LATER = ("LongTermLineOfCredit",)
# All of the debt in one figure, without a word on when it is due. The first one has some leases in it.
WITH_LEASES = "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"
IN_ONE = (WITH_LEASES, "DebtLongtermAndShorttermCombinedAmount", "LongTermDebt")
OWED = ("Liabilities",)
REST = (CONVERTIBLE_DUE, CONVERTIBLE_LATER, CREDIT_LATER, IN_ONE, OWED, ("StockholdersEquity",))
GROUPS = (
    ALL_LONG,
    LONG_LATER,
    LONG_DUE,
    ALL_DUE,
    SHORT,
    ON_TOP,
    UNSURE,
    OWED_SOON,
    CASH,
    CASH_ALL,
    ASIDE,
    ASIDE_LONG,
    CASH_AND_MORE,
    INVESTED,
    FOR_SALE,
    HELD,
    CURRENT,
    STOCK,
    OWED_TO_IT,
    *REST,
)
WANTED = {"Assets", "Deposits", LATER, *BY_YEAR, *(tag for group in GROUPS for tag in group)}

DUE_NAME = re.compile(r"(?:Debt|Notes|Loans|Borrowings)\w*Current$")  # and not "Noncurrent"
SAME = 0.03  # two figures this close are the same debt under two names
EXACT = 0.005
PLACED = 0.93  # the table gives what must be paid back, and the balance sheet a little less or more
STEP = 0.05  # of the newest amount. A year that went up by less from one report to the next stayed the same
MOVED, OF_FIVE = 0.25, 0.1  # a year is pointed out if it moved by this share of itself, and of the five years' debt
BACK, LEAST_BACK = 10, 3  # annual reports looked back on, and the fewest that show a course
TOO_MUCH = 2  # times the debt. Then the table is about something else, or in another unit


def _lends(sic: str | int | None, day: dict) -> bool:
    """Banks, brokers and insurers. Much of their cash is there for their customers."""
    code = int(sic) if str(sic or "").isdigit() else 0
    if code == 6199:  # American Express, but also MARA, which mines bitcoin and holds no money of others
        return "Deposits" in day
    return 6000 <= code < 6200 or code == 6211 or 6300 <= code < 6400


def _rank(fact) -> tuple:
    return fact.form_type.startswith("10-K"), fact.filing_date


def _balances(facts, cik: int = 0) -> dict[date, dict[str, object]]:
    """The figure for each line on each day. An annual report's own goes before what later quarters repeat."""
    found: dict[date, dict[str, object]] = {}
    for f in facts:
        tag = f.concept.rpartition(":")[2]
        if (
            tag not in WANTED
            or (cik, tag) in COUNTED_TWICE
            or f.numeric_value is None
            or f.period_start
            or f.dimensions
        ):
            continue
        if not f.period_end or not f.accession or not (f.form_type or "").startswith(("10-K", "10-Q")):
            continue
        day = found.setdefault(f.period_end, {})
        if tag not in day or _rank(f) >= _rank(day[tag]):
            day[tag] = f
    for tag in CREDIT:
        if sum(1 for day in found.values() if tag in day and day[tag].numeric_value) < OFTEN:
            for day in found.values():
                day.pop(tag, None)
    return {end: day for end, day in found.items() if day}


def _as_first_told(facts, days: dict, cik: int) -> dict[date, dict[str, object]]:
    """Each day as its own annual report gave it, line by line. Later reports leave out what was sold since.

    A line that the first report lacks, or has as zero, comes from a later one. If the two are a hundred times apart,
    the first had the wrong unit, as at Vertex. Howmet later gave its debt that was due the same amount under two names,
    so the two do not add up.
    """
    first: dict[date, tuple] = {}
    for f in facts:
        if f.concept.rpartition(":")[2] == "Assets" and f.period_end and (f.form_type or "").startswith("10-K"):
            first[f.period_end] = min(first.get(f.period_end, (date.max, "")), (f.filing_date, f.accession or ""))
    own = _balances([f for f in facts if f.period_end in first and f.accession == first[f.period_end][1]], cik)

    def holds(tag: str, d: date) -> bool:
        a, b = abs(own[d][tag].numeric_value), abs(days[d][tag].numeric_value) if tag in days[d] else 0.0
        if tag in LONG_DUE and b and b == _first(days[d], ALL_SHORT):
            return False
        return not b or bool(a) and max(a, b) < 100 * min(a, b)

    return {d: day | {t: f for t, f in own.get(d, {}).items() if holds(t, d)} for d, day in days.items()}


def _under_new_names(facts, days: dict, year_end: date) -> dict[date, dict[str, object]]:
    """The debt that is due, in quarterly reports that give it another official name than the annual one did.

    Oracle's was DebtCurrent in May 2026 and NotesPayableCurrent from August on. A quarterly report repeats the balance
    of the year's end, and there both names have the same amount, to the dollar, so they are one line.
    """
    annual = days.get(year_end, {})
    names = {float(annual[t].numeric_value): t for t in (*ALL_DUE, *LONG_DUE) if t in annual}
    given: dict[date, dict[str, object]] = {}
    for f in facts:
        tag = f.concept.rpartition(":")[2]
        if (
            DUE_NAME.search(tag)
            and tag not in WANTED
            and (f.form_type or "").startswith("10-Q")
            and f.period_end
            and f.period_end >= year_end
            and not (f.period_start or f.dimensions or f.numeric_value is None)
        ):
            given.setdefault(f.period_end, {})[tag] = f
    same = {tag: names[f.numeric_value] for tag, f in given.pop(year_end, {}).items() if f.numeric_value in names}
    found = dict(days)
    for end, lines in given.items():
        new = {f.numeric_value: (same[tag], f) for tag, f in lines.items() if tag in same and f.numeric_value}
        day = days.get(end, {})
        if len(new) == 1 and not any(tag in day for tag in (*ALL_DUE, *LONG_DUE)):
            (name, fact), nothing = *new.values(), 0.0 in names
            if not (nothing and _loans(day)):  # two lines that were both empty need not be the same
                found[end] = day | {name: fact}
    return found


def _first(day: dict, tags: tuple[str, ...]) -> float | None:
    return next((float(day[t].numeric_value) for t in tags if t in day), None)


def _loans(day: dict) -> float | None:
    """All loans for less than a year."""
    whole, some = _first(day, ALL_SHORT), _first(day, SHORT)
    # Only a balance sheet that sets apart what is due within a year says that these are.
    on_top = [_first(day, (tag,)) for tag in ON_TOP if any(t in day for t in OWED_SOON)]
    if whole is not None or not any(on_top):
        return some
    # Apple gave its commercial paper of 2019 under two names.
    return (some or 0.0) + sum(v for v in on_top if v and not (some and abs(v - some) <= SAME * some))


def _all_due(day: dict) -> float | None:
    """The company's own figure for all that is due, unless its short-term loans alone are more.

    Domo has a zero there and a loan of $3.8 million beside it. Commercial paper is not used to correct it, because NXP
    gives the size of its programme under that name.
    """
    due, long_due = _first(day, ALL_DUE), _first(day, LONG_DUE) or 0.0
    loans = max((_first(day, (tag,)) or 0.0 for tag in LOANS), default=0.0)
    if due is None or loans <= due * (1 + SAME):
        return due
    return loans + long_due if abs(due - long_due) <= SAME * due else loans


def _short_term(day: dict, long_due: float | None) -> float | None:
    """Loans for less than a year, which the table by year leaves out."""
    short, due = _loans(day), _all_due(day)
    if None not in (due, long_due):
        return max(0.0, due - long_due)
    if short is not None and long_due and abs(short - long_due) <= SAME * long_due:
        return 0.0  # IBM gives the part of its long-term debt that is due under both names
    return short


def _within_a_year(day: dict) -> float | None:
    long_due, due = _first(day, LONG_DUE), _all_due(day)
    if due is not None:
        return max(due, long_due or 0.0)
    short = _short_term(day, long_due)
    if short is None and long_due is None:
        return None
    both = (short or 0.0) + (long_due or 0.0)
    # Beside a figure for all short-term loans, a larger one for others can only be the sum of all, as at the TVA.
    return max(both, _first(day, ON_TOP[:1]) or 0.0) if _first(day, ALL_SHORT) else both


def _tells_all(quarter: dict, annual: dict, first_year: float | None) -> bool:
    """Whether a quarterly report gives everything that is due. Some leave out the part of the long-term debt.

    T-Mobile has one figure for all of it, also in its annual report. Public Storage gives only its short-term loans.
    """
    if any(tag in quarter for tag in (*LONG_DUE, *ALL_DUE)):
        return True
    short, due = _loans(annual), _within_a_year(annual)  # an empty `annual` allows no such exception
    return short is not None and max(due or 0.0, first_year or 0.0) <= short * (1 + SAME)


def _cash(day: dict) -> float | None:
    cash = _first(day, CASH)
    if cash is None and (everything := _first(day, CASH_ALL)) is not None:
        cash = max(0.0, everything - (_first(day, ASIDE) or 0.0) - (_first(day, ASIDE_LONG) or 0.0))
    if cash is None:
        return _first(day, CASH_AND_MORE)
    invested = _first(day, INVESTED)
    if invested is None:
        invested = (_first(day, FOR_SALE) or 0.0) + (_first(day, HELD) or 0.0)
    all_of_it = max(cash + invested, _first(day, CASH_AND_MORE) or 0.0)
    current = _first(day, CURRENT)
    if current is None:
        return all_of_it
    # Target names the investments that are in its cash a second time. Vir adds some that it keeps for longer.
    room = current * (1 + EXACT) - (_first(day, STOCK) or 0.0) - (_first(day, OWED_TO_IT) or 0.0)
    return next((c for c in (all_of_it, cash + invested) if c <= room), cash)


def _long_term(day: dict, first_year: float | None) -> float | None:
    """All of the long-term debt, with the part due within a year."""
    total, later, due = _first(day, ALL_LONG), _first(day, LONG_LATER), _first(day, LONG_DUE)
    if later is None:
        return total
    short, all_due = _loans(day), _first(day, ALL_DUE)
    if None not in (short, all_due, due) and all_due > 1.1 * (short + due):
        later -= all_due - short - due  # Chevron counts loans due within a year as long-term, and can put them off
    parts = later + (due if due is not None else first_year or 0.0)
    if total is None or total < 0.9 * later:
        return parts  # Marriott gives one small loan under the name for all of it
    return parts if due and total <= later * (1 + SAME / 3) else total  # Cintas gives only the later part


def _years_on(day: date, years: int) -> date:
    """A year that ends in the first days of January belongs to the year before."""
    day -= timedelta(days=7)
    return date(day.year + years, day.month, 28)


def _begins_later(given: list, later: float | None, day: dict) -> bool:
    """Whether the table leaves out the first year and is marked as if it did not.

    ManpowerGroup lists 2027 to 2030 under the names for 2026 to 2029. Then the years add up to the debt that is due
    after a year, to the dollar, and the first of them is not what the balance sheet gives for the next twelve months.
    """
    first, rest = _first(day, LONG_DUE), _first(day, LONG_LATER)
    if not first or not rest:
        return False
    apart = abs(sum(v for v in (*given, later) if v) - rest)
    return apart <= min(0.1 * first, EXACT * rest) and abs((given[0] or 0.0) - first) > 0.1 * first


def _table(day: dict) -> tuple[list, float | None]:
    """The five years and everything after them, as the report gives them."""
    given, later = [_first(day, (tag,)) for tag in BY_YEAR], _first(day, (LATER,))
    if not _begins_later(given, later, day):
        return given, later
    *given, sixth = [_first(day, LONG_DUE), *given]
    return given, later if sixth is None else sixth + (later or 0.0)


def by_year(day: dict, end: date) -> dict | None:
    """The debt by the year it is due, and what the report gives no year for. None if it cannot be told."""
    given, later = _table(day)
    known = [v for v in (*given, later) if v is not None]
    if not sum(known) or min(known) < 0:
        return None
    total = _long_term(day, given[0])
    if total is None and (None in given or later is None):
        return None  # Berkshire names four years only, and nothing says how much is missing
    if total and sum(known) > TOO_MUCH * total:
        return None
    # A full table that adds up to the loans is complete. The balance sheet can have leases on top, as at Target.
    full = None not in (*given, later) and sum(known) >= PLACED * (_first(day, ALL_LONG) or float("inf"))
    rest = total - sum(known) if total and not full and sum(known) < PLACED * total else None
    if rest is None:  # everything has its place, so what the report leaves out is nothing
        given, later = [v or 0.0 for v in given], later or 0.0
    long_due = _first(day, LONG_DUE) or given[0] or 0.0
    short = _short_term(day, long_due) or 0.0
    first, balance = given[0] or 0.0, _first(day, LONG_DUE)
    if balance is not None and first - balance > SAME * first and abs(first - balance - short) <= SAME * first:
        short = 0.0  # LyondellBasell's table has the short-term loans in its first year
    return {
        "years": [{"until": _years_on(end, i).isoformat(), "amount": v} for i, v in enumerate(given, 1)],
        "later": later,
        "rest": rest,
        "short": short if short > SAME * long_due else None,  # less is only a rounding between two tables
    }


def _year_before(table: dict, days: dict, year_end: date) -> date | None:
    """Put what the annual report before gave for the same year next to each year. Its last day, or None."""
    ended = next(
        (d for d in sorted(days, reverse=True) if 350 <= (year_end - d).days <= 380 and _has_years(days[d])), None
    )
    old = ended and by_year(days[ended], ended)
    if not old:
        return None
    given = {y["until"]: y["amount"] for y in old["years"]}
    five = max(sum(y["amount"] or 0.0 for y in t["years"]) for t in (table, old))
    for year in table["years"]:
        now, before = year["amount"], given.get(year["until"])
        year["before"] = before
        if None not in (now, before):
            by = abs(now - before)
            year["moved"] = by > 0 and by >= MOVED * max(now, before) and by >= OF_FIVE * five
    return ended if any(y["before"] is not None for y in table["years"]) else None


def _at_year_end(annual: dict, table: dict | None) -> float | None:
    """What an annual report says is due within a year."""
    due, first = _within_a_year(annual), table and table["years"][0]["amount"]
    return due if first is None else max(due or 0.0, first + (table["short"] or 0.0))


def over_years(days: dict, cik: int, year_end: date, lender: bool) -> dict | None:
    """What was due within a year in each of the last ten annual reports, and the cash of that day. Newest first.

    Each also has what it gave for the years after, so that a year can be followed through several reports. A report
    that does not say what was due stays in the list without a figure, because leaving it out would hide the gap.
    """
    rows, unit = [], _money(days[year_end])
    for ago in range(BACK):
        near = [d for d in days if abs((_years_on(year_end, -ago) - _years_on(d, 0)).days) <= 31]
        # Only a year's end stands in an annual report with all that the company has.
        near = [d for d in near if "Assets" in days[d] and _rank(days[d]["Assets"])[0] and _money(days[d]) == unit]
        if not near:
            rows.append(None)
            continue
        end = max(near)
        day = days[end]
        table = by_year(day, end) if _has_years(day) else None
        told = table or any(tag in day for tag in ((*ALL_DUE,) if lender else (*LONG_DUE, *ALL_DUE)))
        due = _at_year_end(day, table) if told else None
        own = {t: f for t, f in day.items() if t in (*BY_YEAR, LATER)} if table else day
        rows.append(
            {**_source(own, end, cik), "due": due, "cash": None if lender else _cash(day)}
            | {"years": [{"until": y["until"], "amount": y["amount"]} for y in table["years"]] if table else []}
        )
    while rows and (rows[-1] is None or rows[-1]["due"] is None):
        rows.pop()
    rows = [r or {"date": _years_on(year_end, -i).isoformat(), "due": None} for i, r in enumerate(rows)]
    known = sum(r["due"] is not None for r in rows)
    if known < LEAST_BACK or known <= len(rows) / 2:
        return None
    return {"reports": rows, "rising": _rising(rows)}


def _rising(rows: list[dict]) -> list[dict]:
    """Years whose debt went up in at least two reports in a row, and by enough to matter, with what each one gave."""
    newest = rows[0].get("years") or []
    five, found = sum(y["amount"] or 0.0 for y in newest), []
    for year in newest:
        gave = [next((y["amount"] for y in r.get("years", []) if y["until"] == year["until"]), None) for r in rows]
        last = 0  # how far back it went up from report to report
        while last + 1 < len(gave) and None not in gave[last : last + 2]:
            if gave[last] - gave[last + 1] < max(STEP * gave[0], 1):
                break
            last += 1
        by = (gave[0] or 0.0) - (gave[last] or 0.0)
        if last >= 2 and by >= MOVED * gave[0] and by >= OF_FIVE * five:
            amounts = [{"date": rows[i]["date"], "amount": gave[i]} for i in range(last, -1, -1)]
            found.append({"until": year["until"], "reports": amounts})
    return found


def _has_years(day: dict) -> bool:
    """Its own table, from an annual report."""
    return any(tag in day and day[tag].form_type.startswith("10-K") for tag in BY_YEAR)


def _covered(due: float, cash: float | None, spare: float | None) -> str | None:
    """What pays for the debt that is due: "cash", "year" with a year of free cash flow on top, or "neither"."""
    if cash is None:
        return None
    if due <= cash:
        return "cash"
    if spare is None:
        return None
    return "year" if due <= cash + spare else "neither"


def _perhaps(day: dict, annual: dict, table: dict | None) -> float | None:
    """A loan that may be due within a year on top of the rest, because nothing says when it is."""
    amount = _first(day, UNSURE) if OWED_SOON[0] in day else None  # at an insurer it is what it owes for lent shares
    if not amount or max(_first(day, ALL_SHORT) or 0.0, _first(day, ALL_DUE) or 0.0) >= amount:
        return None  # those names have all that is due, as at American Electric Power. OPENLANE gives a zero there
    before, later = _first(annual, UNSURE), [y["amount"] or 0.0 for y in table["years"][1:]] if table else []
    if before and any(abs(before - v) <= EXACT * before for v in later):
        return None  # the table has it in a later year, as at Olin
    return amount


def _source(day: dict, end: date, cik: int) -> dict:
    newest = max(day.values(), key=_rank)
    return {"date": end.isoformat(), "url": filing_url(cik, newest.accession)}


def _money(day: dict) -> str:
    return getattr(next(iter(day.values())), "unit", None) or "USD"


def _newest(days: dict) -> date | None:
    return max((d for d, found in days.items() if "Assets" in found), default=None)


def debt_due(facts, cik: int, year_end: date, spare: float | None, sic: str | int | None = None) -> dict | None:
    """What is due within a year next to the cash, and all of it by year. `spare` is the last year's free cash flow."""
    days = _under_new_names(facts, _balances(facts, cik), year_end)
    if found := _told(days, cik, year_end, spare, sic):
        return found | {"over_years": over_years(_as_first_told(facts, days, cik), cik, year_end, found["lender"])}
    return _convertible(days, cik, spare, sic)


def _convertible(days: dict, cik: int, spare: float | None, sic: str | int | None) -> dict | None:
    """Convertible notes and loans that are due within a year, at a company that names no other long-term debt."""
    end = _newest(days)
    day = days.get(end, {})
    notes, lender = _first(day, CONVERTIBLE_DUE), _lends(sic, day)
    credit = _first(day, CREDIT) if _first(day, CREDIT_LATER) else None
    # Datavault has short-term notes beside its convertible ones. Elsewhere such loans alone are not all that is due.
    known = any(tag in day for tag in (*CONVERTIBLE_DUE, *CONVERTIBLE_LATER)) and not _first(day, LONG_LATER)
    if known and not credit and any(tag in day for tag in OWED_SOON):
        credit = _loans(day)
    due = (notes or 0.0) + (credit or 0.0)
    if not due:
        return None
    cash = _cash(day)
    now = {"due": due, "cash": cash, "quarterly": not _rank(day["Assets"])[0], **_source(day, end, cik), "newer": None}
    now["covered"] = None if lender else _covered(due, cash, spare)
    return {"now": now, "by_year": None, "spare": spare, "lender": lender, "currency": _money(day), "notes": not credit}


def otherwise(facts, cik: int, sic: str | int | None = None) -> dict | None:
    """What a company does give when nothing says what is due: its debt in one figure, or else all that it owes."""
    days = _balances(facts, cik)
    end = _newest(days)
    if not end:
        return None
    # A year-end figure is worth more than none: GM gives all of its debt only once a year.
    recent = sorted((d for d in days if d <= end and (end - d).days < 370), reverse=True)
    at, debt, kind = end, None, None
    for d in recent:
        notes, whole = _first(days[d], CONVERTIBLE_LATER), _first(days[d], IN_ONE)
        credit = _first(days[d], CREDIT_LATER)
        found = whole or (notes or 0.0) + (credit or 0.0)
        # Tractor Supply gives one loan of $150 million under the name for all of them, and owes $2.23 billion.
        if found and found >= PLACED * (_first(days[d], LONG_LATER) or 0.0):
            at, debt = d, found
            kind = "convertible" if found == notes and not credit else "leases" if WITH_LEASES in days[d] else "all"
            break
    else:
        if part := next((d for d in recent if _first(days[d], LONG_LATER)), None):
            at, debt, kind = part, _first(days[part], LONG_LATER), "later"
    day = days[at]
    owed, equity, assets = (_first(day, tags) for tags in (OWED, ("StockholdersEquity",), ("Assets",)))
    if owed is None and assets is not None and equity is not None:
        owed = assets - equity
    if not debt and not owed:
        return None
    return {
        **_source(day, at, cik),
        "debt": debt,
        "kind": kind,
        "owed": owed,
        "cash": _cash(day),
        "own_pct": 100 * equity / assets if equity and assets else None,
        "lender": _lends(sic, day),
        "currency": _money(day),
    }


def _told(days: dict, cik: int, year_end: date, spare: float | None, sic: str | int | None) -> dict | None:
    annual = days.get(year_end)
    if not annual:
        return None

    def of_table(day: dict, end: date) -> dict:
        return _source({t: f for t, f in day.items() if t in (*BY_YEAR, LATER)}, end, cik)

    table = by_year(annual, year_end)
    before = table and _year_before(table, days, year_end)
    last = max((d for d, found in days.items() if "Assets" in found), default=year_end)
    lender = _lends(sic, annual)
    if not table and not any(tag in annual for tag in (*LONG_DUE, *ALL_DUE)):
        if lender or _long_term(annual, None) is None:
            return None  # JPMorgan and Realty Income give only their short-term loans, a part of what is due
    first = table and table["years"][0]["amount"]
    end, due = last, None
    if last > year_end and _tells_all(days[last], {} if lender else annual, first):
        due = _within_a_year(days[last])
    if due is None:
        end, due = year_end, _at_year_end(annual, table)
    if not table and (due is None or not due and not _long_term(annual, None)):
        return None  # nothing can be told, or there is no debt
    cash = _cash(days[end])
    # The newest report can be the next annual one, whose yearly figures are not there yet.
    quarterly = end != year_end and not ("Assets" in days[end] and _rank(days[end]["Assets"])[0])
    now = {"due": due, "cash": cash, "quarterly": quarterly, **_source(days[end], end, cik)}
    now["newer"] = last.isoformat() if last > end else None  # a report that does not give this figure
    now["covered"] = None if lender or due is None else _covered(due, cash, spare)
    now["perhaps"] = None if lender else _perhaps(days[end], annual, table)
    if now["perhaps"] and now["covered"] != "neither":
        now["covered"] = None
    return {
        "now": now if due is not None else None,
        "by_year": table
        and {**table, **of_table(annual, year_end), "before": before and of_table(days[before], before)},
        "spare": spare,
        "lender": lender,
        "currency": _money(annual),
        "notes": False,
    }
