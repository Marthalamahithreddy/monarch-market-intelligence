"""Up to five companies next to each other: what they made for their owners, and how alike they move."""

import logging
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

import numpy as np
import pandas as pd

from . import blend, dividends, financials, market, normal, portfolio, screener, trend
from .cache import ttl_cache
from .screener import clean

log = logging.getLogger(__name__)
START = 1_000  # dollars
PERIODS = {"year": 0, "1y": 1, "5y": 5, "10y": 10, "20y": 20}
YEARS_ALIKE = 5
LEAST_WEEKS = 52
PEERS = 4
MOST = 5


def _drawn(lines: pd.DataFrame) -> pd.DataFrame:
    """Every day for up to two years, and otherwise the last day of each week."""
    if lines.index[-1] - lines.index[0] <= pd.Timedelta(days=750):
        return lines
    weeks = lines.index.to_period("W-FRI")
    return lines[np.r_[True, weeks[1:-1] != weeks[2:], True]]


def _period(closes: pd.DataFrame, since: pd.Timestamp) -> dict:
    part = closes[closes.index >= since]
    grown = START * part / part.iloc[0]
    years = (part.index[-1] - part.index[0]).days / 365.25
    ends = grown.iloc[-1]
    return {
        "since": part.index[0].date().isoformat(),
        "lines": [
            {"date": d.date().isoformat()} | {s: round(float(v), 2) for s, v in row.items()}
            for d, row in _drawn(grown).iterrows()
        ],
        "results": {
            s: {
                "worth": float(ends[s]),
                "gain": float((ends[s] / START - 1) * 100),
                "a_year": float(((ends[s] / START) ** (1 / years) - 1) * 100) if years > 1.01 else None,
                "fall": float((part[s] / part[s].cummax() - 1).min() * 100),
            }
            for s in part
        },
    }


def periods(closes: pd.DataFrame) -> dict[str, dict]:
    """The same days for all of them. A period is left out if one of them was not there for it, but never "all"."""
    last, first = closes.index[-1], closes.index[0]
    out = {}
    for key, years in PERIODS.items():
        since = pd.Timestamp(last.year - 1, 12, 31) if key == "year" else last - pd.DateOffset(years=years)
        before = closes.index[closes.index <= since]
        if len(before):
            out[key] = _period(closes, before[-1])
        elif first - since <= trend.GRACE:
            out[key] = _period(closes, first)
    return out | {"all": _period(closes, first)}


def by_year(closes: pd.DataFrame) -> list[dict]:
    ends = closes.groupby(closes.index.year).last()
    before = pd.concat([closes.iloc[:1], ends.iloc[:-1]]).to_numpy()
    grew = (ends / before - 1) * 100
    return [{"year": int(y)} | {s: clean(float(v)) for s, v in row.items()} for y, row in grew.iterrows()]


def alike(closes: pd.DataFrame, symbols: list[str]) -> dict | None:
    """In how many weeks of the past five years each two moved the same way. The most alike come first."""
    recent = closes[closes.index > closes.index[-1] - pd.DateOffset(years=YEARS_ALIKE)]
    weeks = recent[symbols].groupby(recent.index.to_period("W-FRI")).last().pct_change().dropna()
    if len(weeks) < LEAST_WEEKS or len(symbols) < 2:
        return None
    pairs = [
        {"a": a, "b": b, "same": float((np.sign(weeks[a]) == np.sign(weeks[b])).mean() * 100)}
        for a, b in combinations(symbols, 2)
    ]
    return {"weeks": len(weeks), "pairs": sorted(pairs, key=lambda p: -p["same"])}


def _price_now(symbol: str) -> dict:
    """What it pays its owners, and its usual price for each dollar of profit. Each is None when it is not known."""
    out = {"yield": None, "usual_pe": None}
    try:
        pays = dividends.dividends(symbol)["pays"]
        out["yield"] = 0.0 if not pays or pays["stopped"] else clean(pays["yield"])
    except Exception:
        log.warning("No dividends of %s to compare", symbol, exc_info=True)
    try:
        history = financials.last_years(financials.financials(symbol)["valuation"], normal.YEARS)
        known = [v["pe"] for v in history if v["pe"]]
        if len(history) >= normal.WEEKS and 2 * len(known) > len(history):
            out["usual_pe"] = float(np.median(known))
    except Exception:
        log.warning("No past P/E of %s to compare", symbol, exc_info=True)
    return out


def _closes(symbol: str) -> pd.Series | None:
    try:
        return trend._with_dividends(symbol)
    except Exception:
        log.warning("No past prices of %s to compare", symbol, exc_info=True)
        return None


@ttl_cache(5 * 60)
def past(symbols: tuple[str, ...]) -> dict:
    """`missing` are those without past prices. Everything else is about the others, over the days they share."""
    fund, name = portfolio.MARKET
    with ThreadPoolExecutor(3) as pool:
        found = dict(zip([*symbols, fund], pool.map(_closes, [*symbols, fund]), strict=True))
        now = dict(zip(symbols, pool.map(_price_now, symbols), strict=True))
    there = {s: c for s, c in found.items() if c is not None}
    mine = [s for s in symbols if s in there]
    closes = pd.DataFrame(there).dropna() if mine else pd.DataFrame()
    out = {"fund": fund, "market": name, "now": now, "missing": [s for s in symbols if s not in there]}
    if len(closes) < 10:
        return out | {"periods": {}, "years": [], "alike": None, "youngest": None}
    return out | {
        "periods": periods(closes),
        "years": by_year(closes),
        "alike": alike(closes, mine),
        "youngest": max(there, key=lambda s: there[s].index[0]),
    }


def mine() -> list[str]:
    """The companies the user owns the most of. Funds have no accounts to compare."""
    out = []
    for symbol in [p["symbol"] for p in blend.mine()["parts"]]:
        try:
            if not market.sort_of(symbol)["fund"]:
                out.append(symbol)
        except Exception:
            log.warning("%s cannot be compared", symbol, exc_info=True)
        if len(out) == MOST:
            break
    return out


def similar(symbol: str) -> list[dict]:
    """Companies in the same business, the ones closest in size first."""
    found = screener.at_once()[0]
    everyone = [*found["rows"], *found["others"]]
    me = next((r for r in everyone if r["symbol"] == symbol), None)
    if not me:
        return []
    size = me["market_cap"] or 1
    for level in ("industry", "sector"):
        same = [
            r for r in found["rows"]
            if r["symbol"] != symbol and r["market_cap"] and me.get(level) and r[level] == me[level]
        ]  # fmt: skip
        if len(same) >= 2 or (same and level == "sector"):
            same.sort(key=lambda r: abs(np.log(r["market_cap"] / size)))
            return [{"symbol": r["symbol"], "name": r["name"]} for r in same[:PEERS]]
    return []
