"""The numbers behind "Try it" on a company's page: the past to play with, and where each dollar of sales goes.

Everything here describes the past. Nothing is a forecast.
"""

import pandas as pd

from . import market, portfolio, watchlist
from .cache import ttl_cache
from .financials import financials

DOTS = 100
GRACE = pd.Timedelta(days=10)  # a history can start on the first trading day after a weekend
HELD = {
    "1 day": pd.DateOffset(days=1),
    "1 week": pd.DateOffset(weeks=1),
    "1 month": pd.DateOffset(months=1),
    "3 months": pd.DateOffset(months=3),
    "6 months": pd.DateOffset(months=6),
    "1 year": pd.DateOffset(years=1),
    "2 years": pd.DateOffset(years=2),
    "3 years": pd.DateOffset(years=3),
    "5 years": pd.DateOffset(years=5),
    "10 years": pd.DateOffset(years=10),
    "15 years": pd.DateOffset(years=15),
}


def gains(close: pd.Series, held: pd.DateOffset) -> pd.Series:
    """What someone earned, in percent, for every day they could have bought and then held this long."""
    sold = close.index.searchsorted(close.index + held)
    known = sold < len(close)
    values = close.to_numpy()
    return pd.Series((values[sold[known]] / values[known] - 1) * 100, index=close.index[known])


def _spread(of: pd.Series) -> dict:
    """A hundred evenly spaced results, from worst to best, stand for all of them."""
    dots = [round(float(of.quantile((i + 0.5) / DOTS)), 2) for i in range(DOTS)]
    return {
        "dots": dots,
        "up": sum(d > 0 for d in dots),
        "worst": float(of.min()),
        "usual": float(of.median()),
        "best": float(of.max()),
    }


def waits(stock: pd.Series, index: pd.Series | None) -> list[dict]:
    """How holding for each length of time turned out. A length needs a history at least twice as long."""
    out = []
    first, last = stock.index[0], stock.index[-1]
    for label, held in HELD.items():
        if first + held + held > last + GRACE:
            out.append({"label": label, "stock": None, "market": None})
            continue
        other = _spread(gains(index, held)) if index is not None else None
        out.append({"label": label, "stock": _spread(gains(stock, held)), "market": other})
    return out


def _closes(symbol: str) -> pd.Series:
    """All closes with dividends put back into the share, ending with the latest price."""
    quote = watchlist.latest_quote(symbol)
    return market.closes_to_now(
        market.daily(symbol, market.ALL_YEARS, True)["Close"], quote["price"], quote["price_time"]
    )


@ttl_cache(5 * 60)
def past(symbol: str) -> dict:
    fund, name = portfolio.MARKET
    stock, index = _closes(symbol), None
    fair = stock
    if symbol != fund:
        index = _closes(fund)
        both = pd.concat([stock, index], axis=1, keys=["stock", "market"])
        # The fund began in 1993. Before that, a stock stands alone.
        both = both[both["stock"].notna() & (both["market"].notna() | (both.index < index.index[0]))]
        stock, index = both["stock"], both["market"]
        fair = stock[index.notna()]
    if len(fair) < 2:
        raise market.DataUnavailable(f"There are not enough prices for {symbol} yet.")
    return {
        "dates": [d.date().isoformat() for d in stock.index],
        # Old prices can be fractions of a cent after many splits, so decimals would lose them.
        "stock": [float(f"{v:.6g}") for v in stock],
        "market": None if index is None else [None if pd.isna(v) else float(f"{v:.6g}") for v in index],
        "market_name": name,
        # Both are judged by the same days, or a good or bad time that only one of them saw would decide.
        "waits": waits(fair, None if index is None else index.dropna()),
        "waits_since": fair.index[0].date().isoformat(),
    }


def cents(row: dict) -> dict | None:
    """One year's sales as 100 cents. `left` is below zero when the company spent more than it sold."""
    sales, gross, operating, net = (row[k] for k in ("revenue", "gross_profit", "operating_income", "net_income"))
    if not sales or sales < 0 or net is None:
        return None
    if operating is None:
        costs = [("all", sales - net)]
    elif gross is None or not operating <= gross <= sales:
        costs = [("work", sales - operating), ("rest", operating - net)]
    else:
        costs = [("make", sales - gross), ("run", gross - operating), ("rest", operating - net)]
    # Below zero, the last part is money that did not come from sales, such as interest or selling a business.
    other = max(0, -costs[-1][1])
    out, spent, shown = [], 0.0, 0
    for name, amount in costs:
        spent += max(0, amount)
        upto = round(100 * spent / sales)  # rounding the running total keeps the parts adding up
        if upto > shown:
            out.append({"name": name, "cents": upto - shown})
        shown = max(shown, upto)
    return {
        "year": row["period_end"],
        "sales": sales,
        "costs": out,
        "left": 100 - shown,
        "other": round(100 * other / sales),
    }


def dollar(symbol: str) -> dict:
    """Banks and insurers earn from money itself, so splitting their sales this way would mislead."""
    data = financials(symbol)
    rows = data["annual"]
    sector = market.profile(symbol)["sector"]
    if sector == "Financial Services" and any(r["operating_income"] is None for r in rows):
        return {"years": [], "why": "bank"}
    years = [y for y in map(cents, data["earlier"] + rows) if y]
    return {"years": years, "why": None if years else "missing"}
