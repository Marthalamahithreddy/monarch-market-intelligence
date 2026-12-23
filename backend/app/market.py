"""S&P 500 membership, prices and quotes."""

import io
import logging
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

from .cache import ttl_cache
from .config import DATA

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
MEMBERS_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
US_EXCHANGES = ["NMS", "NYQ", "ASE", "BTS", "NCM", "NGM"]
FIELDS = ["Close", "High", "Volume"]
_history_lock = threading.Lock()


class DataUnavailable(Exception):
    """A provider returned nothing usable for a request."""


@ttl_cache(24 * 3600)
def members() -> pd.DataFrame:
    """Current S&P 500 companies. Falls back to the last saved copy if the source is down."""
    path = DATA / "sp500.parquet"
    try:
        html = requests.get(MEMBERS_URL, headers={"User-Agent": "monarch-market-intelligence/0.1"}, timeout=20)
        html.raise_for_status()
        raw = pd.read_html(io.StringIO(html.text))[0]
        df = pd.DataFrame(
            {
                "symbol": raw["Symbol"].str.replace(".", "-", regex=False),
                "name": raw["Security"],
                "sector": raw["GICS Sector"],
                "industry": raw["GICS Sub-Industry"],
                "cik": raw["CIK"].astype(int),
            }
        )
        if len(df) < 480:
            raise DataUnavailable(f"member list has only {len(df)} rows")
        df.to_parquet(path)
        return df
    except Exception:
        if path.exists():
            log.warning("Using the saved S&P 500 list", exc_info=True)
            return pd.read_parquet(path)
        raise


@ttl_cache(5 * 60)
def quotes() -> dict[str, dict]:
    """Latest quote for every US-listed company worth over $1bn, in about ten requests."""
    q = yf.EquityQuery
    query = q(
        "and",
        [
            q("eq", ["region", "us"]),
            q("is-in", ["exchange", *US_EXCHANGES]),
            q("gt", ["intradaymarketcap", 1e9]),
        ],
    )
    out: dict[str, dict] = {}
    offset, total = 0, 1
    while offset < total:
        page = yf.screen(query, size=250, offset=offset, sortField="intradaymarketcap", sortAsc=False)
        total = page.get("total", 0)
        rows = page.get("quotes", [])
        if not rows:
            break
        out.update({r["symbol"]: r for r in rows})
        offset += 250
    if not out:
        raise DataUnavailable("no quotes returned")
    return out


def last_close_time(now: datetime) -> datetime:
    """The last weekday 16:30 New York time before `now`, when daily prices should be final.

    Exchange holidays are not modelled: the only cost is one unnecessary download.
    """
    close = now.astimezone(NY).replace(hour=16, minute=30, second=0, microsecond=0)
    if close > now:
        close -= timedelta(days=1)
    while close.weekday() >= 5:
        close -= timedelta(days=1)
    return close


def history() -> dict[str, pd.DataFrame]:
    """Two years of daily bars for the index, saved on disk and downloaded again after each close."""
    paths = {f: DATA / f"history_{f.lower()}.parquet" for f in FIELDS}
    with _history_lock:
        if all(p.exists() for p in paths.values()):
            saved = datetime.fromtimestamp(min(p.stat().st_mtime for p in paths.values()), NY)
            if saved > last_close_time(datetime.now(NY)):
                return {f: pd.read_parquet(p) for f, p in paths.items()}
        raw = yf.download(members()["symbol"].tolist(), period="2y", auto_adjust=False, progress=False, threads=8)
        if raw.empty:
            raise DataUnavailable("no price history returned")
        for f, p in paths.items():
            raw[f].to_parquet(p)
        return {f: raw[f] for f in FIELDS}


def with_latest_quotes(hist: dict[str, pd.DataFrame], latest: dict[str, dict]) -> dict[str, pd.DataFrame]:
    """Write each stock's latest quote into its own trading day.

    The daily feed can leave the newest day blank for hours, and holds a partial bar mid-session.
    """
    keys = {"Close": "regularMarketPrice", "High": "regularMarketDayHigh", "Volume": "regularMarketVolume"}
    days: dict[pd.Timestamp, dict[str, dict]] = {}
    for symbol in hist["Close"].columns:
        quote = latest.get(symbol)
        if quote and quote.get("regularMarketTime") and quote.get("regularMarketPrice"):
            day = pd.Timestamp(datetime.fromtimestamp(quote["regularMarketTime"], NY).date())
            days.setdefault(day, {})[symbol] = quote
    out = {}
    for field, key in keys.items():
        frame = hist[field].astype(float).copy()
        for day, stocks in days.items():
            row = frame.loc[day].copy() if day in frame.index else pd.Series(index=frame.columns, dtype=float)
            row.update(pd.Series({s: q.get(key) for s, q in stocks.items()}, dtype=float))
            frame.loc[day] = row
        out[field] = frame.sort_index()
    return out


@ttl_cache(30 * 60)
def daily(symbol: str, years: int, adjusted: bool) -> pd.DataFrame:
    """Daily OHLCV for one stock. `adjusted` also folds in dividends; splits are always applied."""
    df = yf.Ticker(symbol).history(period=f"{years}y", auto_adjust=adjusted)
    df = df.dropna(subset=["Open", "High", "Low", "Close"]) if not df.empty else df
    if df.empty:
        raise DataUnavailable(f"No price history found for {symbol}.")
    df.index = df.index.tz_localize(None).normalize()
    return df


@ttl_cache(30 * 60)
def profile(symbol: str) -> dict:
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}
    if not info.get("regularMarketPrice"):
        raise DataUnavailable(f"No company found for {symbol}.")
    news = []
    try:
        for item in ticker.news or []:
            c = item.get("content") or {}
            url = (c.get("canonicalUrl") or {}).get("url") or ""
            if c.get("title") and url.startswith("https://"):
                news.append(
                    {
                        "title": c["title"],
                        "url": url,
                        "publisher": (c.get("provider") or {}).get("displayName"),
                        "published": c.get("pubDate"),
                    }
                )
    except Exception:
        log.warning("News unavailable for %s", symbol, exc_info=True)
    return {
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName") or symbol,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "summary": info.get("longBusinessSummary"),
        "currency": info.get("financialCurrency") or info.get("currency"),
        "price": info.get("regularMarketPrice"),
        "price_time": info.get("regularMarketTime"),
        "change_pct": info.get("regularMarketChangePercent"),
        "market_cap": info.get("marketCap"),
        "pe": info.get("trailingPE"),
        "high_52w": info.get("fiftyTwoWeekHigh"),
        "low_52w": info.get("fiftyTwoWeekLow"),
        "news": news[:5],
    }


def closes_to_now(close: pd.Series, price: float | None, price_time: float | None) -> pd.Series:
    """Daily closes ending with the latest quote, which the daily feed can lag by a day."""
    if not price or not price_time:
        return close
    day = pd.Timestamp(datetime.fromtimestamp(price_time, NY).date())
    if day < close.index[-1]:
        return close
    out = close.copy()
    out.loc[day] = price
    return out


@ttl_cache(24 * 3600)
def directory() -> pd.DataFrame:
    """Every US-listed company in FinanceDatabase, for the search box."""
    path = DATA / "directory.parquet"
    if path.exists():
        return pd.read_parquet(path)
    import financedatabase as fd

    df = fd.Equities().select()
    df = df[df["exchange"].isin(US_EXCHANGES) & df["name"].notna()]
    out = pd.DataFrame({"symbol": df.index.astype(str), "name": df["name"].astype(str).values})
    out = out.drop_duplicates("symbol").reset_index(drop=True)
    out.to_parquet(path)
    return out


def search(text: str, limit: int = 8) -> list[dict]:
    """Exact ticker first, then ticker prefix, then name; bigger companies first within each."""
    text = text.strip().lower()
    if not text:
        return []
    df = directory()
    symbol, name = df["symbol"].str.lower(), df["name"].str.lower()
    rank = pd.Series(9, index=df.index)
    if len(text) >= 3:  # one or two letters appear inside almost every name
        rank[name.str.contains(text, regex=False)] = 3
    if len(text) >= 2:
        rank[name.str.startswith(text)] = 2
    rank[symbol.str.startswith(text)] = 1
    rank[symbol == text] = 0
    found = df.assign(rank=rank)[rank < 9]
    try:
        caps = {s: q.get("marketCap") or 0 for s, q in quotes().items()}
    except Exception:
        caps = {}
    found = found.assign(cap=found["symbol"].map(caps).fillna(0))
    # A large company whose name matches is a better guess than a tiny ticker-prefix match.
    found["rank"] = found["rank"].where((found["rank"] == 0) | (found["cap"] == 0), 1)
    found = found.sort_values(["rank", "cap"], ascending=[True, False]).head(limit)
    return found[["symbol", "name"]].to_dict("records")
