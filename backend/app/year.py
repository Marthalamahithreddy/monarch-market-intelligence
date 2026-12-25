"""One year of the user's own investing: the gain, what caused it, the sales and the dividends.

It adds up what the user entered. It is not a tax form: a broker counts some days and costs differently.
"""

from datetime import date, datetime

import pandas as pd

from . import accounts, market, portfolio, selling, watchlist
from .portfolio import BadTrade


def _sales(scope: str, year: int) -> list[dict]:
    """Every sale in the year, with the oldest shares counted first in each account by itself."""
    out = []
    for symbol in sorted({t["symbol"] for t in accounts.trades(scope) if t["side"] == "sell"}):
        first = min(t["day"] for t in portfolio.saved() if t["symbol"] == symbol)
        splits = portfolio._history(symbol, date.fromisoformat(first))["splits"]
        least = portfolio.dust(symbol)
        for account in accounts.holding(symbol, scope):
            trades = [portfolio.in_todays_shares(t, splits) for t in account["trades"]]
            for i, t in enumerate(trades):
                day = date.fromisoformat(t["day"])
                if t["side"] != "sell" or day.year != year:
                    continue
                held = selling.lots(trades[:i], least)
                net = (t["shares"] * t["price"] - t["fee"]) / t["shares"]
                done = selling.sale(held, t["shares"], net, day, least)
                parts = {k: done[k]["gain"] if done[k] else 0.0 for k in ("long", "short")}
                out.append(
                    {
                        "symbol": symbol,
                        "name": portfolio.called(symbol),
                        "day": t["day"],
                        "account": account["name"],
                        "retirement": account["retirement"],
                        "shares": account["trades"][i]["shares"],  # as they were on that day
                        "value": done["value"],
                        "gain": done["gain"],
                        **parts,
                    }
                )
    return sorted(out, key=lambda s: (s["day"], s["symbol"]))


def _at(series: pd.Series, day: date) -> float:
    """The value at the end of a day, or of the last trading day before it."""
    before = series[series.index <= pd.Timestamp(day)].dropna()
    return float(before.iloc[-1]) if len(before) else 0.0


def _in(flows: list[tuple[date, float]], start: date, end: date) -> list[tuple[date, float]]:
    return [(d, a) for d, a in flows if start < d <= end]


def _fund(start: date, end: date, value: float, flows: list[tuple[date, float]], against: str) -> dict:
    """What the same money would have gained in an index fund. `gain` is null when that cannot be worked out."""
    fund, name = portfolio.AGAINST[against]
    age = (date.today() - start).days / 365
    close = market.daily(fund, next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
    quote = watchlist.latest_quote(fund)
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    close = close[close.index <= pd.Timestamp(end)]
    if value > 0:
        # From the close of the year before, which is where the user's own year starts too.
        close = close[close.index >= close.index[close.index <= pd.Timestamp(start)][-1]]
        flows = [(close.index[0].date(), -value), *flows]
    else:
        close = close[close.index > pd.Timestamp(start)]
    series = portfolio.same_money_in(close, flows)
    return {"name": name, "gain": None if series is None else float(series.iloc[-1]) + sum(a for _, a in flows)}


def view(year: int | None = None, scope: str = "all", against: str = "sp500") -> dict:
    today = datetime.now(market.NY).date()
    trades = accounts.trades(scope)
    years = list(range(today.year, int(trades[0]["day"][:4]) - 1, -1)) if trades else []
    year = year or today.year
    if not trades:
        return {"years": [], "year": year}
    if year not in years:
        raise BadTrade(f"You had no trades in or before {year}.")
    start, end = date(year - 1, 12, 31), min(date(year, 12, 31), today)
    trades = [t for t in trades if t["day"] <= end.isoformat()]
    found = portfolio.work_out(trades)
    missing = sorted(portfolio.called(s) for s, f in found.items() if f is None)
    if missing:
        raise market.DataUnavailable(f"No price is available for {', '.join(missing)}, so the year cannot be added up.")

    rows, every = [], []
    for symbol, f in found.items():
        begin, now = _at(f["daily"], start), _at(f["daily"], end)
        flows = _in(f["flows"], start, end)
        paid = sum(a for _, a in _in(f["paid"], start, end))
        if begin or now or flows:
            gain = now - begin + sum(a for _, a in flows)
            called = f["row"]["name"]
            row = {"symbol": symbol, "name": called, "start": begin, "end": now, "dividends": paid, "gain": gain}
            rows.append(row)
        every += flows
    mine = [t for t in trades if start.isoformat() < t["day"]]
    begin, now = sum(r["start"] for r in rows), sum(r["end"] for r in rows)
    try:
        fund = _fund(start, end, begin, every, against)
    except Exception:
        portfolio.log.warning("No index to compare the year with", exc_info=True)
        fund = None
    sales = _sales(scope, year)
    taxed = [s for s in sales if not s["retirement"]]
    return {
        "years": years,
        "year": year,
        "until": end.isoformat(),
        "over": end.isoformat() == f"{year}-12-31" and today.year > year,
        "start": begin,
        "end": now,
        "bought": sum(t["shares"] * t["price"] for t in mine if t["side"] == "buy"),
        "sold": sum(t["shares"] * t["price"] for t in mine if t["side"] == "sell"),
        "fees": sum(t["fee"] for t in mine),
        "dividends": sum(r["dividends"] for r in rows),
        "gain": sum(r["gain"] for r in rows),
        "market": fund,
        "holdings": sorted(rows, key=lambda r: -r["gain"]),
        "sales": sales,
        "realised": {k: sum(s[k] for s in taxed) for k in ("long", "short")},
        "retirement": sum(s["gain"] for s in sales if s["retirement"]) if len(taxed) < len(sales) else None,
    }
