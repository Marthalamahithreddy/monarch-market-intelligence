"""What the shares the user sold did afterwards, next to the money they got for them.

Both sides are counted alike: dividends go back into the shares, as they do in the index fund. A part that was split
off counts as sold on that day and put back in as well. Tax is not counted.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pandas as pd

from . import accounts, market, portfolio, watchlist

log = logging.getLogger(__name__)
GONE = timedelta(days=14)  # without a new price for this long, a stock no longer trades


def grown(history: dict, day: date) -> float:
    """What one share kept since the end of a day has become, in shares, with everything it paid put back in."""
    since = pd.Timestamp(day)
    paid = history["dividends"]
    paid = paid[(paid > 0) & (paid.index > since)]
    spun = history["spun"]
    parts = spun[(spun > 1) & (spun.index > since)]
    return float((1 + paid / history["close"].reindex(paid.index)).prod() * parts.prod())


def _believable(sale: dict, history: dict) -> bool:
    """Whether the price can be from that day. If not, it was mistyped, or another company has the ticker now."""
    day = pd.Timestamp(sale["day"])
    if day not in history["low"].index:
        return True
    return 0.8 * history["low"][day] <= sale["price"] <= 1.2 * history["high"][day]


def _one(symbol: str, trades: list[dict], today: date) -> tuple[list[dict], str | None]:
    """The sales of one stock, a day's together, and why some of them cannot be followed."""
    try:
        history = portfolio.own_history(symbol, date.fromisoformat(trades[0]["day"]))
        if history.get("left"):
            return [], "price"
        quote = watchlist.latest_quote(symbol)
    except Exception:
        log.warning("Could not follow %s after its sale", symbol, exc_info=True)
        return [], "price"
    if market.price_day(quote["price_time"]).date() < today - GONE:
        return [], "price"
    days: dict[str, dict] = {}
    problem = None
    for t in (t for t in trades if t["side"] == "sell"):
        now = portfolio.in_todays_shares(t, history["splits"])
        if not _believable(now, history):
            problem = "typed"
            continue
        row = days.setdefault(t["day"], {"shares": 0.0, "now": 0.0, "got": 0.0})
        row["shares"] += t["shares"]  # as they were on that day
        row["now"] += now["shares"]
        row["got"] += t["shares"] * t["price"] - t["fee"]
    name = portfolio.called(symbol) if symbol in portfolio.OTHERS else quote["name"]
    rows = []
    for day, row in days.items():
        kept = float(row.pop("now") * quote["price"] * grown(history, date.fromisoformat(day)))
        rows.append({"symbol": symbol, "name": name, "day": day, **row, "kept": kept})
    return [r for r in rows if r["got"] > 0], problem


def _in_fund(rows: list[dict], against: str, today: date) -> str | None:
    """Adds what the money from each sale would be in an index fund now. Gives the fund's name, or None."""
    ticker, name = portfolio.AGAINST[against]
    first = min(date.fromisoformat(r["day"]) for r in rows)
    age = (date.today() - first).days / 365
    try:
        close = market.daily(ticker, next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
        quote = watchlist.latest_quote(ticker)
    except Exception:
        log.warning("No index to compare the sales with", exc_info=True)
        return None
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    if first < close.index[0].date() - timedelta(days=7):
        return None  # sold before the fund existed
    for r in rows:
        r["fund"] = float(portfolio.same_money_in(close, [(date.fromisoformat(r["day"]), -r["got"])]).iloc[-1])
    return name


def view(scope: str = "all", against: str = "sp500") -> dict:
    """Every sale, the newest first, and all of them together."""
    today = datetime.now(market.NY).date()
    grouped: dict[str, list[dict]] = {}
    for t in accounts.trades(scope):
        grouped.setdefault(t["symbol"], []).append(t)
    grouped = {s: ts for s, ts in grouped.items() if any(t["side"] == "sell" for t in ts)}
    with ThreadPoolExecutor(6) as pool:
        found = dict(zip(grouped, pool.map(lambda s: _one(s, grouped[s], today), grouped), strict=True))
    rows = [{**r, "fund": None} for sales, _ in found.values() for r in sales]
    fund = _in_fund(rows, against, today) if rows else None
    total = None
    if rows:
        total = {k: sum(r[k] for r in rows) for k in ("got", "kept")}
        total["fund"] = sum(r["fund"] for r in rows) if fund else None
        total["rose"] = sum(1 for r in rows if r["kept"] > r["got"])
    out = {why: sorted(portfolio.called(s) for s, (_, w) in found.items() if w == why) for why in ("price", "typed")}
    return {
        "sales": sorted(rows, key=lambda r: (r["day"], r["symbol"]), reverse=True),
        "total": total,
        "fund": fund,
        "no_price": out["price"],
        "odd_price": out["typed"],
    }
