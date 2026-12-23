"""Turns prices and quotes into one row per stock, and filters those rows."""

import math

import pandas as pd

from . import market
from .cache import ttl_cache
from .indicators import rsi, sma

NUMERIC_FIELDS = ["market_cap", "pe", "change_pct", "vs_sma50", "vs_sma200", "rsi14", "rel_volume", "from_high"]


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
            }
        )
        seen.add(m.cik)
    return rows


@ttl_cache(5 * 60)
def snapshot() -> dict:
    latest = market.quotes()
    hist = market.with_latest_quotes(market.history(), latest)
    rows = build_rows(market.members(), hist, latest)
    times = [q["regularMarketTime"] for q in latest.values() if q.get("regularMarketTime")]
    return {
        "as_of": market.price_day(max(times)).isoformat(),
        "old": market.is_behind(max(times), closes=2),
        "market_open": any(q.get("marketState") == "REGULAR" for q in list(latest.values())[:20]),
        "rows": rows,
    }


def apply_filters(rows: list[dict], filters: dict) -> list[str]:
    """Symbols that pass every filter. A stock with no value for a filtered field does not pass."""
    sectors = set(filters.get("sectors") or [])
    ranges = [(f, r.get("min"), r.get("max")) for f, r in (filters.get("ranges") or {}).items()]
    out = []
    for row in rows:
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
