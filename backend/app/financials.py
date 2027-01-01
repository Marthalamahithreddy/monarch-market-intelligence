"""Annual financials from SEC filings, with Yahoo Finance as a labelled fallback.

SEC XBRL facts need three corrections before they line up across the years:
  1. Companies change the tag they use for the same line, so each line has a list of tags.
  2. A year is reported again in later filings, sometimes restated. We keep the newest figure,
     and separately remember when the year was first published so valuations avoid hindsight.
  3. Share counts and per-share figures in old filings predate later stock splits.
"""

import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from datetime import date, timedelta
from statistics import median

import pandas as pd
import yfinance as yf

from . import feeds, market, newest
from .cache import ttl_cache
from .config import sec_identity
from .due import debt_due, otherwise
from .filed import events_of, filing_url
from .screener import clean
from .spun import divide

log = logging.getLogger(__name__)

# In order of preference. Balance sheet lines are a point in time; the rest cover a period.
BUILDING = "PaymentsForConstructionInProcess"
CONTRACTS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
UTILITY = "RegulatedAndUnregulatedOperatingRevenue"
INTEREST, FEES = "InterestIncomeExpenseNet", "NoninterestIncome"
WHOLE = "AllSales"  # worked out by `with_all_sales`
CONCEPTS = {
    "revenue": [
        "Revenues",
        "RevenuesNetOfInterestExpense",
        WHOLE,
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueGoodsNet",
        "RevenuesExcludingInterestAndDividends",
        # All sales at companies that sell only this: Equifax, Prologis, Xcel Energy and Chipotle.
        "SalesRevenueServicesNet",
        "RealEstateRevenueNet",
        "RegulatedAndUnregulatedOperatingRevenue",
        "FoodAndBeverageRevenue",
    ],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    # The last one is after dividends on preferred shares. Booking Holdings gives its profit under no other name.
    "net_income": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "eps": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
    "shares": [
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
        "WeightedAverageNumberOfSharesOutstandingBasic",
    ],
    "operating_cash_flow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsToAcquireOtherProductiveAssets",
        "PaymentsToAcquireOtherPropertyPlantAndEquipment",
        BUILDING,
    ],
    "dividends_paid": ["PaymentsOfDividendsCommonStock", "PaymentsOfOrdinaryDividends", "PaymentsOfDividends"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "cash": [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    ],
    # Parts used to work out the lines above. They are not shown on their own.
    "_all_costs": ["CostsAndExpenses"],
    "_one_offs": ["RestructuringSettlementAndImpairmentProvisions"],
    "_from_related": ["RevenueFromRelatedParties"],
    "_equity_all": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "_equity_others": ["MinorityInterest"],
    "_long_term_total": ["LongTermDebt"],
    "_long_term_later": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "_long_term_due": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "_all_due": ["DebtCurrent"],
    "_short_term": ["ShortTermBorrowings", "CommercialPaper"],
}
# Disney files the sum of its divisions as operating income, before the head office, write-downs and restructuring.
BY_DIVISION = {1744489, 1001039}
EARNED = {
    "NetIncomeLoss",
    "ProfitLoss",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
}
ANOTHER = 1.5, 100  # times as much on the same day. Then two companies have filed under one number
SHOWN = 10  # years at first. The page has the earlier ones too, back to about 2007, when the SEC's data starts
FEWEST = 100_000  # shares. No listed company has fewer
SAME_YEAR = timedelta(days=20)  # the last day of a year can be given in two ways, such as October 31 and November 1
# Companies whose SEC number changed when a new parent took over the business, and the numbers before, newest first.
BEFORE = {
    1744489: (1001039,),  # Disney
    1652044: (1288776,),  # Alphabet, before that Google
    2012383: (1364742,),  # BlackRock
    1730168: (1649338, 1441634),  # Broadcom, before that Avago
    1739940: (701221,),  # Cigna
    1707925: (884905,),  # Linde, before that Praxair
    1613103: (64670,),  # Medtronic
    1835632: (1058057,),  # Marvell
    1757898: (1624899, 815065),  # STERIS
    1792044: (1623613, 69499),  # Viatris, before that Mylan
    1811074: (97517,),  # Texas Pacific Land
    2041610: (813828,),  # Paramount
}
YAHOO = {
    "revenue": "Total Revenue",
    "cost_of_revenue": "Cost Of Revenue",
    "gross_profit": "Gross Profit",
    "operating_income": "Operating Income",
    "net_income": "Net Income",
    "eps": "Diluted EPS",
    "shares": "Diluted Average Shares",
    "operating_cash_flow": "Operating Cash Flow",
    "capex": "Capital Expenditure",
    "dividends_paid": "Cash Dividends Paid",
    "assets": "Total Assets",
    "liabilities": "Total Liabilities Net Minority Interest",
    "equity": "Stockholders Equity",
    "cash": "Cash And Cash Equivalents",
    "debt": "Total Debt",
}


# Standard names for the numbered sections of an 8-K, in plain words.
def undo_spin_offs(parts: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """What to multiply Yahoo's past prices by, because it lowers those from before a spin-off."""
    after = pd.Series(1.0, index=index)
    for day, ratio in parts.items():
        after[after.index < day] *= ratio
    return after


def as_traded(frame: pd.DataFrame, symbol: str = "") -> pd.Series:
    """Closing prices as they were, in today's shares. Profit per share from before a spin-off needs these."""
    splits = frame.get("Stock Splits", pd.Series(dtype=float))
    return frame["Close"] * undo_spin_offs(divide(symbol, splits)[1], frame.index)


def split_factor(splits: pd.Series, after: date) -> float:
    """How many of today's shares one share became, counting splits after the given date."""
    later = splits[[d.date() > after for d in splits.index]] if len(splits) else splits
    return float(later.prod()) if len(later) else 1.0


def _concept(fact) -> str:
    return fact.concept.split(":")[-1]


def _days(fact) -> int | None:
    return (fact.period_end - fact.period_start).days if fact.period_start and fact.period_end else None


def _usable(fact) -> bool:
    return bool(
        fact.numeric_value is not None
        and fact.period_end
        and fact.filing_date
        and fact.accession
        and not fact.dimensions
    )


def total_debt(row: dict) -> tuple[float | None, str | None]:
    """Debt excluding most leases, and the line whose filing to link to.

    Companies split debt up differently. A part is never shown as if it were the whole: without
    a long-term figure the answer is unknown.
    """
    later, due = row["_long_term_later"], row["_all_due"]
    if None not in (due, row["_short_term"], row["_long_term_due"]):
        if due > 1.1 * (row["_short_term"] + row["_long_term_due"]):
            # Chevron: this includes short-term debt that the balance sheet counts as long-term.
            due = row["_short_term"]
    if later is not None and due is not None:
        return later + due, "_long_term_later"
    short = row["_short_term"] or 0
    # Marriott gives one small loan as "LongTermDebt". What is due later cannot be more than all of it.
    if row["_long_term_total"] is not None and row["_long_term_total"] >= 0.9 * (later or 0):
        return row["_long_term_total"] + short, "_long_term_total"
    if later is not None:
        return later + (row["_long_term_due"] or 0) + short, "_long_term_later"
    return None, None


def fill_gaps(row: dict, by_division: bool = False) -> None:
    """Work out lines that a company implies but does not tag, and repair wrong units."""
    sources = row["sources"]
    if by_division:
        known = None not in (row["revenue"], row["_all_costs"])
        row["operating_income"] = row["revenue"] - row["_all_costs"] - (row["_one_offs"] or 0) if known else None
        sources.pop("operating_income", None)
        if known:
            sources["operating_income"] = sources["_all_costs"]
    row["debt"], part = total_debt(row)
    if part:
        sources["debt"] = sources[part]
    everyone = row["_equity_all"] if row["_equity_all"] is not None else row["equity"]
    if row["liabilities"] is None and row["assets"] is not None and everyone is not None:
        row["liabilities"] = row["assets"] - everyone
        sources["liabilities"] = sources["assets"]
    if row["equity"] is None and row["_equity_all"] is not None:
        row["equity"] = row["_equity_all"] - (row["_equity_others"] or 0)
        sources["equity"] = sources["_equity_all"]
    if row["shares"] and row["eps"] and row["net_income"]:
        # Some filings, such as McDonald's, give the share count in thousands or millions.
        off_by = row["net_income"] / row["eps"] / row["shares"]
        row["shares"] *= next((unit for unit in (1e3, 1e6, 1e-3, 1e-6) if 0.8 < off_by / unit < 1.25), 1)
    if row["shares"] and row["shares"] < FEWEST:
        row["shares"] = None  # in a unit that nothing confirms


def confirm_gross_profit(rows: list[dict], yahoo: list[dict]) -> None:
    """Drop the cost of revenue unless the gross profit it implies agrees with a second source.

    A company can tag only part of its costs: UnitedHealth's covers products but not medical claims,
    and Ford's leaves out its lending arm. Gross profit the company reports itself is not affected.
    """
    theirs = {y["period_end"][:7]: y["gross_profit"] for y in yahoo if y["gross_profit"]}
    implied = [
        (r["revenue"] - r["cost_of_revenue"], theirs[r["period_end"][:7]])
        for r in rows
        if None not in (r["revenue"], r["cost_of_revenue"]) and r["period_end"][:7] in theirs
    ]
    if not implied or any(abs(ours - other) > 0.05 * abs(other) for ours, other in implied):
        for r in rows:
            r["cost_of_revenue"] = None
        return
    # The second source has only four years. Long before them, the company may have tagged another part of its costs.
    margins = [1 - r["cost_of_revenue"] / r["revenue"] if r["revenue"] and r["cost_of_revenue"] else None for r in rows]
    usual = median(m for m in margins[-SHOWN:] if m is not None)
    for r, margin in zip(rows[:-SHOWN], margins, strict=False):
        if margin is not None and abs(margin - usual) > 0.15:
            r["cost_of_revenue"] = None


def _merge_same_years(newest: dict[tuple[str, date], object], first_filed: dict[date, date]) -> None:
    """Deere's 2016 ended on October 31 in one report and on October 30 in later ones. Keep the later day given."""
    ends = sorted(first_filed)
    for one, other in zip(ends, ends[1:], strict=False):
        if other - one > SAME_YEAR:
            continue
        told = {e: max(f.filing_date for (_, d), f in newest.items() if d == e) for e in (one, other)}
        gone, keep = sorted((one, other), key=lambda e: told[e])
        for tag in [t for t, end in newest if end == gone]:
            newest.setdefault((tag, keep), newest.pop((tag, gone)))
        first_filed[keep] = min(first_filed[keep], first_filed.pop(gone))


def with_all_sales(facts) -> list:
    """The facts, and all sales of a bank or a utility that only gives those from contracts under a usual name.

    Western Alliance has 136 million from contracts, and 3.5 billion with the interest it earns. Duke Energy gives all
    of its sales under the name for utilities.
    """
    facts = list(facts)
    told: dict[tuple, dict[str, object]] = defaultdict(dict)
    for f in facts:
        if (tag := _concept(f)) in (*CONTRACTS, UTILITY, INTEREST, FEES) and _usable(f):
            told[f.accession, f.period_start, f.period_end][tag] = f
    for own in told.values():
        everything = [own[UTILITY].numeric_value] if UTILITY in own else []
        if INTEREST in own and FEES in own:
            everything.append(own[INTEREST].numeric_value + own[FEES].numeric_value)
        contracts = max((own[t].numeric_value for t in CONTRACTS if t in own), default=0)
        if everything and max(everything) > contracts:
            whole = copy(own.get(UTILITY) or own[INTEREST])
            whole.concept, whole.numeric_value = WHOLE, max(everything)
            facts.append(whole)
    return facts


def _prefer_all_sales(newest: dict[tuple[str, date], object]) -> None:
    """Some companies file a part of their sales as "Revenues", next to all of them. A part is smaller.

    All sales can also be the smaller figure, as at EQT, which takes away its losses on contracts for gas prices.
    """
    contracts = "RevenueFromContractWithCustomerExcludingAssessedTax"
    last = max((end for tag, end in newest if tag in ("Revenues", contracts)), default=None)
    all_in_contracts = last is not None and ("Revenues", last) not in newest
    for tag, end in list(newest):
        if tag != "Revenues":
            continue
        part = newest[tag, end]
        totals = [newest[t, end] for t in ("SalesRevenueNet", "SalesRevenueGoodsNet") if (t, end) in newest]
        # Procter & Gamble and Hasbro. A newer report can also give less because a business was sold, and is then right.
        if any(part.filing_date <= t.filing_date and part.numeric_value < 2 / 3 * t.numeric_value for t in totals):
            del newest[tag, end]
            continue
        # General Mills and BlackRock. Their latest report gives all sales as contracts, and no "Revenues".
        sales = newest.get((contracts, end))
        if sales and part.numeric_value < 2 / 3 * sales.numeric_value:
            related = newest.get(("RevenueFromRelatedParties", end))
            if all_in_contracts or (related and related.numeric_value == part.numeric_value):
                del newest[tag, end]


def _drop_part_of_spending(facts: dict[tuple[str, date], object]) -> None:
    """Leave what a company paid for building only where that is all it spends, as at American Electric Power.

    There, what it bought is the smaller figure in some year. A part cannot be larger than all of it. Welltower
    gives only the building, and other spending under names of its own.
    """
    ends = {end for tag, end in facts if tag == BUILDING}
    others = [t for t in CONCEPTS["capex"] if t != BUILDING]
    if not any(
        (t, end) in facts and 0 < facts[t, end].numeric_value < facts[BUILDING, end].numeric_value
        for end in ends
        for t in others
    ):
        for end in ends:
            del facts[BUILDING, end]


def _all_spending(found: list):
    """The fact that covers all spending on buildings and equipment, out of a company's own in the usual order.

    Xcel Energy gives 0 for one kind and billions for the other.
    """
    fact = next((f for f in found if f.numeric_value), found[0])
    return next((f for f in found if _concept(f) == BUILDING and f.numeric_value > fact.numeric_value), fact)


def _prefer_equity_that_balances(newest: dict[tuple[str, date], object], equities: dict[date, list]) -> None:
    """The oldest year in a report's table of equity is sometimes only a part of it, or has lost its minus sign.

    If that is the newest figure and it does not fit the balance sheet, an earlier report's figure that does is used.
    """

    def given(tag: str, end: date) -> float | None:
        return float(newest[tag, end].numeric_value) if (tag, end) in newest else None

    for end, told in equities.items():
        assets, liabilities = given("Assets", end), given("Liabilities", end)
        everyone = given(CONCEPTS["_equity_all"][0], end)
        if everyone is None and None not in (assets, liabilities):
            everyone = assets - liabilities
        if not assets or everyone is None:
            continue
        ours = everyone - (given("MinorityInterest", end) or 0)
        off = {id(f): min(abs(f.numeric_value - ours), abs(f.numeric_value - everyone)) / assets for f in told}
        if off[id(newest["StockholdersEquity", end])] > 0.05:
            fits = [f for f in told if off[id(f)] < 0.01]
            if fits:
                newest["StockholdersEquity", end] = max(fits, key=lambda f: f.filing_date)


def annual_from_facts(facts, cik: int, splits: pd.Series) -> list[dict]:
    """One dict per fiscal year, oldest first. `sources` maps each line to its filing."""
    facts = with_all_sales(facts)
    wanted = {tag for tags in CONCEPTS.values() for tag in tags}
    newest: dict[tuple[str, date], object] = {}
    first_filed: dict[date, date] = {}
    equities: dict[date, list] = {}
    for f in facts:
        tag = _concept(f)
        if tag not in wanted or not _usable(f):
            continue
        days = _days(f)
        annual = (f.form_type or "").startswith("10-K")
        # A 10-Q repeats the last year-end balance sheet, which fills in for a missing 10-K figure.
        if not annual and (days is not None or not (f.form_type or "").startswith("10-Q")):
            continue
        if days is not None and not 340 <= days <= 380:
            continue
        key = (tag, f.period_end)
        if tag == "StockholdersEquity":
            equities.setdefault(f.period_end, []).append(f)
        rank = (annual, f.filing_date)
        if key not in newest or rank > (newest[key].form_type.startswith("10-K"), newest[key].filing_date):
            newest[key] = f
        if days is not None and tag != "RevenueFromRelatedParties":
            first_filed[f.period_end] = min(f.filing_date, first_filed.get(f.period_end, f.filing_date))

    income_tags = CONCEPTS["net_income"] + CONCEPTS["revenue"]
    _prefer_equity_that_balances(newest, equities)
    _merge_same_years(newest, first_filed)
    _prefer_all_sales(newest)
    _drop_part_of_spending(newest)
    ends = sorted(d for d in first_filed if any((tag, d) in newest for tag in income_tags))
    rows = []
    sales_tag = None
    for end in ends:
        row = {"period_end": end.isoformat(), "filed": first_filed[end].isoformat(), "sources": {}}
        # Philip Morris counted the tax on cigarettes as sales until 2015. Growth across such a change means nothing.
        same, before = newest.get((sales_tag, end)), rows[-1]["revenue"] if rows else None
        sales_tag = next((t for t in CONCEPTS["revenue"] if (t, end) in newest), None)
        if same and before and before > 0:
            jumped = not 2 / 3 < newest[sales_tag, end].numeric_value / before < 1.5
            row["counted_anew"] = jumped and 2 / 3 < same.numeric_value / before < 1.5
        for line, tags in CONCEPTS.items():
            found = [newest[t, end] for t in tags if (t, end) in newest]
            fact = found[0] if found else None
            if line == "capex" and found:
                fact = _all_spending(found)
            value = float(fact.numeric_value) if fact else None
            if fact and line in ("shares", "eps"):
                factor = split_factor(splits, fact.filing_date)
                value = value * factor if line == "shares" else value / factor
            row[line] = value
            if fact:
                row["sources"][line] = filing_url(cik, fact.accession)
        fill_gaps(row, cik in BY_DIVISION)
        for extra in [line for line in CONCEPTS if line.startswith("_")]:
            row.pop(extra)
            row["sources"].pop(extra, None)
        rows.append(row)
    return rows


def annual_from_yahoo(symbol: str) -> list[dict]:
    with ThreadPoolExecutor(3) as pool:
        parts = pool.map(lambda part: getattr(yf.Ticker(symbol), part), ("income_stmt", "balance_sheet", "cashflow"))
        table = pd.concat(list(parts))
    table = table[~table.index.duplicated()]
    rows = []
    for end in sorted(table.columns):
        column = table[end]
        row = {line: clean(column.get(label)) for line, label in YAHOO.items()}
        if row["revenue"] is None and row["net_income"] is None:
            continue
        for line in ("capex", "dividends_paid"):
            row[line] = abs(row[line]) if row[line] is not None else None
        # Yahoo does not say when a year was published. 90 days covers the SEC's 10-K deadline.
        row |= {
            "period_end": end.date().isoformat(),
            "filed": (end.date() + timedelta(days=90)).isoformat(),
            "sources": {},
        }
        rows.append(row)
    return rows


def _ratio(top: float | None, bottom: float | None) -> float | None:
    return None if top is None or not bottom or bottom < 0 else top / bottom * 100


def add_ratios(rows: list[dict]) -> list[dict]:
    """Growth and profitability, in percent. A ratio with a missing or negative base is null."""
    for i, r in enumerate(rows):
        if r["gross_profit"] is None and r["revenue"] is not None and r["cost_of_revenue"] is not None:
            r["gross_profit"] = r["revenue"] - r["cost_of_revenue"]
            if "cost_of_revenue" in r["sources"]:
                r["sources"]["gross_profit"] = r["sources"]["cost_of_revenue"]
        prev = rows[i - 1] if i else None
        # Skip growth across a missing year, or it would be read as one year's growth.
        gap = (date.fromisoformat(r["period_end"]) - date.fromisoformat(prev["period_end"])).days if prev else 0
        change = _ratio(r["revenue"], prev["revenue"]) if prev and gap < 400 and not r.get("counted_anew") else None
        r["revenue_growth"] = change - 100 if change is not None else None
        r["gross_margin"] = _ratio(r["gross_profit"], r["revenue"])
        r["operating_margin"] = _ratio(r["operating_income"], r["revenue"])
        r["net_margin"] = _ratio(r["net_income"], r["revenue"])
        r["free_cash_flow"] = (
            r["operating_cash_flow"] - r["capex"]
            if r["operating_cash_flow"] is not None and r["capex"] is not None
            else None
        )
        if r["free_cash_flow"] is not None and "operating_cash_flow" in r["sources"]:
            r["sources"]["free_cash_flow"] = r["sources"]["operating_cash_flow"]
        r["return_on_equity"] = _ratio(r["net_income"], r["equity"])
    return rows


def trailing_eps(facts, splits: pd.Series) -> list[dict]:
    """Profit per share over the 12 months to each report, as first published, oldest first.

    For a quarterly report that is the last full year, plus this year so far, minus the same part of last year.
    """
    best: list[dict] = []
    for tag in CONCEPTS["eps"]:
        spans: dict[tuple[date, date], tuple[date, float]] = {}
        for f in facts:
            form = f.form_type or ""
            if _concept(f) != tag or not _usable(f) or not _days(f) or not form.startswith(("10-K", "10-Q")):
                continue
            key = (f.period_start, f.period_end)
            if key not in spans or f.filing_date < spans[key][0]:
                spans[key] = (f.filing_date, float(f.numeric_value) / split_factor(splits, f.filing_date))
        years = {end: found for (start, end), found in spans.items() if 340 <= (end - start).days <= 380}
        out = dict(years)
        for (start, end), (filed, value) in spans.items():
            days = (end - start).days
            if not 80 <= days <= 290 or end in years or any(e == end and s < start for s, e in spans):
                continue
            year = next((y for y in years if abs((start - y).days) <= 7), None)
            before = next(
                (v for (s, e), (_, v) in spans.items() if abs((end - e).days - 364) <= 10 >= abs((e - s).days - days)),
                None,
            )
            if year is not None and before is not None:
                out[end] = (filed, years[year][1] + value - before)
        rows = [{"period_end": e.isoformat(), "filed": f.isoformat(), "eps": v} for e, (f, v) in sorted(out.items())]
        if rows and (not best or rows[-1]["period_end"] > best[-1]["period_end"]):
            best = rows
    return best


def reports_in(facts) -> str:
    """The money a company keeps its books in. Enbridge and a few others give the SEC Canadian dollars."""
    known = [f for f in facts if _concept(f) == "Assets" and _usable(f)]
    return (max(known, key=lambda f: f.filing_date).unit if known else None) or "USD"


def in_own_money(close: pd.Series, currency: str) -> pd.Series:
    """Prices in the money of the company's books, at each day's exchange rate. Empty when there is no rate."""
    if currency == "USD":
        return close
    try:
        rate = market.daily(f"{currency}USD=X", market.ALL_YEARS, False)["Close"]
    except Exception:
        log.warning("No exchange rate for %s", currency, exc_info=True)
        return close.iloc[:0]
    return (close / rate.reindex(close.index, method="ffill")).dropna()


@ttl_cache(3600)
def in_dollars(currency: str | None) -> float | None:
    """What one unit of a currency is worth in US dollars, or None if that is not known now."""
    if currency in (None, "USD"):
        return None
    try:
        return float(market.daily(f"{currency}USD=X", 1, False)["Close"].dropna().iloc[-1])
    except Exception:
        log.warning("No exchange rate for %s", currency, exc_info=True)
        return None


def valuation(rows: list[dict], close: pd.Series, trailing: list[dict] = ()) -> list[dict]:
    """Weekly P/E and EV/sales, using only the figures already published on each date.

    P/E uses the last four quarters where `trailing` has them, and otherwise the last full year.
    """
    weekly = close.resample("W-FRI").last().dropna()
    out = []
    for day, price in weekly.items():
        known = [r for r in rows if r["filed"] <= day.date().isoformat()]
        if not known:
            continue
        r = known[-1]
        quarters = [t for t in trailing if t["filed"] <= day.date().isoformat()]
        eps = quarters[-1]["eps"] if quarters and quarters[-1]["period_end"] >= r["period_end"] else r["eps"]
        ev_sales = None
        if r["shares"] and r["revenue"] and r["cash"] is not None and r["debt"] is not None:
            ev_sales = (price * r["shares"] + r["debt"] - r["cash"]) / r["revenue"]
        out.append(
            {
                "date": min(day, close.index[-1]).date().isoformat(),
                "pe": clean(price / eps) if eps and eps > 0 else None,
                "ev_sales": clean(ev_sales),
            }
        )
    return out


def last_years(points: list[dict], years: int) -> list[dict]:
    """The end of a valuation history. What is usual for a company is judged by its recent years."""
    if not points:
        return []
    since = (pd.Timestamp(points[-1]["date"]) - pd.DateOffset(years=years)).date().isoformat()
    return [p for p in points if p["date"] > since]


def quarter_change(facts, cik: int) -> dict | None:
    """The latest 10-Q quarter next to the same quarter a year earlier."""
    lines = {"revenue": CONCEPTS["revenue"], "net_income": CONCEPTS["net_income"], "eps": CONCEPTS["eps"]}
    facts = with_all_sales(facts)
    wanted = {t for tags in lines.values() for t in tags}
    quarters: dict[tuple[str, date], object] = {}
    for f in facts:
        days = _days(f)
        if _concept(f) not in wanted or not _usable(f) or days is None or not 80 <= days <= 100:
            continue
        if not (f.form_type or "").startswith("10-Q"):
            continue
        key = (_concept(f), f.period_end)
        if key not in quarters or f.filing_date > quarters[key].filing_date:
            quarters[key] = f
    if not quarters:
        return None
    end = max(d for _, d in quarters)
    out = {"period_end": end.isoformat(), "url": None, "lines": []}
    for line, tags in lines.items():
        for tag in tags:
            now = quarters.get((tag, end))
            before = next((f for (t, d), f in quarters.items() if t == tag and 355 <= (end - d).days <= 375), None)
            if now:
                out["url"] = filing_url(cik, now.accession)
                out["lines"].append(
                    {
                        "line": line,
                        "now": float(now.numeric_value),
                        "year_ago": float(before.numeric_value) if before else None,
                    }
                )
                break
    return out


def annual_tag(facts, line: str) -> str | None:
    """The tag the latest annual report uses for a line."""
    years = {
        (_concept(f), f.period_end): f
        for f in facts
        if _concept(f) in CONCEPTS[line]
        and _usable(f)
        and (f.form_type or "").startswith("10-K")
        and 340 <= (_days(f) or 0) <= 380
    }
    last = max((end for _, end in years), default=None)
    if line == "capex":
        _drop_part_of_spending(years)
    found = [years[t, last] for t in CONCEPTS[line] if (t, last) in years]
    if not found:
        return None
    return _concept(_all_spending(found) if line == "capex" else found[0])


def quarters_from_facts(facts, cik: int, splits: pd.Series) -> list[dict]:
    """The latest 10-Q quarter and the same quarter a year earlier, oldest first. Empty without both."""
    facts = with_all_sales(facts)
    wanted = {tag for tags in CONCEPTS.values() for tag in tags}
    newest: dict[tuple[str, date | None, date], object] = {}
    for f in facts:
        if _concept(f) not in wanted or not _usable(f) or not (f.form_type or "").startswith("10-Q"):
            continue
        key = (_concept(f), f.period_start, f.period_end)
        if key not in newest or f.filing_date > newest[key].filing_date:
            newest[key] = f

    income_tags = CONCEPTS["net_income"] + CONCEPTS["revenue"]
    ends = {end for (tag, _, end), f in newest.items() if tag in income_tags and 80 <= (_days(f) or 0) <= 100}
    if not ends:
        return []
    last = max(ends)
    year_ago = next((d for d in ends if 350 <= (last - d).days <= 380), None)
    if year_ago is None:
        return []

    def value(tag: str, end: date) -> tuple[float, object] | None:
        spans = sorted((f for (t, _, e), f in newest.items() if t == tag and e == end), key=lambda f: _days(f) or 0)
        if not spans:
            return None
        f = spans[0]
        if (_days(f) or 90) <= 100:  # a balance, or the quarter itself
            return (float(f.numeric_value), f) if _days(f) is None or _days(f) >= 80 else None
        # Cash flows are reported from the start of the year. Take away the part up to the last quarter.
        for (t, start, e), before in newest.items():
            if t == tag and start == f.period_start and 80 <= (end - e).days <= 100:
                return float(f.numeric_value) - float(before.numeric_value), f
        return None

    rows = []
    for end in (year_ago, last):
        row = {"period_end": end.isoformat(), "sources": {}}
        for line, tags in CONCEPTS.items():
            if line == "capex":
                # Tags for this differ in meaning: Delta has one for ground equipment alone.
                tags = [t for t in tags if t == annual_tag(facts, line)]
            if not line.startswith("_"):
                tags = [t for t in tags if value(t, last) and value(t, year_ago)]
            found = next((v for t in tags if (v := value(t, end))), None)
            row[line] = found[0] if found else None
            if found:
                if line in ("shares", "eps"):
                    factor = split_factor(splits, found[1].filing_date)
                    row[line] = found[0] * factor if line == "shares" else found[0] / factor
                row["sources"][line] = filing_url(cik, found[1].accession)
        fill_gaps(row, cik in BY_DIVISION)
        for extra in [line for line in CONCEPTS if line.startswith("_")]:
            row.pop(extra)
            row["sources"].pop(extra, None)
        rows.append(row)
    return rows


def latest_pair(data: dict) -> list[dict]:
    """The newest report's figures and those a year before it: a quarter if one is newer than the last full year."""
    quarters, annual = data["quarters"], data["annual"]
    if quarters and (not annual or quarters[-1]["period_end"] > annual[-1]["period_end"]):
        return quarters
    return annual[-2:]


def _years_before(company, rows: list[dict], splits: pd.Series) -> list[dict]:
    """The years that were filed under earlier SEC numbers. Without them the rest is still right.

    They are only joined if both numbers give about the same profit for a year that they share. It may be restated.
    """
    import edgar

    known = rows
    for number in BEFORE.get(company.cik, ()):
        try:
            old = annual_from_facts(list(edgar.Company(number).get_facts() or []), number, splits)
        except Exception:
            log.warning("The years under the earlier number %s could not be read", number, exc_info=True)
            break
        joined = join_before(old, known)
        if joined is known:
            break
        known = joined
    return known[: -len(rows)]


def join_before(old: list[dict], rows: list[dict]) -> list[dict]:
    """Put the years of an earlier SEC number before the others. If the two do not agree, `rows` comes back."""
    known = {r["period_end"]: r["net_income"] for r in rows}
    both = [(r["net_income"], known.get(r["period_end"])) for r in old]
    if not any(a and b and abs(a - b) <= 0.05 * abs(b) for a, b in both):
        return rows
    first = date.fromisoformat(min(known))
    return [r for r in old if first - date.fromisoformat(r["period_end"]) > timedelta(days=300)] + rows


def recent_filings(company, limit: int = 6) -> list[dict]:
    # The latest thousand or so are enough. Banks have many thousands more, which take 30 seconds.
    forms = ["8-K", "10-Q", "10-K", "NT 10-Q", "NT 10-K"]
    latest = company.get_filings(form=forms, amendments=False, trigger_full_load=False)
    return [
        {
            "form": f.form,
            "filed": str(f.filing_date),
            "events": events_of(f),
            "url": filing_url(company.cik, f.accession_no),
        }
        for f in (latest.head(limit) if latest else [])
    ]


def taken_over(facts: list) -> date | None:
    """When a company filed its first annual report under a number that was another company's before, or None.

    Republic Airways took over Mesa's number at the SEC in 2025. Its first report gives other total assets for the end
    of 2024 than Mesa's own did, 2.8 billion instead of 0.4. So all that was filed before is about Mesa. A company that
    only corrected its figures, as PENN did, still has the same sales or profit for a year as before.
    """
    told: dict[date, list[tuple[date, float]]] = {}
    for f in facts:
        if _concept(f) == "Assets" and f.numeric_value and not f.period_start and not f.dimensions:
            if f.filing_date and (f.form_type or "").startswith("10-K"):
                told.setdefault(f.period_end, []).append((f.filing_date, float(f.numeric_value)))
    since = None
    for given in told.values():
        given.sort()
        first, last = given[0][1], given[-1][1]
        times = max(first, last) / min(first, last) if min(first, last) > 0 else 1.0
        if ANOTHER[0] <= times <= ANOTHER[1]:  # more is a mistake with thousands and millions
            begins = min(day for day, value in given if abs(value - last) <= 0.05 * last)
            since = max(since or begins, begins)
    if not since:
        return None
    earned: dict[tuple, tuple[set, set]] = {}
    for f in facts:
        if _concept(f) in EARNED and f.numeric_value and f.period_start and not f.dimensions and f.filing_date:
            # Not in a proxy statement: Republic's still has the profits of Mesa.
            if (f.period_end - f.period_start).days > 340 and f.form_type in ("10-K", "10-KT"):
                given = earned.setdefault((_concept(f), f.period_start, f.period_end), (set(), set()))
                given[f.filing_date >= since].add(float(f.numeric_value))
    if any(abs(a - b) <= 0.1 * abs(b) for old, new in earned.values() for a in old for b in new):
        return None
    return since


def of_one_company(facts: list) -> list:
    """Without what another company filed under the same number."""
    since = taken_over(facts)
    return [f for f in facts if f.filing_date and f.filing_date >= since] if since else facts


@ttl_cache(6 * 3600)
def _sec(symbol: str) -> dict:
    import edgar

    edgar.set_identity(sec_identity())
    with ThreadPoolExecutor(2) as pool:  # Yahoo answers while the SEC's files are read
        second, dividing = pool.submit(annual_from_yahoo, symbol), pool.submit(lambda: yf.Ticker(symbol).splits)
        company = edgar.Company(symbol)
        facts = list(company.get_facts() or [])
        facts += newest.missing(company, facts)
    since, facts = taken_over(facts), of_one_company(facts)
    splits = dividing.result()
    if len(splits):
        splits = divide(symbol, splits)[0]  # a spin-off does not change anyone's number of shares
    rows = annual_from_facts(facts, company.cik, splits)
    if not rows:
        raise market.DataUnavailable("no annual 10-K data")
    rows = _years_before(company, rows, splits) + rows
    try:
        yahoo = second.result()
    except Exception:
        log.warning("No second source for %s", symbol, exc_info=True)
        yahoo = []
    confirm_gross_profit(rows, yahoo)
    quarters = quarters_from_facts(facts, company.cik, splits)
    if rows[-1]["cost_of_revenue"] is None:
        for q in quarters:
            q["cost_of_revenue"] = None  # not confirmed for the year, so not trusted for a quarter
    try:
        filings = recent_filings(company)
    except Exception:
        log.warning("Recent filings unavailable for %s", symbol, exc_info=True)
        filings = []
    last = rows[-1]
    known = None not in (last["operating_cash_flow"], last["capex"])
    spare = last["operating_cash_flow"] - last["capex"] if known else None
    year_end = date.fromisoformat(last["period_end"])
    due = debt_due(facts, company.cik, year_end, spare, company.sic)
    due = due or newest.debt_by_part(company, facts, year_end, spare)
    return {
        "currency": reports_in(facts),
        "annual": rows,
        "quarters": quarters,
        "quarter": quarter_change(facts, company.cik),
        "debt_due": due,
        "debt_known": None if due else otherwise(facts, company.cik, company.sic),
        "filings": filings,
        "trailing": trailing_eps(facts, splits),
        "own_since": since and since.isoformat(),
    }


@ttl_cache(3600)
def financials(symbol: str) -> dict:
    result, note = None, None
    if not sec_identity():
        note = "Add your SEC contact in Settings to see up to 20 years with links to each filing."
    else:
        try:
            result = {"source": "sec", **_sec(symbol)}
            feeds.worked("SEC: filings")
        except market.DataUnavailable:
            note = "The SEC has no annual reports to read for this company, so these figures come from Yahoo Finance."
        except Exception as exc:
            feeds.failed("SEC: filings", exc)
            log.warning("SEC data unavailable for %s", symbol, exc_info=True)
            note = "SEC filings could not be read for this company, so these figures come from Yahoo Finance."
    if result is None:
        rows = annual_from_yahoo(symbol)
        if not rows:
            raise market.DataUnavailable(f"No financial statements found for {symbol}.")
        result = {
            "source": "yahoo",
            "annual": rows,
            "quarters": [],
            "quarter": None,
            "filings": [],
            "debt_due": None,
            "debt_known": None,
            "currency": market.profile(symbol)["currency"],
        }
    # Copy so the cached SEC rows are not modified.
    years = add_ratios([{**r, "sources": dict(r["sources"])} for r in result["annual"]])
    result["earlier"], result["annual"] = years[:-SHOWN], years[-SHOWN:]
    result["quarters"] = add_ratios([{**r, "sources": dict(r["sources"])} for r in result["quarters"]])
    trailing = result.pop("trailing", [])
    # Yahoo's figures in another currency cannot be set against a price in dollars. One share can stand for several.
    foreign = result["source"] == "yahoo" and market.profile(symbol)["currency"] not in (None, "USD")
    close = in_own_money(
        as_traded(market.daily(symbol, market.ALL_YEARS, False), symbol), result.get("currency") or "USD"
    )
    result["valuation"] = [] if foreign else valuation(years, close[close.index >= years[0]["filed"]], trailing)
    result["note"] = note
    return result
