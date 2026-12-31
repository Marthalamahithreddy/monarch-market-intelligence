"""Which companies there are, and their prices and quotes."""

import difflib
import io
import json
import logging
import re
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf
from pandas.tseries.holiday import (
    MO,
    AbstractHolidayCalendar,
    GoodFriday,
    Holiday,
    USLaborDay,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
    sunday_to_monday,
)
from yfinance.cache import get_cookie_cache, get_tz_cache
from yfinance.data import YfData

from . import about, feeds
from .cache import ttl_cache
from .config import DATA, setting

log = logging.getLogger(__name__)
NY = ZoneInfo("America/New_York")
MEMBERS_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
US_EXCHANGES = ["NMS", "NYQ", "ASE", "BTS", "NCM", "NGM"]
FIELDS = ["Close", "High", "Volume"]
SMALL = 5e7  # dollars. Below this, prices jump on a handful of trades, so these are only shown when asked for
QUOTE_FIELDS = [
    "longName",
    "shortName",
    "regularMarketPrice",
    "regularMarketTime",
    "regularMarketChangePercent",
    "regularMarketDayHigh",
    "regularMarketVolume",
    "averageDailyVolume3Month",
    "trailingPE",
    "marketCap",
    "marketState",
    "fiftyDayAverageChangePercent",
    "twoHundredDayAverageChangePercent",
    "fiftyTwoWeekHighChangePercent",
]
YAHOO, BACKUP = "Yahoo Finance", "Alpha Vantage"
SPARK_URL = "https://query1.finance.yahoo.com/v7/finance/spark"
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
AT_ONCE = 20  # the most companies Yahoo answers for in one request
_history_lock = threading.Lock()
_closes_lock = threading.Lock()


class DataUnavailable(Exception):
    """A provider returned nothing usable for a request."""


def is_recent(path: Path, hours: float = 12) -> bool:
    """Whether a saved list is young enough to use without asking for it again."""
    return path.exists() and 0 <= time.time() - path.stat().st_mtime < hours * 3600


@ttl_cache(12 * 3600)
def members() -> pd.DataFrame:
    """Current S&P 500 companies. Falls back to the last saved copy if the source is down."""
    path = DATA / "sp500.parquet"
    if is_recent(path):
        return feeds.table(path)
    try:
        html = requests.get(MEMBERS_URL, headers={"User-Agent": "monarch-market-intelligence/1.2"}, timeout=20)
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
        feeds.keep(path, df.to_parquet)
        feeds.worked("Wikipedia: S&P 500 members")
        return df
    except Exception as exc:
        feeds.failed("Wikipedia: S&P 500 members", exc)
        if path.exists():
            log.warning("Using the saved S&P 500 list", exc_info=True)
            return feeds.table(path)
        raise


@ttl_cache(5 * 60)
def quotes() -> dict[str, dict]:
    """Latest quote for every US-listed company. If Yahoo is down, the last ones saved."""
    path = feeds.SAVED / "quotes.json"
    if is_quiet_since(path):
        saved = json.loads(path.read_text())
        times = [q.get("regularMarketTime") for q in list(saved.values())[:100]]  # the largest, which always trade
        if times and all(t and price_day(t).date() == last_session(datetime.now(NY)) for t in times):
            if not is_recent(path, 1):  # the prices are final, but Yahoo works on its averages through the night
                threading.Thread(target=_renew_quotes, daemon=True).start()
            return saved
    return _renew_quotes()


def _renew_quotes() -> dict[str, dict]:
    return feeds.with_copy(f"{YAHOO}: quotes", "quotes", _fetch_quotes)


def _fetch_quotes() -> dict[str, dict]:
    """About twenty-five requests of 250 companies each, a few at a time."""
    q = yf.EquityQuery
    query = q(
        "and",
        [
            q("eq", ["region", "us"]),
            q("is-in", ["exchange", *US_EXCHANGES]),
            q("gt", ["intradaymarketcap", 0]),
        ],
    )

    def page(offset: int) -> dict:
        return yf.screen(query, size=250, offset=offset, sortField="intradaymarketcap", sortAsc=False)

    first = page(0)
    total = first.get("total", 0)
    with ThreadPoolExecutor(4) as pool:
        pages = [first, *pool.map(page, range(250, total, 250))]
    out = {r["symbol"]: {k: r[k] for k in QUOTE_FIELDS if k in r} for p in pages for r in p.get("quotes", [])}
    # With a page missing, companies would seem to have left the market.
    if not out or len(out) < 0.95 * total:
        raise DataUnavailable(f"only {len(out)} of {total} quotes returned")
    return out


# Asking for every US company takes several seconds. A page that shows a few prices asks for those alone.
NEW = 60  # seconds for which such a price is used
QUIET = 30  # seconds without a question after one that failed
AT_ONCE_NOW = 100
KINDS = ("EQUITY", "ETF", "MUTUALFUND")
_now: dict[str, tuple[float, dict | None]] = {}
_failed_at = -1e9


def _ask(symbols: list[str]) -> dict[str, dict]:
    answer = YfData().get(QUOTE_URL, params={"symbols": ",".join(symbols)}, timeout=10)
    answer.raise_for_status()
    return {q["symbol"]: q for q in answer.json()["quoteResponse"]["result"]}


def _is_new(symbol: str) -> bool:
    return symbol in _now and time.monotonic() - _now[symbol][0] < NEW


def ask_ahead(symbols: Iterable[str]) -> None:
    """Get the prices of a page in one request, before each of its stocks asks for its own."""
    global _failed_at
    wanted = sorted({s for s in symbols if not _is_new(s)})
    if not wanted or is_quiet_since(feeds.SAVED / "quotes.json") or time.monotonic() - _failed_at < QUIET:
        return
    try:
        for i in range(0, len(wanted), AT_ONCE_NOW):
            some = wanted[i : i + AT_ONCE_NOW]
            found = _ask(some)
            for s in some:
                q = found.get(s) or {}
                _now[s] = (time.monotonic(), q if q.get("quoteType") in KINDS and q.get("currency") == "USD" else None)
    except Exception:
        _failed_at = time.monotonic()
        log.warning("A few prices could not be asked for alone; using the list of all", exc_info=True)


def quote_now(symbol: str) -> dict | None:
    """The newest quote of one US stock or fund, at most a minute old while it trades. None if there is none here."""
    if not is_quiet_since(feeds.SAVED / "quotes.json"):
        ask_ahead([symbol])
        if _is_new(symbol):
            return _now[symbol][1]
    return quotes().get(symbol)


def real_pe(pe: float | None) -> float | None:
    """Below 1, a company would have earned more in a year than all its shares cost.

    That comes from one large gain that does not return, or from profit per share that was counted before many
    shares became one. Either way it would head every list of cheap stocks.
    """
    return pe if isinstance(pe, int | float) and pe >= 1 else None


def with_price_now(about: dict) -> dict:
    """What is known about a company is kept for ten minutes. Its price moves in the meantime."""
    q = quote_now(about["symbol"])
    if not q or not q.get("regularMarketPrice") or (q.get("regularMarketTime") or 0) <= (about.get("price_time") or 0):
        return about
    now = {
        "price": q["regularMarketPrice"],
        "price_time": q["regularMarketTime"],
        "change_pct": q.get("regularMarketChangePercent"),
        "market_cap": q.get("marketCap"),
        "pe": real_pe(q.get("trailingPE")),
        "day_low": q.get("regularMarketDayLow"),
        "day_high": q.get("regularMarketDayHigh"),
        "high_52w": q.get("fiftyTwoWeekHigh"),
        "low_52w": q.get("fiftyTwoWeekLow"),
    }
    must = ("price", "price_time", "change_pct")
    now = {k: v for k, v in now.items() if k in must or v is not None and about.get(k) is not None}
    return {**about, **now, "price_source": YAHOO, "old": is_behind(now["price_time"], closes=2)}


class _Closed(AbstractHolidayCalendar):
    """Days the New York Stock Exchange plans to close. A holiday on a Saturday closes the Friday, except New Year."""

    rules = [
        Holiday("New Year", month=1, day=1, observance=sunday_to_monday),
        Holiday("Martin Luther King", month=1, day=1, offset=pd.DateOffset(weekday=MO(3)), start_date="1998-01-01"),
        USPresidentsDay,
        GoodFriday,
        USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        USLaborDay,
        USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
    ]


@lru_cache(maxsize=16)
def _holidays(year: int) -> set[date]:
    return {d.date() for d in _Closed().holidays(f"{year}-01-01", f"{year}-12-31")}


# Days on which the exchange stayed shut without a plan: storms, days of mourning, September 2001. Nobody lists them,
# but the prices show them: neither a large fund nor an old company traded.
CLOSINGS = DATA / "closings.json"
ALWAYS_TRADED = ("SPY", "KO")
NEVER_SHUT = "BTC-USD"  # if even this has no new price, the source is down and not the exchange
LATE_START = timedelta(minutes=45)  # after which a day without a single price is a day off
SURE = timedelta(days=5)  # Yahoo can lack one of the last days
_shut: set[date] | None = None
_opened: date | None = None  # the last day that was seen to trade


def _closings() -> set[date]:
    global _shut
    if _shut is None:
        try:
            _shut = {date.fromisoformat(d) for d in json.loads(CLOSINGS.read_text())}
        except (FileNotFoundError, ValueError):
            _shut = set()
    return _shut


def _planned(day: date) -> bool:
    return day.weekday() < 5 and day not in _holidays(day.year)


def is_trading_day(day: date) -> bool:
    return _planned(day) and day not in _closings()


def _is_shut(now: datetime) -> bool:
    """Whether the exchange should be open and is not."""
    global _opened
    today = now.date()
    start = datetime(today.year, today.month, today.day, 9, 30, tzinfo=NY)
    if not _planned(today) or _opened == today or not start + LATE_START <= now:
        return False
    if any(live(s)["price_time"] >= start.timestamp() for s in ALWAYS_TRADED):
        _opened = today
        return False
    return now.timestamp() - live(NEVER_SHUT)["price_time"] < 15 * 60


def learn_closings(now: datetime | None = None) -> None:
    """Find the days on which the exchange stayed shut without a plan, today's included."""
    global _shut
    now = (now or datetime.now(NY)).astimezone(NY)
    traded = [set(daily(s, 50, False).index.date) for s in ALWAYS_TRADED]
    first = max(min(t) for t in traded)
    until = now.date() - SURE
    days = {d.date() for d in pd.bdate_range(first, until) if _planned(d.date())}
    shut = (days | {d for d in _closings() if d > until}) - set.union(*traded)
    if _is_shut(now):
        shut.add(now.date())
    if shut != _closings():
        feeds.keep(CLOSINGS, lambda to: to.write_text(json.dumps(sorted(map(str, shut)))))
        _shut = shut


def _early(day: date) -> bool:
    """Days that close at 1 PM: the day after Thanksgiving, and the eves of Independence Day and Christmas."""
    thanksgiving = next(d for d in range(22, 29) if date(day.year, 11, d).weekday() == 3)
    return (day.month, day.day) in ((7, 3), (12, 24), (11, thanksgiving + 1))


def session(day: date) -> tuple[datetime, datetime] | None:
    """When the New York Stock Exchange opens and closes on a day. None if it stays shut."""
    if not is_trading_day(day):
        return None
    at = datetime(day.year, day.month, day.day, tzinfo=NY)
    return at.replace(hour=9, minute=30), at.replace(hour=13 if _early(day) else 16)


def is_open(now: datetime) -> bool:
    hours = session(now.astimezone(NY).date())
    return bool(hours) and hours[0] <= now < hours[1]


def next_open(now: datetime) -> datetime:
    """The next time trading starts after `now`."""
    day = now.astimezone(NY).date()
    while not (hours := session(day)) or hours[0] <= now:
        day += timedelta(days=1)
    return hours[0]


def last_session(now: datetime) -> date:
    """The day of the last session that has ended."""
    day = now.astimezone(NY).date()
    while not (hours := session(day)) or hours[1] > now:
        day -= timedelta(days=1)
    return day


def is_quiet(saved: datetime, now: datetime) -> bool:
    """Whether US prices could not have changed between the two times, so that a saved copy is as good as a new one.

    A trading day counts from 4 AM, when splits and dividends are applied, until five hours after the close, when
    the last corrections and the prices of mutual funds are in. Never for longer than 12 hours.
    """
    if not timedelta(0) <= now - saved < timedelta(hours=12):
        return False
    day, last = saved.astimezone(NY).date(), now.astimezone(NY).date()
    while day <= last:
        hours = session(day)
        if hours and saved < hours[1] + timedelta(hours=5) and now >= hours[0].replace(hour=4, minute=0):
            return False
        day += timedelta(days=1)
    return True


# Only US shares and funds keep these hours. Gold, currencies and coins have other names, such as GC=F or BTC-USD.
US_SYMBOL = re.compile(r"[A-Z]+(-[A-Z])?")


def is_quiet_since(path: Path) -> bool:
    return path.exists() and is_quiet(datetime.fromtimestamp(path.stat().st_mtime, NY), datetime.now(NY))


def last_close_time(now: datetime) -> datetime:
    """16:30 New York time on the last trading day before `now`, when daily prices should be final."""
    close = now.astimezone(NY).replace(hour=16, minute=30, second=0, microsecond=0)
    if close > now:
        close -= timedelta(days=1)
    while not is_trading_day(close.date()):
        close -= timedelta(days=1)
    return close


def history() -> dict[str, pd.DataFrame]:
    """Two years of daily bars for the index, saved on disk and downloaded again after each close."""
    paths = {f: DATA / f"history_{f.lower()}.parquet" for f in FIELDS}
    with _history_lock:
        if all(p.exists() for p in paths.values()):
            saved = datetime.fromtimestamp(min(p.stat().st_mtime for p in paths.values()), NY)
            if saved > last_close_time(datetime.now(NY)):
                return {f: feeds.table(p) for f, p in paths.items()}
        try:
            raw = yf.download(members()["symbol"].tolist(), period="2y", auto_adjust=False, progress=False, threads=8)
            if raw.empty or raw["Close"].iloc[-5:].isna().all().mean() > 0.2:
                raise DataUnavailable("no price history for many of the stocks")
        except Exception as exc:
            feeds.failed(f"{YAHOO}: price history", exc)
            if not all(p.exists() for p in paths.values()):
                raise
            log.warning("Using the price history saved earlier", exc_info=True)
            return {f: feeds.table(p) for f, p in paths.items()}
        feeds.worked(f"{YAHOO}: price history")
        for f, p in paths.items():
            feeds.keep(p, raw[f].to_parquet)
        return {f: raw[f] for f in FIELDS}


def closes(symbols: list[str]) -> pd.DataFrame:
    """Six months of daily closes for many companies, saved on disk and downloaded again after each close."""
    path = DATA / "closes.parquet"
    with _closes_lock:
        if path.exists() and datetime.fromtimestamp(path.stat().st_mtime, NY) > last_close_time(datetime.now(NY)):
            return feeds.table(path)
        try:
            out = _fetch_closes(symbols)
        except Exception as exc:
            feeds.failed(f"{YAHOO}: smaller companies' history", exc)
            if not path.exists():
                raise
            log.warning("Using the closes saved earlier", exc_info=True)
            return feeds.table(path)
        feeds.worked(f"{YAHOO}: smaller companies' history")
        feeds.keep(path, out.to_parquet)
        return out


def _fetch_closes(symbols: list[str]) -> pd.DataFrame:
    """About 190 small requests, a few at a time."""
    data = YfData()

    def some(start: int) -> dict[str, pd.Series]:
        wanted = ",".join(symbols[start : start + AT_ONCE])
        answer = data.get(SPARK_URL, params={"symbols": wanted, "range": "6mo", "interval": "1d"})
        answer.raise_for_status()
        out = {}
        for stock in answer.json()["spark"]["result"] or []:
            bars = (stock.get("response") or [{}])[0]
            prices = ((bars.get("indicators") or {}).get("quote") or [{}])[0].get("close")
            if not prices or not bars.get("timestamp"):
                continue
            days = pd.to_datetime(bars["timestamp"], unit="s", utc=True).tz_convert(NY).tz_localize(None).normalize()
            series = pd.Series(prices, index=days, dtype=float)
            out[stock["symbol"]] = series[~series.index.duplicated(keep="last")]
        return out

    found: dict[str, pd.Series] = {}
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(some, range(0, len(symbols), AT_ONCE)):
            found |= part
    if len(found) < 0.8 * len(symbols):
        raise DataUnavailable(f"only {len(found)} of {len(symbols)} price histories returned")
    return pd.DataFrame(found).sort_index()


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
    for field in hist:
        key = keys[field]
        frame = hist[field].astype(float).copy()
        for day, stocks in days.items():
            row = frame.loc[day].copy() if day in frame.index else pd.Series(index=frame.columns, dtype=float)
            row.update(pd.Series({s: q.get(key) for s, q in stocks.items()}, dtype=float))
            frame.loc[day] = row
        out[field] = frame.sort_index()
    return out


ALL_YEARS = 100  # more than Yahoo has of any stock


def daily_path(symbol: str, years: int, adjusted: bool) -> Path:
    return feeds.SAVED / f"daily_{symbol}_{years}_{'adjusted' if adjusted else 'plain'}.parquet"


@ttl_cache(30 * 60)
def daily(symbol: str, years: int, adjusted: bool) -> pd.DataFrame:
    """Daily OHLCV for one stock. `adjusted` also folds in dividends; splits are always applied."""
    path = daily_path(symbol, years, adjusted)
    if US_SYMBOL.fullmatch(symbol) and is_quiet_since(path):
        saved = feeds.table(path)
        if len(saved) and saved.index[-1].date() == last_session(datetime.now(NY)):
            return saved
    try:
        df = yf.Ticker(symbol).history(period=f"{years}y", auto_adjust=adjusted)
        if df.empty:  # it also looks like this when Yahoo was too slow
            df = yf.Ticker(symbol).history(period=f"{years}y", auto_adjust=adjusted)
        df = df.dropna(subset=["Open", "High", "Low", "Close"]) if not df.empty else df
        if df.empty:
            raise DataUnavailable(f"No price history found for {symbol}.")
    except Exception as exc:
        if path.exists():
            feeds.failed(f"{YAHOO}: price history", exc)
            log.warning("Using the history saved earlier for %s", symbol, exc_info=True)
            return feeds.table(path)
        if not isinstance(exc, DataUnavailable):
            feeds.failed(f"{YAHOO}: price history", exc)
        raise
    df.index = df.index.tz_localize(None).normalize()
    feeds.worked(f"{YAHOO}: price history")
    feeds.keep(path, df.to_parquet)
    return df


@ttl_cache(15)
def live(symbol: str) -> dict:
    """The price right now. Quotes elsewhere in the app can be five minutes old."""
    try:
        ticker = yf.Ticker(symbol)
        ticker.history(period="1d", interval="1m", prepost=False)
        about_it = ticker.history_metadata
        time = about_it["regularMarketTime"]
        out = {
            "price": float(about_it["regularMarketPrice"]),
            "price_time": float(time.timestamp() if hasattr(time, "timestamp") else time),
            "previous": about_it.get("previousClose") or about_it.get("chartPreviousClose"),
            "kind": about_it.get("instrumentType"),
            "currency": about_it.get("currency"),
            "place": about_it.get("exchangeTimezoneName"),
        }
    except Exception as exc:
        log.warning("No live price for %s", symbol, exc_info=True)
        raise DataUnavailable(f"No live price for {symbol} right now. Try again in a minute.") from exc
    return out


@ttl_cache(30)
def bars(symbol: str, since: date, minutes: int) -> pd.DataFrame:
    """Steps of one minute from a date until now, or longer steps for that date alone.

    Yahoo keeps the first kind for a week and 5-minute steps for 60 days.
    """
    end = since + timedelta(days=1) if minutes > 1 else datetime.now(NY).date() + timedelta(days=1)
    frame = yf.Ticker(symbol).history(start=since, end=end, interval=f"{minutes}m", auto_adjust=False, prepost=False)
    return frame[["Open", "High", "Low"]].dropna() if not frame.empty else pd.DataFrame(columns=["Open", "High", "Low"])


def price_day(price_time: float) -> datetime:
    return datetime.fromtimestamp(price_time, NY)


def is_behind(price_time: float | None, closes: int = 1, now: datetime | None = None) -> bool:
    """Whether a price is from before the last market close, or before an earlier one.

    One close behind can be normal: a mutual fund's price comes in the evening, and the exchange can close on a day
    that nobody planned. Two cannot.
    """
    if not price_time:
        return True
    close = last_close_time(now or datetime.now(NY))
    for _ in range(closes - 1):
        close = last_close_time(close - timedelta(minutes=1))
    return price_day(price_time).date() < close.date()


@ttl_cache(12 * 3600)
def backup_quote(symbol: str) -> dict:
    """The last daily price from a second provider. Free keys allow 25 requests a day, so it is kept for 12 hours."""
    key = setting("ALPHA_VANTAGE_KEY")
    if not key:
        raise DataUnavailable("no backup source is set up")
    params = {"function": "GLOBAL_QUOTE", "symbol": symbol, "apikey": key}
    try:
        answer = requests.get("https://www.alphavantage.co/query", params=params, timeout=15).json()
    except (requests.RequestException, ValueError):
        # The original error contains the address, and so the key.
        feeds.failed(f"{BACKUP}: backup prices", "did not respond")
        raise DataUnavailable("the backup source did not respond") from None
    q = answer.get("Global Quote")
    if q is None:
        feeds.failed(f"{BACKUP}: backup prices", "refused the request; the key or its daily limit may be the reason")
        raise DataUnavailable("the backup source refused the request")
    if not q:
        raise DataUnavailable(f"the backup source does not know {symbol}")
    feeds.worked(f"{BACKUP}: backup prices")
    close = datetime.strptime(q["07. latest trading day"], "%Y-%m-%d").replace(hour=16, tzinfo=NY)
    return {
        "price": float(q["05. price"]),
        "price_time": close.timestamp(),
        "change_pct": float(q["10. change percent"].rstrip("%")),
        "price_source": BACKUP,
    }


def freshest(quote: dict | None, symbol: str) -> dict:
    """The given quote, or the backup source's if that one is newer. Marks a price that is clearly old."""
    if quote is None or is_behind(quote["price_time"]):
        try:
            backup = backup_quote(symbol)
        except DataUnavailable:
            backup = None
        # By the day: the backup gives no hour, and on a day that closes at 1 PM the same price would look newer.
        days = [price_day((q or {}).get("price_time") or 0).date() for q in (quote, backup)]
        if backup and days[1] > days[0]:
            quote = {"name": symbol, "market_cap": None, **(quote or {}), **backup}
            # These were worked out from the older price.
            quote |= {k: None for k in ("market_cap", "pe", "day_low", "day_high") if k in quote}
    if quote is None:
        raise DataUnavailable(f"No price is available for {symbol} right now.")
    return {**quote, "old": is_behind(quote["price_time"], closes=2)}


def open_notes() -> None:
    """Make the small files that yfinance keeps for itself. Several threads doing it at once can lock each other out."""
    for notes in (get_tz_cache(), get_cookie_cache()):
        notes.initialise()


# Yahoo's codes. Nasdaq has three tiers, which nobody outside it needs to tell apart.
EXCHANGES = {
    "NMS": "Nasdaq",
    "NGM": "Nasdaq",
    "NCM": "Nasdaq",
    "NYQ": "NYSE",
    "ASE": "NYSE American",
    "PCX": "NYSE Arca",
    "BTS": "Cboe",
}


@ttl_cache(10 * 60)
def profile(symbol: str) -> dict:
    try:
        saved = feeds.with_copy(
            f"{YAHOO}: company profiles", f"profile_{symbol}", lambda: _fetch_profile(symbol), (DataUnavailable,)
        )
    except DataUnavailable:
        raise
    except Exception:
        log.warning("No profile for %s", symbol, exc_info=True)
        blank = ("exchange", "sector", "industry", "about", "currency", "pe", "high_52w", "low_52w")
        return {"symbol": symbol, **dict.fromkeys(blank), "news": [], **freshest(None, symbol)}
    saved = dict(saved)
    text, place = saved.pop("summary", None), saved.pop("place", None)
    described = about.sort(text, saved["name"], saved.get("fund", False))
    if described and not described["base"]:
        described["base"] = place
    return freshest({**saved, "about": described}, symbol)


def sort_of(symbol: str) -> dict:
    """The sector and industry, whether it is a fund, and its yearly fee in percent. A week old is new enough."""
    path = feeds.SAVED / f"profile_{symbol}.json"
    found = json.loads(path.read_text()) if is_recent(path, 7 * 24) else profile(symbol)
    if found.get("fund") and "fee" not in found:  # saved before v1.9
        found = profile(symbol)
    return {k: found.get(k) for k in ("sector", "industry", "fund", "fee")}


def priced(symbol: str) -> dict:
    """The profile for its price alone: while the market is closed, the saved one has the same price."""
    path = feeds.SAVED / f"profile_{symbol}.json"
    if US_SYMBOL.fullmatch(symbol) and is_quiet_since(path):
        saved = json.loads(path.read_text())
        at = saved.get("price_time")
        if at and price_day(at).date() == last_session(datetime.now(NY)):
            return freshest(saved, symbol)
    return profile(symbol)


def days_to_pay(ex: float | None, paid: float | None) -> int | None:
    """From the ex-dividend day to the payment, unless Yahoo's two days belong to different dividends."""
    days = round((paid - ex) / 86400) if ex and paid else -1
    return days if 0 <= days <= 60 else None


def _fetch_profile(symbol: str) -> dict:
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
        "exchange": EXCHANGES.get(info.get("exchange"), info.get("fullExchangeName")),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "summary": info.get("longBusinessSummary"),
        "fund": info.get("quoteType") in ("ETF", "MUTUALFUND"),
        "fee": fee if isinstance(fee := info.get("netExpenseRatio"), int | float) and 0 <= fee < 20 else None,
        "place": ", ".join(filter(None, (info.get("city"), info.get("state") or info.get("country")))) or None,
        "employees": info.get("fullTimeEmployees"),
        "website": site if (site := info.get("website") or "").startswith(("https://", "http://")) else None,
        "currency": info.get("financialCurrency") or info.get("currency"),  # of its reports
        "price_currency": info.get("currency"),
        "price": info.get("regularMarketPrice"),
        "price_time": info.get("regularMarketTime"),
        "price_source": YAHOO,
        "change_pct": info.get("regularMarketChangePercent"),
        "market_cap": info.get("marketCap"),
        "pe": real_pe(info.get("trailingPE")),
        "loss": (info.get("trailingEps") or 0) < 0,  # no price to earnings can also mean that it is not known
        "day_low": info.get("dayLow"),
        "day_high": info.get("dayHigh"),
        "high_52w": info.get("fiftyTwoWeekHigh"),
        "low_52w": info.get("fiftyTwoWeekLow"),
        # The first day on which buying no longer brings the next dividend.
        "ex_dividend": str(datetime.fromtimestamp(ex, UTC).date()) if (ex := info.get("exDividendDate")) else None,
        "days_to_pay": days_to_pay(ex, info.get("dividendDate")),
        "news": news[:5],
    }


def days_to_draw(close: pd.Series, keep: Iterable[pd.Timestamp] = ()) -> pd.DatetimeIndex:
    """Every day, or one a week of a history of more than ten years, which would be slow to draw.

    It is the day that was lowest, so that no crash looks smaller than it was. The first and the last day, the highest
    close and the days in `keep` stay too.
    """
    if close.index[-1] - close.index[0] <= pd.Timedelta(days=3660):
        return close.index
    lowest = close.groupby(close.index.to_period("W")).idxmin()
    return pd.DatetimeIndex(sorted({close.index[0], *lowest, close.idxmax(), close.index[-1], *keep}))


def traded(bars: pd.DataFrame, symbol: str) -> pd.Series | None:
    """How many shares changed hands on each finished day. None for a mutual fund, gold or a coin, which have no such
    number. Later splits are counted back, as in the prices."""
    if "Volume" not in bars or not US_SYMBOL.fullmatch(symbol):
        return None
    # Half an hour more, because a copy from just before the close may still be in use.
    done = bars["Volume"][bars.index <= pd.Timestamp(last_session(datetime.now(NY) - timedelta(minutes=45)))]
    done = done[done > 0]
    return done if len(done) else None


def with_volume(points: list[dict], volume: pd.Series | None) -> list[dict]:
    """Where one point stands for a week, it gets that week's usual day, so that bars of both kinds can be compared."""
    if volume is None:
        return points
    days = pd.DatetimeIndex([p["date"] for p in points])
    a_day = volume.groupby(days.searchsorted(volume.index)).mean()
    return [p | {"volume": round(a_day[i]) if i in a_day.index else None} for i, p in enumerate(points)]


def with_drops(close: pd.Series) -> list[dict]:
    """Each close to draw, and how far it is below the highest one until then."""
    drop = (close / close.cummax() - 1) * 100
    days = days_to_draw(close)
    close, drop = close.loc[days], drop.loc[days]
    return [
        {"date": d.date().isoformat(), "close": round(c, 4), "drawdown": round(p, 2)}
        for d, c, p in zip(close.index, close, drop, strict=True)
    ]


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


# Funds people search for most, first the ones to offer first. The list of funds has no sizes to go by.
KNOWN_FUNDS = (
    "VOO SPY IVV VTI QQQ VT VXUS SCHD BND VUG VTV VEA VWO IWM VYM AGG QQQM DIA RSP VIG VGT XLK SMH GLD IBIT JEPI JEPQ "
    "DGRO IEFA IEMG IJH IJR VO VB ITOT VNQ BNDX TLT SGOV BIL LQD HYG SLV ARKK XLF XLE XLV SOXX AVUV COWZ"
).split()


@ttl_cache(24 * 3600)
def directory() -> pd.DataFrame:
    """Every US-listed company and exchange-traded fund in FinanceDatabase, for the search box."""
    path = DATA / "directory.parquet"
    saved = feeds.table(path) if path.exists() else None
    if saved is not None and "sector" in saved:  # older copies have no sectors
        return saved
    try:
        out = _fetch_directory()
    except Exception:
        if saved is None or "fund" not in saved:
            raise
        log.warning("Using the older list of companies", exc_info=True)
        return saved.assign(sector=None, industry=None)
    feeds.keep(path, out.to_parquet)
    return out


# Yahoo's names for the sectors, and the ones used here.
SECTORS = {
    "Basic Materials": "Materials",
    "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples",
    "Financial Services": "Financials",
    "Healthcare": "Health Care",
    "Technology": "Information Technology",
}
NEW_ONES = 150  # companies whose sector is asked for in one go
_sorting = threading.Lock()


def _ask_sorts(symbols: list[str], path: Path) -> None:
    """Ask Yahoo what kind of business each one is. One it does not know is asked about again after a month."""

    def one(symbol: str) -> tuple[str, list] | None:
        try:
            info = yf.Ticker(symbol).info or {}
        except Exception:
            return None
        sector = info.get("sector")
        return symbol, [SECTORS.get(sector, sector), info.get("industry"), date.today().isoformat()]

    if not _sorting.acquire(blocking=False):
        return
    try:
        with ThreadPoolExecutor(3) as pool:
            found = dict(filter(None, pool.map(one, symbols)))
        known = json.loads(path.read_text()) if path.exists() else {}
        feeds.keep(path, lambda to: to.write_text(json.dumps(known | found)))
    except Exception:
        log.warning("Sectors of new companies could not be saved", exc_info=True)
    finally:
        _sorting.release()


def sorts(symbols: list[str]) -> dict[str, tuple[str, str | None]]:
    """The sector and industry of companies that the list lacks. New ones are looked up for the next time."""
    path = feeds.SAVED / "sorts.json"
    known = json.loads(path.read_text()) if path.exists() else {}
    month = (date.today() - timedelta(days=30)).isoformat()
    ask = [s for s in symbols if s not in known or (not known[s][0] and known[s][2] < month)]
    if ask:
        threading.Thread(target=_ask_sorts, args=(ask[:NEW_ONES], path), daemon=True).start()
    return {s: (known[s][0], known[s][1]) for s in symbols if s in known and known[s][0]}


COMPANIES = "https://raw.githubusercontent.com/JerBouma/FinanceDatabase/main/compression/"


def _fetch_directory() -> pd.DataFrame:
    parts = []
    for file, fund in (("equities", False), ("etfs", True)):
        answer = requests.get(f"{COMPANIES}{file}.parquet", timeout=60)
        answer.raise_for_status()
        wanted = ["symbol", "name", "exchange", "delisted"] + ([] if fund else ["sector", "industry"])
        df = pd.read_parquet(io.BytesIO(answer.content), columns=wanted)
        df = df[df["exchange"].isin([*US_EXCHANGES, "PCX"] if fund else US_EXCHANGES) & df["name"].notna()]
        df = df[~df["delisted"].fillna(False).astype(bool)]
        if df.empty:
            raise DataUnavailable("the list of companies is empty")
        rows = {"symbol": df["symbol"].astype(str).values, "name": df["name"].astype(str).values, "fund": fund}
        rows |= {k: None if fund else df[k].astype(object).values for k in ("sector", "industry")}
        parts.append(pd.DataFrame(rows))
    return pd.concat(parts).drop_duplicates("symbol").reset_index(drop=True)


LISTS = "https://www.nasdaqtrader.com/dynamic/SymDir/"  # Nasdaq's own daily lists, which cover every US exchange
# Not something to buy and hold: warrants, rights, units, notes and preferred shares, which are marked with a $.
NOT_SHARES = r"\b(?:warrants?|rights?|units?|notes|debentures|preferred|preference|depositary shares)\b"


def _fetch_listed() -> pd.DataFrame:
    parts = []
    for file, column in (("nasdaqlisted", "Symbol"), ("otherlisted", "ACT Symbol")):
        answer = requests.get(f"{LISTS}{file}.txt", timeout=10)
        answer.raise_for_status()
        df = pd.read_csv(io.StringIO(answer.text), sep="|", dtype=str, keep_default_na=False)
        df = df[(df["Test Issue"] == "N") & df[column].str.fullmatch(r"[A-Z]+(?:\.[A-Z])?")]
        name = df["Security Name"].str.replace(
            r"\s+-?\s*(?:Class [A-Z] )?(?:Common|Ordinary) (?:Stock|Shares?).*", "", regex=True
        )
        parts.append(pd.DataFrame({"symbol": df[column].str.replace(".", "-"), "name": name, "fund": df["ETF"] == "Y"}))
    out = pd.concat(parts)
    return out[out["fund"] | ~out["name"].str.contains(NOT_SHARES, case=False)].reset_index(drop=True)


@ttl_cache(12 * 3600)
def tickers() -> pd.DataFrame:
    """The list of companies and funds, with what was listed since it was made. Without the newer list, it is enough."""
    path = DATA / "listed.parquet"
    try:
        if is_recent(path):
            new = feeds.table(path)
        else:
            new = _fetch_listed()
            feeds.keep(path, new.to_parquet)
            feeds.worked("Newly listed companies (Nasdaq)")
    except Exception as exc:
        feeds.failed("Newly listed companies (Nasdaq)", exc)
        log.warning("The list of new companies did not load", exc_info=True)
        new = feeds.table(path) if path.exists() else None
    known = directory()[["symbol", "name", "fund"]]
    return known if new is None else pd.concat([known, new]).drop_duplicates("symbol").reset_index(drop=True)


def with_dash(symbol: str) -> str:
    """The list of security codes writes Berkshire's B shares as BRKB. Everything else here says BRK-B."""
    symbol = symbol.replace(".", "-")
    if not re.fullmatch(r"[A-Z]{2,4}[AB]", symbol):
        return symbol
    known = set(tickers()["symbol"])
    dashed = f"{symbol[:-1]}-{symbol[-1]}"
    return dashed if symbol not in known and dashed in known else symbol


def _sizes() -> dict[str, float]:
    """What companies are worth, to sort by. The last list will do, so the search box never waits for a new one."""
    path = feeds.SAVED / "quotes.json"
    try:
        found = quotes.known() or (_saved_sizes(path.stat().st_mtime) if path.exists() else quotes())
        return {s: q.get("marketCap") or 0 for s, q in found.items()}
    except Exception:
        return {}


@ttl_cache(12 * 3600, maxsize=1)
def _saved_sizes(_written: float) -> dict[str, dict]:
    return json.loads((feeds.SAVED / "quotes.json").read_text())


def browse(text: str, limit: int) -> dict:
    """What matches, or everything: a few well-known funds, then companies by size, then the other funds."""
    if text.strip():
        found = search(text, limit + 1)
        return {"items": found[:limit], "more": len(found) > limit}
    df = tickers()
    first = {s: 1e15 - i for i, s in enumerate(KNOWN_FUNDS[:5])}
    size = df["symbol"].map(_sizes() | first).fillna(0)
    df = df.assign(size=size).sort_values(["size", "fund", "symbol"], ascending=[False, True, True])
    return {"items": df.head(limit)[["symbol", "name"]].to_dict("records"), "more": len(df) > limit}


def _letters(name: str) -> str:
    """Without the marks inside a name, which few people type."""
    return " ".join(re.sub(r"[^\w]+", " ", re.sub(r"['\u2019.]", "", name)).split())


# What people call a company, and its name in the list. Coins are not in the list at all.
EVERYDAY = {
    "google": ("GOOGL", "GOOG"), "youtube": ("GOOGL",), "facebook": ("META",), "instagram": ("META",),
    "whatsapp": ("META",), "coke": ("KO",), "gold": ("GLD", "IAU"), "silver": ("SLV",),
    "bitcoin": ("BTC-USD", "IBIT"), "ethereum": ("ETH-USD",), "oil": ("USO",), "p&g": ("PG",), "j&j": ("JNJ",),
    "instacart": ("CART",), "square": ("XYZ",), "snapchat": ("SNAP",), "iphone": ("AAPL",), "berkshire": ("BRK-B",),
    "turbotax": ("INTU",), "turbo tax": ("INTU",), "quickbooks": ("INTU",), "wwe": ("TKO",), "ufc": ("TKO",),
    "anthem": ("ELV",), "chesapeake energy": ("EXE",), "dewalt": ("SWK",),
    "nasdaq 100": ("QQQ",), "s&p 500": ("VOO", "SPY"),
}  # fmt: skip
COINS = {"BTC-USD": "Bitcoin", "ETH-USD": "Ethereum"}
ENDINGS = r"\b(com|inc|corp|corporation|company|co|ltd|plc|the|class|common|stock|etf|fund|trust|holdings?|group)\b"


@ttl_cache(24 * 3600)
def _words() -> dict[str, list[int]]:
    """Every word of a name, and every name without its spaces, with the rows that have it."""
    out: dict[str, list[int]] = {}
    for i, name in enumerate(tickers()["name"]):
        words = re.sub(ENDINGS, " ", _letters(name.lower().replace(".com", " "))).split()
        for word in {*words, "".join(words[:2]), "".join(words)}:
            if len(word) >= 4:
                out.setdefault(word, []).append(i)
    return out


def _alike(text: str) -> list[int]:
    """Rows with a name that is one or two wrong letters away: microsft, enbrige."""
    typed = "".join(_letters(text).split())
    if len(typed) < 5:
        return []  # almost any short word is close to another
    near = [w for w in _words() if abs(len(w) - len(typed)) <= 2 and (w[0] == typed[0] or w[1] == typed[1])]
    best = difflib.get_close_matches(typed, near, n=6, cutoff=0.8)
    like = [difflib.SequenceMatcher(None, w, typed).ratio() for w in best]
    return [i for w, r in zip(best, like, strict=True) if r > like[0] - 0.05 for i in _words()[w]]


def _together(name: str) -> str:
    """Without spaces, and without the "and" that some names write as a sign."""
    return re.sub(r"\band\b| ", "", _letters(name))


def _named(symbols: tuple[str, ...]) -> list[dict]:
    df = tickers()
    names = dict(zip(df["symbol"], df["name"], strict=True)) | COINS
    return [{"symbol": s, "name": names[s]} for s in symbols if s in names]


def search(text: str, limit: int = 8) -> list[dict]:
    """What people call a company first, then what its ticker and name say. If nothing fits, names spelled alike.

    Those have `alike`, because they are only a guess.
    """
    text = text.strip().lower()
    known = next((v for k, v in EVERYDAY.items() if text == k or len(text) >= 4 and k.startswith(text)), ())
    if text.upper() in COINS:
        known = (text.upper(),)
    first, found = _named(known), _matching(text, limit)
    if found and found[0]["symbol"].lower() == text:  # GOLD is a ticker too
        first, found = [found[0], *first], found[1:]
    seen = {f["symbol"] for f in first}
    out = first + [f for f in found if f["symbol"] not in seen]
    if out or not (rows := _alike(text)):
        return out[:limit]
    df = tickers()
    df = df[df.index.isin(rows)]
    df = df.assign(size=df["symbol"].map(_sizes()).fillna(0)).sort_values(["size", "fund"], ascending=[False, True])
    return [r | {"alike": True} for r in df.head(min(limit, 5))[["symbol", "name"]].to_dict("records")]


def _matching(text: str, limit: int) -> list[dict]:
    """Exact ticker first, then ticker prefix, then name; bigger companies first within each."""
    if not text:
        return []
    if re.fullmatch(r"[a-z]+\.[a-z]", text):  # BRK.B
        text = text.replace(".", "-")
    df = tickers()
    symbol, name = df["symbol"].str.lower(), df["name"].str.lower()
    rank = pd.Series(9, index=df.index)
    if len(text) >= 3:  # one or two letters appear inside almost every name
        rank[name.str.contains(text, regex=False)] = 3
    if len(text) >= 2:
        rank[name.str.startswith(text)] = 2
    rank[symbol.str.startswith(text)] = 1
    rank[symbol == text] = 0
    plain = _letters(text)
    if len(plain) >= 3 and (rank == 9).all():  # coca cola, for Coca-Cola, and mcdonalds, for McDonald's
        rank[name.map(_letters).str.contains(plain, regex=False)] = 3
    together = _together(plain)
    if len(together) >= 4 and (" " in plain or (rank == 9).all()):  # jp morgan, for JPMorgan
        rank[(rank > 2) & name.map(_together).str.startswith(together)] = 2
    found = df.assign(rank=rank)[rank < 9]
    caps = _sizes()
    # Known funds come after every company with a value, and before everything else.
    caps |= {s: len(KNOWN_FUNDS) - i for i, s in enumerate(KNOWN_FUNDS)}
    found = found.assign(cap=found["symbol"].map(caps).fillna(0))
    # A large company whose name matches is a better guess than a tiny ticker-prefix match.
    found["rank"] = found["rank"].where((found["rank"] == 0) | (found["cap"] == 0), 1)
    found = found.sort_values(["rank", "cap"], ascending=[True, False]).head(limit)
    return found[["symbol", "name"]].to_dict("records")
