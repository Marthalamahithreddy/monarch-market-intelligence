"""Annual financials from SEC filings, with Yahoo Finance as a labelled fallback.

SEC XBRL facts need three corrections before they line up across ten years:
  1. Companies change the tag they use for the same line, so each line has a list of tags.
  2. A year is reported again in later filings, sometimes restated. We keep the newest figure,
     and separately remember when the year was first published so valuations avoid hindsight.
  3. Share counts and per-share figures in old filings predate later stock splits.
"""

import logging
from datetime import date, timedelta
from fractions import Fraction

import pandas as pd
import yfinance as yf

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity
from .filed import events_of, filing_url
from .screener import clean

log = logging.getLogger(__name__)

# In order of preference. Balance sheet lines are a point in time; the rest cover a period.
CONCEPTS = {
    "revenue": [
        "Revenues",
        "RevenuesNetOfInterestExpense",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueGoodsNet",
    ],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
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
    "_equity_all": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "_equity_others": ["MinorityInterest"],
    "_long_term_total": ["LongTermDebt"],
    "_long_term_later": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
    "_long_term_due": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "_all_due": ["DebtCurrent"],
    "_short_term": ["ShortTermBorrowings", "CommercialPaper"],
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
def is_split(ratio: float) -> bool:
    """Whether a ratio is a real split, such as 4:1 or 3:2.

    Yahoo also records a spin-off as a "split" with an odd ratio, such as 1281:1000. That moves the
    price but does not change how many shares anyone owns.
    """
    ratio = max(ratio, 1 / ratio)
    return abs(float(Fraction(ratio).limit_denominator(20)) - ratio) < 1e-4


def undo_spin_offs(spun: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """What to multiply Yahoo's past prices by, because it lowers those from before a spin-off."""
    after = pd.Series(1.0, index=index)
    for day, ratio in spun.items():
        after[after.index < day] *= ratio
    return after


def as_traded(frame: pd.DataFrame) -> pd.Series:
    """Closing prices as they were, in today's shares. Profit per share from before a spin-off needs these."""
    splits = frame.get("Stock Splits", pd.Series(dtype=float))
    spun = splits[[r > 0 and not is_split(r) for r in splits]] if len(splits) else splits
    return frame["Close"] * undo_spin_offs(spun, frame.index)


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
    if row["_long_term_total"] is not None:
        return row["_long_term_total"] + short, "_long_term_total"
    if later is not None:
        return later + (row["_long_term_due"] or 0) + short, "_long_term_later"
    return None, None


def fill_gaps(row: dict) -> None:
    """Work out lines that a company implies but does not tag, and repair wrong units."""
    sources = row["sources"]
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
        row["shares"] *= next((unit for unit in (1e3, 1e6) if 0.8 < off_by / unit < 1.25), 1)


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


def annual_from_facts(facts, cik: int, splits: pd.Series, years: int = 10) -> list[dict]:
    """One dict per fiscal year, oldest first. `sources` maps each line to its filing."""
    wanted = {tag for tags in CONCEPTS.values() for tag in tags}
    newest: dict[tuple[str, date], object] = {}
    first_filed: dict[date, date] = {}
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
        rank = (annual, f.filing_date)
        if key not in newest or rank > (newest[key].form_type.startswith("10-K"), newest[key].filing_date):
            newest[key] = f
        if days is not None:
            first_filed[f.period_end] = min(f.filing_date, first_filed.get(f.period_end, f.filing_date))

    income_tags = CONCEPTS["net_income"] + CONCEPTS["revenue"]
    ends = sorted(d for d in first_filed if any((tag, d) in newest for tag in income_tags))[-years:]
    rows = []
    for end in ends:
        row = {"period_end": end.isoformat(), "filed": first_filed[end].isoformat(), "sources": {}}
        for line, tags in CONCEPTS.items():
            fact = next((newest[(t, end)] for t in tags if (t, end) in newest), None)
            value = float(fact.numeric_value) if fact else None
            if fact and line in ("shares", "eps"):
                factor = split_factor(splits, fact.filing_date)
                value = value * factor if line == "shares" else value / factor
            row[line] = value
            if fact:
                row["sources"][line] = filing_url(cik, fact.accession)
        fill_gaps(row)
        for extra in [line for line in CONCEPTS if line.startswith("_")]:
            row.pop(extra)
            row["sources"].pop(extra, None)
        rows.append(row)
    return rows


def annual_from_yahoo(symbol: str) -> list[dict]:
    t = yf.Ticker(symbol)
    table = pd.concat([t.income_stmt, t.balance_sheet, t.cashflow])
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
        change = _ratio(r["revenue"], prev["revenue"]) if prev and gap < 400 else None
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


def quarter_change(facts, cik: int) -> dict | None:
    """The latest 10-Q quarter next to the same quarter a year earlier."""
    lines = {"revenue": CONCEPTS["revenue"], "net_income": CONCEPTS["net_income"], "eps": CONCEPTS["eps"]}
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
        (f.period_end, _concept(f))
        for f in facts
        if _concept(f) in CONCEPTS[line]
        and _usable(f)
        and (f.form_type or "").startswith("10-K")
        and 340 <= (_days(f) or 0) <= 380
    }
    last = max((end for end, _ in years), default=None)
    return next((t for t in CONCEPTS[line] if (last, t) in years), None)


def quarters_from_facts(facts, cik: int, splits: pd.Series) -> list[dict]:
    """The latest 10-Q quarter and the same quarter a year earlier, oldest first. Empty without both."""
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
        fill_gaps(row)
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


@ttl_cache(6 * 3600)
def _sec(symbol: str) -> dict:
    import edgar

    edgar.set_identity(sec_identity())
    company = edgar.Company(symbol)
    facts = list(company.get_facts() or [])
    splits = yf.Ticker(symbol).splits
    if len(splits):
        splits = splits[[is_split(r) for r in splits]]  # a spin-off does not change anyone's number of shares
    rows = annual_from_facts(facts, company.cik, splits)
    if not rows:
        raise market.DataUnavailable("no annual 10-K data")
    try:
        yahoo = annual_from_yahoo(symbol)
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
    return {
        "annual": rows,
        "quarters": quarters,
        "quarter": quarter_change(facts, company.cik),
        "filings": filings,
        "trailing": trailing_eps(facts, splits),
    }


@ttl_cache(3600)
def financials(symbol: str) -> dict:
    result, note = None, None
    if not sec_identity():
        note = "Add your SEC contact in Settings to see up to 10 years with links to each filing."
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
        result = {"source": "yahoo", "annual": rows, "quarters": [], "quarter": None, "filings": []}
    # Copy so the cached SEC rows are not modified.
    result["annual"] = add_ratios([{**r, "sources": dict(r["sources"])} for r in result["annual"]])
    result["quarters"] = add_ratios([{**r, "sources": dict(r["sources"])} for r in result["quarters"]])
    trailing = result.pop("trailing", [])
    # Figures in another currency cannot be set against a price in dollars.
    foreign = result["source"] == "yahoo" and market.profile(symbol)["currency"] not in (None, "USD")
    close = as_traded(market.daily(symbol, 5, False))
    result["valuation"] = [] if foreign else valuation(result["annual"], close, trailing)
    result["note"] = note
    return result
