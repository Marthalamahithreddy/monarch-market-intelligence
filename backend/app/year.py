"""One year of the user's own investing: the gain, what caused it, the sales and the dividends.

It adds up what the user entered. It is not a tax form: a broker counts some days and costs differently.
"""

from datetime import date, datetime

import pandas as pd

from . import accounts, inflation, market, portfolio, selling, watchlist
from .portfolio import BadTrade


def _sales(scope: str, year: int) -> list[dict]:
    """Every sale in the year, with the oldest shares counted first in each account by itself."""
    out = []
    for symbol in sorted({t["symbol"] for t in accounts.trades(scope) if t["side"] == "sell"}):
        least = portfolio.dust(symbol)
        for account in accounts.holding(symbol, scope):
            trades = selling.steps(symbol, account["every"])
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
                        "shares": t["then"],  # as they were on that day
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


def between(
    found: dict[str, dict], start: date, end: date, worth: inflation.Price
) -> tuple[list[dict], list[tuple[date, float]], float]:
    """What each stock did between the ends of two days. Then every payment, and what inflation cost."""
    rows, every, cost = [], [], 0.0
    for symbol, f in found.items():
        begin, now = _at(f["daily"], start), _at(f["daily"], end)
        flows = _in(f["flows"], start, end)
        paid = sum(a * worth(d) for d, a in _in(f["paid"], start, end))
        if begin or now or flows:
            plain = now - begin + sum(a for _, a in flows)
            begin *= worth(start)
            gain = now - begin + sum(a * worth(d) for d, a in flows)
            cost += plain - gain
            called = f["row"]["name"]
            row = {"symbol": symbol, "name": called, "start": begin, "end": now, "dividends": paid, "gain": gain}
            rows.append(row)
        every += flows
    return rows, every, cost


def fund(
    start: date, end: date, value: float, flows: list[tuple[date, float]], against: str, worth: inflation.Price
) -> dict:
    """What the same money would have gained in an index fund. `gain` is null when that cannot be worked out."""
    ticker, name = portfolio.AGAINST[against]
    age = (date.today() - start).days / 365
    close = market.daily(ticker, next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
    quote = watchlist.latest_quote(ticker)
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    close = close[close.index <= pd.Timestamp(end)]
    paid = -value * worth(start) + sum(a * worth(d) for d, a in flows)
    if value > 0:
        # From the close of the year before, which is where the user's own year starts too.
        close = close[close.index >= close.index[close.index <= pd.Timestamp(start)][-1]]
        flows = [(close.index[0].date(), -value), *flows]
    else:
        close = close[close.index > pd.Timestamp(start)]
    series = portfolio.same_money_in(close, flows)
    return {"name": name, "gain": None if series is None else float(series.iloc[-1]) + paid}


def view(year: int | None = None, scope: str = "all", against: str = "sp500", real: bool = False) -> dict:
    """`real` gives everything but the sales in the money of the year's last day. Tax takes no notice of inflation."""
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

    prices = inflation.try_money_of(end) if real else None
    worth = prices[0] if prices else lambda _: 1.0
    rows, every, cost = between(found, start, end, worth)
    mine = [
        (t, worth(date.fromisoformat(t["day"]))) for t in trades if start.isoformat() < t["day"] and not t.get("source")
    ]
    begin, now = sum(r["start"] for r in rows), sum(r["end"] for r in rows)
    try:
        same = fund(start, end, begin / worth(start), every, against, worth)
    except Exception:
        portfolio.log.warning("No index to compare the year with", exc_info=True)
        same = None
    sales = _sales(scope, year)
    taxed = [s for s in sales if not s["retirement"]]
    return {
        "years": years,
        "year": year,
        "until": end.isoformat(),
        "over": end.isoformat() == f"{year}-12-31" and today.year > year,
        "start": begin,
        "end": now,
        "bought": sum(t["shares"] * t["price"] * w for t, w in mine if t["side"] == "buy"),
        "sold": sum(t["shares"] * t["price"] * w for t, w in mine if t["side"] == "sell"),
        "fees": sum(t["fee"] * w for t, w in mine),
        "dividends": sum(r["dividends"] for r in rows),
        "gain": sum(r["gain"] for r in rows),
        "market": same,
        # `rose` is null when the year has no figure of its own yet.
        "inflation": prices
        and {
            "rose": 100 * (worth(start) - 1) if prices[1] >= f"{year}-01" else None,
            "cost": cost,
            "until": prices[1],
        },
        "note": inflation.MISSING if real and not prices else None,
        "holdings": sorted(rows, key=lambda r: -r["gain"]),
        "sales": sales,
        "realised": {k: sum(s[k] for s in taxed) for k in ("long", "short")},
        "retirement": sum(s["gain"] for s in sales if s["retirement"]) if len(taxed) < len(sales) else None,
    }
