"""What past market falls would have done to the shares someone owns today.

Each share follows its own price from those years, with dividends. One that was not listed yet follows a fund of its
sector instead, moved up or down by as much as that share usually moves with it, and is marked as an estimate. Without
such a fund at the time, it follows the S&P 500. Technology fell by 82% after 2000 and financial companies by 82%
after 2007, much more than the S&P 500, so the sector is the closer guess.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import drivers, market, portfolio

log = logging.getLogger(__name__)
# The last day before the S&P 500 began to fall.
FALLS = {"2020": "2020-02-19", "2022": "2022-01-03", "2008": "2007-10-09", "2000": "2000-03-24"}
LATE = pd.Timedelta(days=7)  # a history that starts later than this was not there from the start
WEEKS = 52  # enough to tell how much a share moves with the market
CALMEST, WILDEST = 0.0, 3.0
MARKET = "the S&P 500"
# What the user reads, and a fund for each sector.
SECTORS = {
    "Information Technology": ("technology stocks", "XLK"),
    "Financials": ("financial stocks", "XLF"),
    "Health Care": ("health care stocks", "XLV"),
    "Energy": ("energy stocks", "XLE"),
    "Industrials": ("industrial stocks", "XLI"),
    "Materials": ("materials stocks", "XLB"),
    "Consumer Staples": ("consumer staples stocks", "XLP"),
    "Consumer Discretionary": ("consumer discretionary stocks", "XLY"),
    "Utilities": ("utility stocks", "XLU"),
    "Real Estate": ("real estate stocks", "IYR"),  # from June 2000
    "Communication Services": ("communication stocks", "XLC"),  # from June 2018
}
# Before 2018, internet companies counted as technology, and telephone companies were a sector of their own.
BEFORE = {
    "Internet Content & Information": ("technology stocks", "XLK"),
    "Telecom Services": ("telecom stocks", "IYZ"),
}


def usual_part(stock: pd.Series, index: pd.Series) -> float:
    """How much a share moves for each 1% the market does. 1 when there is too little to go by."""
    fridays = pd.date_range(stock.index[0], stock.index[-1], freq="W-FRI")
    table = pd.DataFrame({"stock": drivers.weekly(stock, fridays), "market": drivers.weekly(index, fridays)}).dropna()
    if len(table) < WEEKS:
        return 1.0
    return float(np.clip(drivers.fit(table)[0][0], CALMEST, WILDEST))


def was_there(prices: pd.Series, start: pd.Timestamp) -> bool:
    return len(prices) > 0 and prices.index[0] <= start + LATE


def path(
    stock: pd.Series, index: pd.Series, start: pd.Timestamp, alike: list[tuple[str, pd.Series]] = ()
) -> tuple[pd.Series, str | None]:
    """Growth of $1 from the start of a fall on every day of the index, and what had to stand in for the share.

    `alike` holds the names and prices of what the share resembles, the best first. The index comes after them.
    """
    days = index.index[index.index >= start]

    def on_days(prices: pd.Series) -> pd.Series:
        return prices.reindex(prices.index.union(days)).ffill().reindex(days).bfill(limit=5)

    if was_there(stock, start):
        own = on_days(stock)
        return own / own.iloc[0], None
    name, instead = next(((n, p) for n, p in alike if was_there(p, start)), (MARKET, index))
    moves = on_days(instead).pct_change().fillna(0) * usual_part(stock, instead)
    return (1 + moves).cumprod(), name


def back_on(grown: pd.Series, low: pd.Timestamp) -> pd.Timestamp | None:
    """The first day after the lowest one when nothing was lost any more."""
    after = grown[grown.index > low]
    return next(iter(after[after >= 1].index), None)


def _months(start: pd.Timestamp, end: pd.Timestamp | None) -> int | None:
    return None if end is None else max(1, round((end - start).days / 30.44))


def replay(
    values: dict[str, float],
    closes: dict[str, pd.Series],
    index: pd.Series,
    start: pd.Timestamp,
    alike: dict[str, list[tuple[str, pd.Series]]] | None = None,
) -> dict:
    """Today's holdings, in dollars, taken back to the day before a fall and simply kept."""
    whole = sum(values.values())
    market_path = index[index.index >= start] / index[index.index >= start].iloc[0]
    parts = {s: path(closes[s], index, start, (alike or {}).get(s, [])) for s in values}
    grown = sum(p * (values[s] / whole) for s, (p, _) in parts.items())
    market_back = back_on(market_path, market_path.iloc[:400].idxmin())
    # The fall lasts until the market itself had recovered. A later drop is a different one.
    during = grown if market_back is None else grown[grown.index <= market_back]
    low = during.idxmin()
    market_low = market_path[during.index].idxmin()
    back = back_on(grown, low)
    until = max(d for d in (back, market_back, low) if d is not None)
    if back is None or market_back is None:
        until = grown.index[-1]
    shown = grown.index[grown.index <= until]
    # Weekly points are enough for a chart, but the lowest day must be among them.
    keep = sorted({*shown[:: 5 if len(shown) > 260 else 1], shown[-1], low})
    return {
        "from": start.date().isoformat(),
        "low": {"day": low.date().isoformat(), "pct": 100 * float(grown[low] - 1)},
        "lost": whole * float(1 - grown[low]),
        "months": _months(start, back),
        "market": {"pct": 100 * float(market_path[market_low] - 1), "months": _months(start, market_back)},
        "points": [
            {
                "date": d.date().isoformat(),
                "value": round(whole * float(grown[d]), 2),
                "market": round(whole * float(market_path[d]), 2),
            }
            for d in keep
        ],
        "holdings": sorted(
            (
                {"symbol": s, "pct": 100 * float(p[low] - 1), "lost": values[s] * float(1 - p[low]), "stand_in": stood}
                for s, (p, stood) in parts.items()
            ),
            key=lambda h: -h["lost"],
        ),
        "estimated": 100 * sum(values[s] for s, (_, stood) in parts.items() if stood) / whole,
    }


def resembles(symbol: str) -> list[tuple[str, str]]:
    """The names and funds of the sectors a company belongs to, the best first. None for a fund or a coin."""
    try:
        found = market.sort_of(symbol)
    except Exception:
        log.warning("No sector for %s, so the S&P 500 stands in", symbol, exc_info=True)
        return []
    if found["fund"]:
        return []
    sector = market.SECTORS.get(found["sector"], found["sector"])
    groups = [SECTORS.get(sector), BEFORE.get(found["industry"]) if sector == "Communication Services" else None]
    return [group for group in groups if group]


def _fund(symbol: str) -> pd.Series:
    try:
        return market.daily(symbol, market.ALL_YEARS, True)["Close"]
    except Exception:  # the S&P 500 then stands in
        log.warning("No prices of %s", symbol, exc_info=True)
        return pd.Series(dtype=float)


def of_portfolio(holdings: list[dict]) -> dict | None:
    values = {h["symbol"]: h["value"] for h in holdings if h["value"] > 0}
    if not values:
        return None

    def closes(symbol: str) -> pd.Series:
        return market.daily(symbol, market.ALL_YEARS, True)["Close"]

    try:
        index = closes(portfolio.MARKET[0])
        with ThreadPoolExecutor(4) as pool:
            found = dict(zip(values, pool.map(closes, values), strict=True))
            first = pd.Timestamp(min(FALLS.values()))
            young = [s for s in values if not was_there(found[s], first)]
            groups = dict(zip(young, pool.map(resembles, young), strict=True))
            funds = sorted({fund for group in groups.values() for _, fund in group})
            prices = dict(zip(funds, pool.map(_fund, funds), strict=True))
    except Exception as exc:
        log.warning("Past falls could not be replayed", exc_info=True)
        raise market.DataUnavailable("Prices from past falls did not load. Try again in a minute.") from exc
    alike = {s: [(name, prices[fund]) for name, fund in group] for s, group in groups.items()}
    return {
        "value": sum(values.values()),
        "falls": {year: replay(values, found, index, pd.Timestamp(day), alike) for year, day in FALLS.items()},
    }
