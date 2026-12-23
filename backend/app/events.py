"""What else happened on the day a stock moved: filings, headlines, and how similar stocks did.

These are facts from the same day. Nothing here claims that one of them caused the move.
"""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta

import pandas as pd

from . import feeds, market, watchlist
from .cache import ttl_cache
from .config import DATA, sec_identity
from .financials import ITEMS_8K, filing_url
from .screener import clean

log = logging.getLogger(__name__)
DB = DATA / "filings.db"
LOOK_BACK = 50  # calendar days, enough for 30 trading days
NEW = 14  # calendar days a filing counts as recent
REPORTS = {"10-Q": "Published a quarterly report", "10-K": "Published an annual report"}
# 8-K sections worth an alert by themselves. Routine ones, such as vote results, are left out.
IMPORTANT = {"1.02", "1.03", "1.05", "2.01", "2.02", "2.04", "2.05", "2.06", "3.01", "4.01", "4.02", "5.01", "5.02"}


def _accepted(filing) -> str:
    """When the SEC received a filing, to the second. It never changes, so it is only fetched once."""
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS accepted (accession TEXT PRIMARY KEY, at TEXT NOT NULL)")
        row = con.execute("SELECT at FROM accepted WHERE accession=?", (filing.accession_no,)).fetchone()
    if row:
        return row[0]
    at = filing.accepted_at.astimezone(market.NY).isoformat()
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.execute("INSERT OR IGNORE INTO accepted VALUES (?, ?)", (filing.accession_no, at))
    return at


@ttl_cache(5 * 60)
def filings(symbol: str) -> list[dict]:
    """Reports and announcements filed in the last few weeks, newest first."""
    if not sec_identity():
        return []
    import edgar

    edgar.set_identity(sec_identity())
    try:
        company = edgar.Company(symbol)
    except edgar.CompanyNotFoundError:  # funds such as SPY do not file as companies
        return []
    since = date.today() - timedelta(days=LOOK_BACK)
    recent = company.get_filings(form=["8-K", "10-Q", "10-K"], amendments=False, trigger_full_load=False)
    out = []
    for f in recent.head(40) if recent else []:
        if date.fromisoformat(str(f.filing_date)) < since:
            break
        codes = {c.strip() for c in (getattr(f, "items", "") or "").split(",")}
        named = [ITEMS_8K[c] for c in sorted(codes) if c in ITEMS_8K]
        out.append(
            {
                "id": f.accession_no,
                "symbol": symbol,
                "form": f.form,
                "events": [REPORTS[f.form]] if f.form in REPORTS else named or ["Reported an event"],
                "important": f.form in REPORTS or bool(codes & IMPORTANT),
                "accepted": _accepted(f),
                "url": filing_url(company.cik, f.accession_no),
            }
        )
    feeds.worked("SEC: filings")
    return out


def safe_filings(symbol: str) -> list[dict] | None:
    """None if they could not be checked, which is not the same as there being none."""
    try:
        return filings(symbol)
    except Exception as exc:
        feeds.failed("SEC: filings", exc)
        log.warning("Filings unavailable for %s", symbol, exc_info=True)
        return None


def felt_on(moment: datetime, days: list[date]) -> date | None:
    """The first trading day whose close came after this moment. News after the close moves the next day."""
    moment = moment.astimezone(market.NY)
    day = moment.date() if moment.hour < 16 else moment.date() + timedelta(days=1)
    return next((d for d in days if d >= day), None)


@ttl_cache(5 * 60)
def typical_moves() -> tuple[pd.Series, pd.DataFrame, dict[str, str]]:
    """The middle S&P 500 stock's change each day, the same for each sector, and each stock's sector."""
    close = market.with_latest_quotes(market.history(), market.quotes())["Close"]
    change = close.pct_change(fill_method=None).iloc[-(watchlist.DAYS + 5) :] * 100
    sectors = market.members().set_index("symbol")["sector"].to_dict()
    # A median of a few stocks is not a typical move, so days with little data are left out.
    enough = change.notna().mean(axis=1) > 0.8
    change = change[enough]
    return change.median(axis=1), change.T.groupby(sectors).median().T, sectors


def reasons_for(move: dict, days: list[date], filed: list[dict] | None, news: list[dict]) -> dict:
    day = date.fromisoformat(move["date"])
    out = {"filings": None, "news": [], "market_pct": None, "sector": None, "sector_pct": None}
    if filed is not None:
        out["filings"] = [f for f in filed if felt_on(datetime.fromisoformat(f["accepted"]), days) == day]
    for n in news:
        if n["published"] and felt_on(datetime.fromisoformat(n["published"].replace("Z", "+00:00")), days) == day:
            out["news"].append(n)
    try:
        middle, by_sector, sectors = typical_moves()
        at = pd.Timestamp(day)
        if at in middle.index:
            out["market_pct"] = clean(float(middle[at]))
            sector = sectors.get(move["symbol"])
            if sector in by_sector.columns:
                out |= {"sector": sector, "sector_pct": clean(float(by_sector.at[at, sector]))}
    except Exception:
        log.warning("Market comparison unavailable", exc_info=True)
    return out


def _for_stock(stock: dict, moves: list[dict]) -> tuple[dict, list[dict]]:
    symbol, day = stock["symbol"], stock["day"]
    filed = safe_filings(symbol)
    recent = (date.today() - timedelta(days=NEW)).isoformat()
    new = [f for f in filed or [] if f["important"] and f["accepted"][:10] >= recent]
    if not moves:
        return {}, new
    days = sorted({d.date() for d in market.daily(symbol, 5, False).index[-60:]} | {date.fromisoformat(day)})
    news = []
    if any(m["date"] == day for m in moves):  # headlines only go back a day or two
        try:
            news = market.profile(symbol)["news"]
        except Exception:
            log.warning("Headlines unavailable for %s", symbol, exc_info=True)
    return {f"{symbol} {m['date']}": reasons_for(m, days, filed, news) for m in moves}, new


def view(watched: dict | None = None) -> dict:
    """Reasons for every big move on the watchlist, and recent important filings."""
    watched = watched or watchlist.view()
    stocks = [s for s in watched["stocks"] if s["day"]]

    def one(stock):
        try:
            return _for_stock(stock, [m for m in watched["moves"] if m["symbol"] == stock["symbol"]])
        except Exception:
            log.warning("No reasons for %s", stock["symbol"], exc_info=True)
            return {}, []

    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(one, stocks))
    new = [f for _, filed in found for f in filed]
    return {
        "reasons": {k: v for reasons, _ in found for k, v in reasons.items()},
        "filings": sorted(new, key=lambda f: f["accepted"], reverse=True),
    }
