"""Turns prices and quotes into one row per stock, and filters those rows."""

import json
import logging
import math
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from . import feeds, market, strength
from .cache import ttl_cache
from .indicators import rsi, sma

log = logging.getLogger(__name__)
NUMERIC_FIELDS = ["market_cap", "pe", "change_pct", "vs_sma50", "vs_sma200", "rsi14", "rel_volume", "from_high"]
NUMERIC_FIELDS += strength.FIELDS
# Yahoo calls these shares too: preferred shares, and funds and empty companies that only hold money.
PREFERRED = re.compile(r"-P[A-Z]?$")
WARRANT = re.compile(r"^[A-Z]{4}W$|^[A-Z]{3}WW$|-W[A-Z]?$")
NOT_A_BUSINESS = re.compile(r"acquisitions?\b|\b(Funds?|ETF|Municipals?|Merger Corp\w*)\b", re.IGNORECASE)
HOLDS_MONEY = re.compile(
    r"^(?!.*\b(Realty|Real Estate|Property)\b).*\b(Trust|Tr|Income|Notes?)\b|\bCorp\w*\.? [IVX]+$", re.IGNORECASE
)
UNSORTED = "Other"
YEARLY = ("twoHundredDayAverageChangePercent", "fiftyTwoWeekHighChangePercent")
WEEKEND = timedelta(days=5)  # with holidays, the longest time between two trading days


def clean(value) -> float | None:
    """JSON has no NaN, so missing numbers become null."""
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def build_rows(members: pd.DataFrame, hist: dict[str, pd.DataFrame], quotes: dict[str, dict]) -> list[dict]:
    factors = {s: _since_split(hist["Close"][s].dropna(), quotes.get(s, {})) for s in hist["Close"].columns}
    split = {s: f for s, f in factors.items() if f != 1}
    if split:
        today = hist["Close"].index[-1]
        hist = {k: v.copy() for k, v in hist.items()}
        for field in ("Close", "High"):
            for s, factor in split.items():
                hist[field].loc[hist[field].index < today, s] *= factor
    close = hist["Close"].ffill(limit=3)
    last = close.iloc[-1]
    vs50 = (last / sma(close, 50).iloc[-1] - 1) * 100
    vs200 = (last / sma(close, 200).iloc[-1] - 1) * 100
    rsi14 = rsi(close).iloc[-1]
    from_high = (last / hist["High"].iloc[-252:].max() - 1) * 100
    day_change = (last / close.iloc[-2] - 1) * 100

    rows, seen = [], set()
    for m in members.itertuples():
        if m.symbol not in close.columns:
            continue
        q = quotes.get(m.symbol, {})
        volume, usual = q.get("regularMarketVolume"), q.get("averageDailyVolume3Month")
        change = q.get("regularMarketChangePercent")
        if math.isnan(factors[m.symbol]):  # Yahoo's own figures are right again before its daily prices are
            vs50[m.symbol], vs200[m.symbol], from_high[m.symbol] = (
                _percent(q.get(k)) for k in ("fiftyDayAverageChangePercent", *YEARLY)
            )
        rows.append(
            {
                "symbol": m.symbol,
                "name": m.name,
                "sector": m.sector,
                "industry": m.industry,
                "price": clean(q.get("regularMarketPrice", last[m.symbol])),
                "change_pct": clean(change if change is not None else day_change[m.symbol]),
                "market_cap": clean(q.get("marketCap")),
                "pe": clean(market.real_pe(q.get("trailingPE"))),
                "vs_sma50": clean(vs50[m.symbol]),
                "vs_sma200": clean(vs200[m.symbol]),
                "rsi14": clean(rsi14[m.symbol]),
                "rel_volume": clean(volume / usual) if volume and usual else None,
                "from_high": clean(from_high[m.symbol]),
                # Alphabet, Fox and News Corp list two share classes that each report the whole
                # company's value. Only the first is drawn on the map, so it is not counted twice.
                "on_map": m.cik not in seen,
                "sp500": True,
            }
        )
        seen.add(m.cik)
    return rows


def build_others(rows: list[dict], quotes: dict[str, dict], listed: pd.DataFrame) -> list[dict]:
    """The companies outside the S&P 500, from their quotes alone. `add_rsi` adds what those lack."""
    sorts = listed.drop_duplicates("symbol").set_index("symbol")[["sector", "industry"]].to_dict("index")
    known = {r["symbol"] for r in rows}
    names = {quotes[s].get("longName") for s in known if s in quotes}
    days = [market.price_day(q["regularMarketTime"]).date() for q in quotes.values() if q.get("regularMarketTime")]
    today = max(days, default=None)
    out = []
    for symbol, q in sorted(quotes.items(), key=lambda x: -(x[1].get("marketCap") or 0)):
        name = q.get("longName") or q.get("shortName") or symbol
        kind = sorts.get(symbol, {})
        sector, industry = (v if isinstance(v := kind.get(k), str) else None for k in ("sector", "industry"))
        if symbol in known or not q.get("marketCap") or not q.get("regularMarketPrice") or PREFERRED.search(symbol):
            continue
        if name in names and WARRANT.search(symbol):
            continue
        if q["marketCap"] < market.SMALL and re.search(market.NOT_SHARES, q.get("shortName") or "", re.IGNORECASE):
            continue
        if NOT_A_BUSINESS.search(name) or (industry in (None, "Capital Markets") and HOLDS_MONEY.search(name)):
            continue
        volume, usual = q.get("regularMarketVolume"), q.get("averageDailyVolume3Month")
        # Small shares can go days without a trade. Their last change is not today's.
        traded = q.get("regularMarketTime") and market.price_day(q["regularMarketTime"]).date() == today
        out.append(
            {
                "symbol": symbol,
                "name": name,
                "sector": sector or UNSORTED,
                "industry": industry or UNSORTED,
                "price": clean(q["regularMarketPrice"]),
                "change_pct": clean(q.get("regularMarketChangePercent")) if traded else None,
                "market_cap": clean(q["marketCap"]),
                "pe": clean(market.real_pe(q.get("trailingPE"))),
                "vs_sma50": clean(_percent(q.get("fiftyDayAverageChangePercent"))),
                "vs_sma200": clean(_percent(q.get("twoHundredDayAverageChangePercent"))),
                "rsi14": None,
                "rel_volume": clean(volume / usual) if traded and volume and usual else None,
                "from_high": clean(_percent(q.get("fiftyTwoWeekHighChangePercent"))),
                "on_map": name not in names,  # a second share class reports the whole company's value again
                "sp500": False,
            }
        )
        names.add(name)
    return out


def add_sorts(rows: list[dict]) -> None:
    """Name the sector of companies too new for the list, the largest first."""
    lacking = {r["symbol"]: r for r in rows if r["sector"] == UNSORTED}
    for symbol, (sector, industry) in market.sorts(list(lacking)).items():
        lacking[symbol] |= {"sector": sector, "industry": industry or UNSORTED}


def add_rsi(rows: list[dict], close: pd.DataFrame, quotes: dict[str, dict]) -> None:
    """Fill in the RSI from daily closes that end with the latest quote."""
    latest = market.with_latest_quotes({"Close": close}, quotes)["Close"].ffill(limit=3)
    values = {}
    for start in range(0, latest.shape[1], 500):  # a few at a time, because each needs many tables of this size
        values |= rsi(latest.iloc[:, start : start + 500]).iloc[-1].to_dict()
    for row in rows:
        symbol = row["symbol"]
        if symbol not in close.columns or _since_split(close[symbol].dropna(), quotes.get(symbol, {})) != 1:
            continue
        if _same_average(latest[symbol], quotes.get(symbol, {})):
            row["rsi14"] = clean(values[symbol])


def _since_split(close: pd.Series, quote: dict) -> float:
    """What saved closes must be multiplied by after a share split since then, which would look like a crash or a jump.

    1 without one. NaN if the closes do not fit the quote for another reason.
    """
    price, change = quote.get("regularMarketPrice"), quote.get("regularMarketChangePercent")
    if not price or change is None or change <= -100 or not quote.get("regularMarketTime"):
        return 1.0
    day = market.price_day(quote["regularMarketTime"]).date()
    before = close[close.index.date < day]
    if not len(before):
        return 1.0
    off = price / (1 + change / 100) / before.iloc[-1]
    if abs(off - 1) <= 0.2:
        return 1.0
    halves = 2 * max(off, 1 / off)  # splits are 3 for 2, 2 for 1, 10 for 1 or the other way around
    if halves >= 3 and abs(halves / round(halves) - 1) < 0.01 and day - before.index[-1].date() <= WEEKEND:
        return 2 / round(halves) if off < 1 else round(halves) / 2
    return math.nan


def _same_average(close: pd.Series, quote: dict) -> bool:
    """Yahoo's daily prices of a few companies miss a split. Its own 50-day average then tells another story."""
    theirs, days = _percent(quote.get("fiftyDayAverageChangePercent")), close.dropna().iloc[-50:]
    if theirs is None or len(days) < 50:
        return True
    return abs((days.iloc[-1] / days.mean() - 1) * 100 - theirs) < 15


def _percent(share: float | None) -> float | None:
    return None if share is None else share * 100


KEEP = timedelta(days=7)  # an older table says too little about today to be shown first
_coming = threading.Lock()
_last: dict | None = None


@ttl_cache(5 * 60)
def snapshot() -> dict:
    """`rows` are the S&P 500, which comparisons elsewhere rely on. `others` are the rest of the market."""
    global _last
    _last = _build()
    kept = {"version": _version(), "table": _last}
    try:
        feeds.keep(_file(), lambda to: to.write_text(json.dumps(kept)))
    except OSError:
        log.warning("The market table could not be saved", exc_info=True)
    return _last


def _version() -> str:
    from . import backup  # which needs this file itself

    return backup.version()


def _file() -> Path:
    return feeds.SAVED / "market.json"


def _from_before() -> dict | None:
    """The last table, also from before MMI was started. Another version may have built it in another way."""
    global _last
    if _last is None:
        try:
            kept = json.loads(_file().read_text())
            _last = kept["table"] if kept["version"] == _version() else None
        except (FileNotFoundError, ValueError, KeyError):
            return None
    young = _last and datetime.now(market.NY) - market.price_day(_last["at"]) < KEEP
    return _last if young else None


def _renew() -> None:
    with _coming:
        try:
            snapshot()
        except Exception:
            log.warning("New prices for the market did not arrive", exc_info=True)


def at_once() -> tuple[dict, bool]:
    """A table without a wait, and whether a newer one is on its way."""
    if (now := snapshot.known()) or not (before := _from_before()):
        return now or snapshot(), False
    if not _coming.locked():
        threading.Thread(target=_renew, daemon=True).start()
    return before, True


def _build() -> dict:
    with ThreadPoolExecutor(1) as pool:  # both can wait for the internet
        coming = pool.submit(market.history)
        latest = market.quotes()
        hist = market.with_latest_quotes(coming.result(), latest)
    rows = build_rows(market.members(), hist, latest)
    try:
        others = build_others(rows, latest, market.directory())
    except Exception:
        log.warning("Only the S&P 500 is available", exc_info=True)
        others = []
    try:
        add_sorts(others)
    except Exception:
        log.warning("Some companies have no sector", exc_info=True)
    try:
        add_rsi(others, market.closes([r["symbol"] for r in others]), latest)
    except Exception:
        log.warning("No RSI outside the S&P 500", exc_info=True)
    strength.add(rows)
    strength.add(others)
    times = [q["regularMarketTime"] for q in latest.values() if q.get("regularMarketTime")]
    return {
        "at": max(times),
        "as_of": market.price_day(max(times)).isoformat(),
        "old": market.is_behind(max(times), closes=2),
        "market_open": any(q.get("marketState") == "REGULAR" for q in list(latest.values())[:20]),
        "rows": rows,
        "others": others,
    }


def everything() -> list[dict]:
    snap = snapshot()
    return snap["rows"] + snap["others"]


def apply_filters(rows: list[dict], filters: dict) -> list[str]:
    """Symbols that pass every filter. A stock with no value for a filtered field does not pass.

    Screens saved before v1.6 have no scope: they were about the S&P 500, and stay so. "all" leaves out the smallest
    companies, and "every" has them too.
    """
    scope = filters.get("scope")
    sectors = set(filters.get("sectors") or [])
    ranges = [(f, r.get("min"), r.get("max")) for f, r in (filters.get("ranges") or {}).items()]
    out = []
    for row in rows:
        if scope not in ("all", "every") and not row.get("sp500", True):
            continue
        if scope == "all" and not row.get("sp500", True) and (row["market_cap"] or 0) < market.SMALL:
            continue
        if sectors and row["sector"] not in sectors:
            continue
        for field, low, high in ranges:
            value = row[field]
            if low is None and high is None:
                continue
            if value is None or (low is not None and value < low) or (high is not None and value > high):
                break
        else:
            out.append(row["symbol"])
    return out
