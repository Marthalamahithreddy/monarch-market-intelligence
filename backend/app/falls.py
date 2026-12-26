"""What past market falls would have done to the shares someone owns today.

Each share follows its own price from those years, with dividends. One that was not listed yet follows the S&P 500
instead, moved up or down by as much as that share usually moves with it, and is marked as an estimate.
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


def usual_part(stock: pd.Series, index: pd.Series) -> float:
    """How much a share moves for each 1% the market does. 1 when there is too little to go by."""
    fridays = pd.date_range(stock.index[0], stock.index[-1], freq="W-FRI")
    table = pd.DataFrame({"stock": drivers.weekly(stock, fridays), "market": drivers.weekly(index, fridays)}).dropna()
    if len(table) < WEEKS:
        return 1.0
    return float(np.clip(drivers.fit(table)[0][0], CALMEST, WILDEST))


def path(stock: pd.Series, index: pd.Series, start: pd.Timestamp) -> tuple[pd.Series, bool]:
    """Growth of $1 from the start of a fall on every day of the index, and whether the index had to stand in."""
    days = index.index[index.index >= start]
    if len(stock) and stock.index[0] <= start + LATE:
        own = stock.reindex(stock.index.union(days)).ffill().reindex(days).bfill(limit=5)
        return own / own.iloc[0], False
    moves = index[days].pct_change().fillna(0) * usual_part(stock, index)
    return (1 + moves).cumprod(), True


def back_on(grown: pd.Series, low: pd.Timestamp) -> pd.Timestamp | None:
    """The first day after the lowest one when nothing was lost any more."""
    after = grown[grown.index > low]
    return next(iter(after[after >= 1].index), None)


def _months(start: pd.Timestamp, end: pd.Timestamp | None) -> int | None:
    return None if end is None else max(1, round((end - start).days / 30.44))


def replay(values: dict[str, float], closes: dict[str, pd.Series], index: pd.Series, start: pd.Timestamp) -> dict:
    """Today's holdings, in dollars, taken back to the day before a fall and simply kept."""
    whole = sum(values.values())
    market_path = index[index.index >= start] / index[index.index >= start].iloc[0]
    parts = {s: path(closes[s], index, start) for s in values}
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
    except Exception as exc:
        log.warning("Past falls could not be replayed", exc_info=True)
        raise market.DataUnavailable("Prices from past falls did not load. Try again in a minute.") from exc
    return {
        "value": sum(values.values()),
        "falls": {year: replay(values, found, index, pd.Timestamp(day)) for year, day in FALLS.items()},
    }
