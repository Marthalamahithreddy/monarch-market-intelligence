"""How a stock moved after its last results, next to the S&P 500 over the same days.

This describes the past. A company's results are only one of the things that moved its price.
"""

import json
import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from statistics import median

import pandas as pd
import yfinance as yf
from yfinance.data import YfData

from . import events, feeds, market, portfolio, watchlist
from .cache import ttl_cache
from .config import sec_identity
from .financials import filing_url
from .screener import clean

log = logging.getLogger(__name__)
FEED = f"{market.YAHOO}: earnings dates"
REPORTS = 8  # that count without a filing to confirm the hour
MONTH = 21  # trading days
NEAR = timedelta(days=3)  # to results, within which a saved list is not used
SAME = timedelta(days=5)  # a company has four business days to file what it announced


@ttl_cache(60)
def _table(symbol: str) -> dict[datetime, tuple[float | None, float | None]]:
    """Yahoo's results dates, each with the profit per share expected and reported."""
    YfData.cache_get.cache_clear()  # yfinance would repeat its first answer until the app restarts
    found = yf.Ticker(symbol).get_earnings_dates(limit=100)  # as many as Yahoo gives, back to about 2002
    if found is None:
        return {}
    pairs = zip(found["EPS Estimate"], found["Reported EPS"], strict=True)
    return {
        d.to_pydatetime().astimezone(market.NY): (clean(e), clean(r))
        for d, (e, r) in zip(found.index, pairs, strict=True)
    }


def _kept_table(symbol: str) -> dict[datetime, tuple[float | None, float | None]]:
    """The same from this half of the day, because Yahoo takes seconds. Around new results it is always asked again."""
    path, now = feeds.SAVED / f"dates_{symbol}.json", datetime.now(market.NY)
    if market.is_recent(path, 12):
        found = {datetime.fromisoformat(d): (e, r) for d, e, r in json.loads(path.read_text())}
        if all(abs(d - now) > NEAR for d in found):
            return found
    found = _table(symbol)
    if found:
        rows = [[d.isoformat(), e, r] for d, (e, r) in found.items()]
        feeds.keep(path, lambda to: to.write_text(json.dumps(rows)))
    return found


def listed(symbol: str) -> list[datetime]:
    """Yahoo's list of results dates, past and to come, newest first."""
    return sorted(_table(symbol), reverse=True)


def forecasts(table: dict[datetime, tuple[float | None, float | None]], now: datetime) -> list[dict]:
    """The last results that had a forecast, oldest first, and then the next forecast if there is one."""
    past: list[dict] = []
    coming = None
    for d in sorted(table, reverse=True):
        expected, reported = table[d]
        if expected is None:
            continue
        row = {"date": d.date().isoformat(), "expected": expected, "reported": reported}
        if d > now:
            coming = row | {"reported": None}  # the nearest one is met last
        elif reported is not None and (
            not past or date.fromisoformat(past[-1]["date"]) - d.date() > timedelta(days=20)
        ):
            past.append(row)
    return past[:REPORTS][::-1] + ([coming] if coming and past else [])


def _dates(table: Iterable[datetime]) -> list[datetime]:
    """When results came out, newest first. Dates still to come are left out."""
    now = datetime.now(market.NY)
    out: list[datetime] = []
    for d in sorted(table, reverse=True):
        if d <= now and (not out or out[-1] - d > timedelta(days=20)):  # the same quarter is sometimes listed twice
            out.append(d)
    return out


def _time(filing) -> str | None:
    try:
        return events._accepted(filing)
    except Exception:  # the SEC gives no time for a few of them
        log.warning("No time for filing %s", filing.accession_no)
        return None


def _filed(symbol: str) -> list[dict]:
    """8-K filings that announce results. Some announce other figures, such as Tesla's deliveries."""
    if not sec_identity():
        return []
    import edgar

    edgar.set_identity(sec_identity())
    try:
        company = edgar.Company(symbol)
    except edgar.CompanyNotFoundError:
        return []
    # The newest thousand filings of any kind, which can be a year at a bank and ten or more years elsewhere.
    listed = company.get_filings(form="8-K", amendments=False, trigger_full_load=False) or []
    results = [f for f in listed if "2.02" in (f.items or "")]
    with ThreadPoolExecutor(4) as pool:
        times = list(pool.map(_time, results))
    return [
        {"at": datetime.fromisoformat(at), "url": filing_url(company.cik, f.accession_no)}
        for at, f in zip(times, results, strict=True)
        if at
    ]


def matched(dates: list[datetime], filed: list[dict]) -> list[dict]:
    """Each announcement with its filing. The filing's time is exact, unless it was sent in later.

    An hour that is wrong would give the move of another day, so older ones without a filing are left out.
    """
    out = []
    for i, d in enumerate(dates):
        near = min((f for f in filed if abs(f["at"] - d) <= SAME), key=lambda f: abs(f["at"] - d), default=None)
        if i >= REPORTS and not near:
            continue
        at = d
        # Midnight means the hour is not known. A filing from the same morning or evening is more precise.
        if near and (d.hour == 0 or near["at"] < d or near["at"] - d < timedelta(hours=3)):
            at = near["at"]
        out.append({"at": at, "url": near and near["url"]})
    return out


def _moved(close: pd.Series, before: pd.Timestamp, after: pd.Timestamp) -> float | None:
    if before not in close.index or after not in close.index:
        return None
    return clean(float((close[after] / close[before] - 1) * 100))


def reactions(announced: list[dict], close: pd.Series, index: pd.Series) -> list[dict]:
    """The move from the last close before the news to the first after it, and to 21 trading days later."""
    days = [d.date() for d in close.index]
    out = []
    for a in announced:
        first = events.felt_on(a["at"], days)
        at = days.index(first) if first else 0
        if at == 0:
            continue  # no close yet after the news, or no price before it
        before, next_day = close.index[at - 1], close.index[at]
        month = close.index[at - 1 + MONTH] if at - 1 + MONTH < len(days) else None
        out.append(
            {
                "at": a["at"].isoformat(),
                "url": a["url"],
                "day": _moved(close, before, next_day),
                "market_day": _moved(index, before, next_day),
                "month": _moved(close, before, month) if month is not None else None,
                "market_month": _moved(index, before, month) if month is not None else None,
            }
        )
    return out


def _closes(symbol: str) -> pd.Series:
    quote = watchlist.latest_quote(symbol)
    return market.closes_to_now(
        market.daily(symbol, market.ALL_YEARS, False)["Close"], quote["price"], quote["price_time"]
    )


@ttl_cache(3600)
def earnings(symbol: str) -> dict:
    with ThreadPoolExecutor(4) as pool:  # each waits for another source
        listing, filings = pool.submit(_kept_table, symbol), pool.submit(_filed, symbol)
        closes = [pool.submit(_closes, s) for s in (symbol, portfolio.MARKET[0])]
    try:
        table = listing.result()
        dates = _dates(table)
    except Exception as exc:
        feeds.failed(FEED, exc)
        log.warning("No earnings dates for %s", symbol, exc_info=True)
        raise market.DataUnavailable("The dates of past results did not load. Try again in a minute.") from exc
    feeds.worked(FEED)
    filed = []
    try:
        filed = filings.result()
    except Exception:
        log.warning("Results filings unavailable for %s", symbol, exc_info=True)
    rows = reactions(matched(dates, filed), *(c.result() for c in closes)) if dates else []
    moves = [r["day"] for r in rows if r["day"] is not None]
    return {
        "reports": rows,
        "rose": sum(m > 0 for m in moves),
        "typical": median(abs(m) for m in moves) if moves else None,
        "market": portfolio.MARKET[1],
        "forecasts": forecasts(table, datetime.now(market.NY)),
    }
