"""Prices within the last days, and returns next to the S&P 500."""

import logging
from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from . import market, portfolio, watchlist
from .cache import ttl_cache
from .screener import clean

log = logging.getLogger(__name__)
BARS = {1: 5, 5: 15}  # days shown: minutes in each step
SPANS = {"1d": 1, "5d": 5, "1m": 1, "6m": 6, "ytd": 0, "1y": 12, "5y": 5, "10y": 10, "all": market.ALL_YEARS}
PERIODS = {"year": "This year", "1": "1 year", "3": "3 years", "5": "5 years", "10": "10 years", "20": "20 years"}
GRACE = timedelta(days=7)  # a history asked for from a weekend starts on the next trading day


def steps(bars: pd.Series, minutes: int, quote: dict) -> list[dict]:
    """The price at the end of each step. The last one is the latest quote, which includes the closing auction."""
    out = [{"at": int(t.timestamp()) + minutes * 60, "price": float(p)} for t, p in bars.dropna().items()]
    at, price = quote["price_time"], quote["price"]
    if out and price and at and market.price_day(at).date() == market.price_day(out[-1]["at"]).date():
        if at >= out[-1]["at"] - minutes * 60:  # the last step may not be over yet
            out.pop()
            out.append({"at": int(at), "price": float(price)})
    return out


def start(first: date, quote: dict, close: pd.Series) -> float | None:
    """The close before the first day shown."""
    change = quote.get("change_pct")
    if quote["price_time"] and market.price_day(quote["price_time"]).date() == first and change is not None:
        return float(quote["price"] / (1 + change / 100))  # the daily feed can lack the day before
    past = close[close.index < pd.Timestamp(first)]
    return float(past.iloc[-1]) if len(past) else None


@ttl_cache(60)
def intraday(symbol: str, days: int) -> dict:
    minutes = BARS[days]
    try:
        bars = yf.Ticker(symbol).history(period=f"{days}d", interval=f"{minutes}m", prepost=False)
    except Exception as exc:
        log.warning("No prices within the day for %s", symbol, exc_info=True)
        raise market.DataUnavailable("Prices within the day did not load. Try again in a minute.") from exc
    points = [] if bars.empty else steps(bars["Close"], minutes, quote := watchlist.latest_quote(symbol))
    if len(points) < 2:
        raise market.DataUnavailable(f"There are no prices within the day for {symbol}.")
    first = market.price_day(points[0]["at"]).date()
    return {
        "points": points,
        "start": start(first, quote, market.daily(symbol, 5, False)["Close"]),
        **extremes(bars, [p["price"] for p in points]),
    }


def extremes(bars: pd.DataFrame, also: list[float | None]) -> dict:
    """The lowest and highest price anyone paid, and not only at the end of a step."""
    prices = [bars["Low"].min(), bars["High"].max(), *also]
    prices = [float(p) for p in prices if p is not None and p > 0]  # leaves out NaN too
    return {"low": min(prices, default=None), "high": max(prices, default=None)}


def shown(bars: pd.DataFrame, which: str, last: pd.Timestamp) -> pd.DataFrame:
    """The days a range of the price chart covers, after the close it starts from."""
    if which in ("5y", "10y", "all"):
        return bars
    since = pd.Timestamp(last.year - 1, 12, 31) if which == "ytd" else last - pd.DateOffset(months=SPANS[which])
    return bars[bars.index > since]


def span(symbol: str, which: str) -> dict:
    """The lowest and highest price within a range of the price chart."""
    quote = market.profile(symbol)
    now = pd.Timestamp(market.price_day(quote["price_time"]).date()) if quote["price_time"] else None
    # The day's own low and high can be newer than the saved daily prices.
    today = [quote["price"], quote.get("day_low"), quote.get("day_high")]
    if which in ("1d", "5d"):
        found = intraday(symbol, SPANS[which])
        same_day = now is not None and market.price_day(found["points"][-1]["at"]).date() == now.date()
        return extremes(pd.DataFrame({"Low": [found["low"]], "High": [found["high"]]}), today if same_day else [])
    bars = market.daily(symbol, SPANS[which] if which in ("10y", "all") else 5, False)
    last = max(bars.index[-1], now) if now is not None else bars.index[-1]
    days = shown(bars, which, last)
    before = bars[bars.index < days.index[0]] if len(days) else bars
    start_from = [float(before["Close"].iloc[-1])] if len(before) else []
    return extremes(days, start_from + (today if now == last else []))


def returns(stock: pd.Series, index: pd.Series) -> list[dict]:
    """How much each grew over the same days, up to the last day that both have. The longest time comes last."""
    both = pd.concat([stock, index], axis=1, keys=["stock", "market"]).dropna()
    if both.empty:
        return []
    last = both.index[-1]
    out = []

    def add(label: str, first: pd.Series) -> None:
        grew = (both.iloc[-1] / first - 1) * 100
        out.append({"label": label, "stock": clean(float(grew["stock"])), "market": clean(float(grew["market"]))})

    longest = last
    for key, label in PERIODS.items():
        since = pd.Timestamp(last.year - 1, 12, 31) if key == "year" else last - pd.DateOffset(years=int(key))
        before = both[both.index <= since]
        if len(before):
            first = before.iloc[-1]
        elif both.index[0] - since <= GRACE:
            first = both.iloc[0]
        else:
            continue  # the company was not listed yet
        add(label, first)
        longest = min(longest, since)
    if longest - both.index[0] > timedelta(days=90):
        add(f"Since {both.index[0]:%b %Y}", both.iloc[0])
    return out


def _with_dividends(symbol: str) -> pd.Series:
    quote = watchlist.latest_quote(symbol)
    return market.closes_to_now(
        market.daily(symbol, market.ALL_YEARS, True)["Close"], quote["price"], quote["price_time"]
    )


def against_market(symbol: str) -> dict:
    fund, name = portfolio.MARKET
    if symbol == fund:
        return {"market": name, "rows": []}
    return {"market": name, "rows": returns(_with_dividends(symbol), _with_dividends(fund))}
