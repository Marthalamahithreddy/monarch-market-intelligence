"""When a company's debt is due, next to the cash it has.

The annual report gives the long-term debt by the year in which it must be paid back. That table is up to a year old,
so what is due within a year comes from the newest balance sheet, which can be a quarterly one. The report before gave
some of the same years, which shows what was paid back, put off or added since.
"""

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
SHORT = ("ShortTermBorrowings", "CommercialPaper", "ShortTermBankLoansAndNotesPayable")
CASH = ("CashAndCashEquivalentsAtCarryingValue",)
# About one company in seven gives its cash only together with money that is set aside for something.
CASH_ALL = ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",)
ASIDE = ("RestrictedCashCurrent", "RestrictedCashAndCashEquivalentsAtCarryingValue")
ASIDE_LONG = ("RestrictedCashNoncurrent", "RestrictedCashAndCashEquivalentsNoncurrent")
CASH_AND_MORE = ("CashCashEquivalentsAndShortTermInvestments",)
# What a company can sell within days. Each uses one of these names.
INVESTED = (
    "MarketableSecuritiesCurrent",
    "ShortTermInvestments",
    "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent",
    "OtherShortTermInvestments",
)
# Teladoc has nothing but convertible notes, and gives them under no other name.
CONVERTIBLE_DUE = ("ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent")
CONVERTIBLE_LATER = ("ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable")
# All of the debt in one figure, without a word on when it is due. The first one has some leases in it.
WITH_LEASES = "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"
IN_ONE = (WITH_LEASES, "DebtLongtermAndShorttermCombinedAmount", "LongTermDebt")
OWED = ("Liabilities",)
REST = (CONVERTIBLE_DUE, CONVERTIBLE_LATER, IN_ONE, OWED, ("StockholdersEquity",))
GROUPS = (
    ALL_LONG,
    LONG_LATER,
    LONG_DUE,
    ALL_DUE,
    SHORT,
    CASH,
    CASH_ALL,
    ASIDE,
    ASIDE_LONG,
    CASH_AND_MORE,
    INVESTED,
    *REST,
)
WANTED = {"Assets", "Deposits", LATER, *BY_YEAR, *(tag for group in GROUPS for tag in group)}

SAME = 0.03  # two figures this close are the same debt under two names
EXACT = 0.005
PLACED = 0.93  # the table gives what must be paid back, and the balance sheet a little less or more
MOVED, OF_FIVE = 0.25, 0.1  # a year is pointed out if it moved by this share of itself, and of the five years' debt
TOO_MUCH = 2  # times the debt. Then the table is about something else, or in another unit


def _lends(sic: str | int | None, day: dict) -> bool:
    """Banks, brokers and insurers. Much of their cash is there for their customers."""
    code = int(sic) if str(sic or "").isdigit() else 0
    if code == 6199:  # American Express, but also MARA, which mines bitcoin and holds no money of others
        return "Deposits" in day
    return 6000 <= code < 6200 or code == 6211 or 6300 <= code < 6400


def _rank(fact) -> tuple:
    return fact.form_type.startswith("10-K"), fact.filing_date


def _balances(facts) -> dict[date, dict[str, object]]:
    """The figure for each line on each day. An annual report's own goes before what later quarters repeat."""
    found: dict[date, dict[str, object]] = {}
    for f in facts:
        tag = f.concept.rpartition(":")[2]
        if tag not in WANTED or f.numeric_value is None or f.period_start or f.dimensions:
            continue
        if not f.period_end or not f.accession or not (f.form_type or "").startswith(("10-K", "10-Q")):
            continue
        day = found.setdefault(f.period_end, {})
        if tag not in day or _rank(f) >= _rank(day[tag]):
            day[tag] = f
    return found


def _first(day: dict, tags: tuple[str, ...]) -> float | None:
    return next((float(day[t].numeric_value) for t in tags if t in day), None)


def _short_term(day: dict, long_due: float | None) -> float | None:
    """Loans for less than a year, which the table by year leaves out."""
    short, due = _first(day, SHORT), _first(day, ALL_DUE)
    if None not in (due, long_due):
        return max(0.0, due - long_due)
    if short is not None and long_due and abs(short - long_due) <= SAME * long_due:
        return 0.0  # IBM gives the part of its long-term debt that is due under both names
    return short


def _within_a_year(day: dict) -> float | None:
    long_due, due = _first(day, LONG_DUE), _first(day, ALL_DUE)
    if due is not None:
        return max(due, long_due or 0.0)
    short = _short_term(day, long_due)
    return None if short is None and long_due is None else (short or 0.0) + (long_due or 0.0)


def _tells_all(quarter: dict, annual: dict, first_year: float | None) -> bool:
    """Whether a quarterly report gives everything that is due. Some leave out the part of the long-term debt.

    T-Mobile has one figure for all of it, also in its annual report. Public Storage gives only its short-term loans.
    """
    if any(tag in quarter for tag in (*LONG_DUE, *ALL_DUE)):
        return True
    short, due = _first(annual, SHORT), _within_a_year(annual)  # an empty `annual` allows no such exception
    return short is not None and max(due or 0.0, first_year or 0.0) <= short * (1 + SAME)


def _cash(day: dict) -> float | None:
    cash = _first(day, CASH)
    if cash is None and (everything := _first(day, CASH_ALL)) is not None:
        cash = max(0.0, everything - (_first(day, ASIDE) or 0.0) - (_first(day, ASIDE_LONG) or 0.0))
    if cash is None:
        return _first(day, CASH_AND_MORE)
    return max(cash + (_first(day, INVESTED) or 0.0), _first(day, CASH_AND_MORE) or 0.0)


def _long_term(day: dict, first_year: float | None) -> float | None:
    """All of the long-term debt, with the part due within a year."""
    total, later, due = _first(day, ALL_LONG), _first(day, LONG_LATER), _first(day, LONG_DUE)
    if later is None:
        return total
    short, all_due = _first(day, SHORT), _first(day, ALL_DUE)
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


def _source(day: dict, end: date, cik: int) -> dict:
    newest = max(day.values(), key=_rank)
    return {"date": end.isoformat(), "url": filing_url(cik, newest.accession)}


def _money(day: dict) -> str:
    return getattr(next(iter(day.values())), "unit", None) or "USD"


def _newest(days: dict) -> date | None:
    return max((d for d, found in days.items() if "Assets" in found), default=None)


def debt_due(facts, cik: int, year_end: date, spare: float | None, sic: str | int | None = None) -> dict | None:
    """What is due within a year next to the cash, and all of it by year. `spare` is the last year's free cash flow."""
    days = _balances(facts)
    return _told(days, cik, year_end, spare, sic) or _convertible(days, cik, spare, sic)


def _convertible(days: dict, cik: int, spare: float | None, sic: str | int | None) -> dict | None:
    """Convertible notes that are due within a year, at a company that names no other debt."""
    end = _newest(days)
    day = days.get(end, {})
    due, lender = _first(day, CONVERTIBLE_DUE), _lends(sic, day)
    if not due:
        return None
    cash = _cash(day)
    now = {"due": due, "cash": cash, "quarterly": not _rank(day["Assets"])[0], **_source(day, end, cik), "newer": None}
    now["covered"] = None if lender else _covered(due, cash, spare)
    return {"now": now, "by_year": None, "spare": spare, "lender": lender, "currency": _money(day), "notes": True}


def otherwise(facts, cik: int, sic: str | int | None = None) -> dict | None:
    """What a company does give when nothing says what is due: its debt in one figure, or else all that it owes."""
    days = _balances(facts)
    end = _newest(days)
    if not end:
        return None
    # A year-end figure is worth more than none: GM gives all of its debt only once a year.
    recent = sorted((d for d in days if d <= end and (end - d).days < 370), reverse=True)
    at, debt, kind = end, None, None
    for d in recent:
        notes, whole = _first(days[d], CONVERTIBLE_LATER), _first(days[d], IN_ONE)
        found = whole or notes
        # Tractor Supply gives one loan of $150 million under the name for all of them, and owes $2.23 billion.
        if found and found >= PLACED * (_first(days[d], LONG_LATER) or 0.0):
            at, debt = d, found
            kind = "convertible" if found == notes else "leases" if WITH_LEASES in days[d] else "all"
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
        end, due = year_end, _within_a_year(annual)
        if first is not None:
            due = max(due or 0.0, first + (table["short"] or 0.0))
    if not table and (due is None or not due and not _long_term(annual, None)):
        return None  # nothing can be told, or there is no debt
    cash = _cash(days[end])
    now = {"due": due, "cash": cash, "quarterly": end != year_end, **_source(days[end], end, cik)}
    now["newer"] = last.isoformat() if last > end else None  # a report that does not give this figure
    now["covered"] = None if lender or due is None else _covered(due, cash, spare)
    return {
        "now": now if due is not None else None,
        "by_year": table
        and {**table, **of_table(annual, year_end), "before": before and of_table(days[before], before)},
        "spare": spare,
        "lender": lender,
        "currency": _money(annual),
        "notes": False,
    }
