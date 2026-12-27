"""Turns prices and quotes into one row per stock, and filters those rows."""

import logging
import math
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import market, strength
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


def clean(value) -> float | None:
    """JSON has no NaN, so missing numbers become null."""
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def build_rows(members: pd.DataFrame, hist: dict[str, pd.DataFrame], quotes: dict[str, dict]) -> list[dict]:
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
        rows.append(
            {
                "symbol": m.symbol,
                "name": m.name,
                "sector": m.sector,
                "industry": m.industry,
                "price": clean(q.get("regularMarketPrice", last[m.symbol])),
                "change_pct": clean(change if change is not None else day_change[m.symbol]),
                "market_cap": clean(q.get("marketCap")),
                "pe": clean(q.get("trailingPE")),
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
                "pe": clean(q.get("trailingPE")),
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
        if symbol in close.columns and not _split_since(close[symbol].dropna(), quotes.get(symbol, {})):
            row["rsi14"] = clean(values[symbol])


def _split_since(close: pd.Series, quote: dict) -> bool:
    """Whether the closes are from before a share split, which would look like a crash or a jump."""
    price, change = quote.get("regularMarketPrice"), quote.get("regularMarketChangePercent")
    if not price or change is None or not quote.get("regularMarketTime"):
        return False
    before = close[close.index.date < market.price_day(quote["regularMarketTime"]).date()]
    return len(before) > 0 and abs(price / (1 + change / 100) / before.iloc[-1] - 1) > 0.2


def _percent(share: float | None) -> float | None:
    return None if share is None else share * 100


@ttl_cache(5 * 60)
def snapshot() -> dict:
    """`rows` are the S&P 500, which comparisons elsewhere rely on. `others` are the rest of the market."""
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
