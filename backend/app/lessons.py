"""What the user's practice trades have in common: which purchases did well, for which reasons, and what a sale cost.

Each purchase is followed on its own. A sale takes the shares bought first, as brokers do. What came back, with
dividends, stands next to an S&P 500 fund that got the same money on the same days. Everything is a count of what
happened, and with few purchases luck can explain all of it, so the page says that too.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import pandas as pd

from . import afterwards, market, portfolio, practice, watchlist

log = logging.getLogger(__name__)
LEAST = 3  # purchases, or sales, before anything is said about them
MANY = 30  # purchases, below which luck is mentioned
LONGER = 1.5  # times as long, before one is called longer than the other


def _follow(symbol: str, orders: list[dict]) -> list[dict]:
    """Every purchase of one stock, in the parts in which it was sold or is still held."""
    trades = [
        {"id": o["id"], "why": o["why"], "symbol": symbol, "side": o["side"], "fee": 0.0}
        | {"day": datetime.fromisoformat(o["at"]).astimezone(market.NY).date().isoformat()}
        | {"shares": o["filled"], "price": o["price"]}
        for o in orders
    ]
    history = portfolio.own_history(symbol, date.fromisoformat(trades[0]["day"]))
    now = datetime.now(market.NY).date().isoformat()
    lots: list[dict] = []
    for t in (portfolio.in_todays_shares(t, history["splits"]) for t in trades):
        if t["side"] == "buy":
            lots.append(t | {"left": t["shares"], "parts": []})
            continue
        selling = t["shares"]
        for lot in lots:
            some = min(selling, lot["left"])
            if some > 1e-9:
                lot["parts"].append({"shares": some, "price": t["price"], "until": t["day"], "sold": True})
                lot["left"] -= some
                selling -= some
    price = None
    for lot in lots:
        if lot["left"] > portfolio.DUST:
            price = price or practice._quote(symbol)["price"]
            lot["parts"].append({"shares": lot["left"], "price": price, "until": now, "sold": False})
        for part in lot["parts"]:
            part["paid"] = part["shares"] * lot["price"]
            part["back"] = part["shares"] * (part["price"] + _received(history, lot["day"], part["until"]))
    return lots


def _received(history: dict, bought: str, until: str) -> float:
    """What one share paid out in between: dividends, and the cash that Practice gives for a part that was split off."""
    first, last = pd.Timestamp(bought), pd.Timestamp(until)
    paid, spun, close = history["dividends"], history["spun"], history["close"]
    total = float(paid[(paid.index > first) & (paid.index <= last)].sum())
    for at, ratio in spun[(spun.index > first) & (spun.index <= last)].items():
        total += float(close[close.index < at].iloc[-1]) * (1 - 1 / ratio) if ratio > 1 else 0.0
    return total


def _add_fund(lots: list[dict]) -> bool:
    """Adds what the same money would have become in an S&P 500 fund. False if its prices are missing."""
    first = min(date.fromisoformat(lot["day"]) for lot in lots)
    age = (date.today() - first).days / 365
    try:
        close = market.daily(portfolio.MARKET[0], next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
        quote = watchlist.latest_quote(portfolio.MARKET[0])
    except market.DataUnavailable:
        return False
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    for lot in lots:
        for part in lot["parts"]:
            start, end = (float(close[close.index <= pd.Timestamp(d)].iloc[-1]) for d in (lot["day"], part["until"]))
            part["fund"] = part["paid"] * end / start
    return True


def _purchase(lot: dict, fund: bool) -> dict:
    paid, back = (sum(p[k] for p in lot["parts"]) for k in ("paid", "back"))
    return {k: lot[k] for k in ("id", "symbol", "day", "why")} | {
        "paid": paid,
        "gain": back - paid,
        "gain_pct": 100 * (back / paid - 1),
        "fund_pct": 100 * (sum(p["fund"] for p in lot["parts"]) / paid - 1) if fund else None,
        "held": any(not p["sold"] for p in lot["parts"]),
    }


def _dollars(amount: float) -> str:
    return f"${abs(amount):,.0f}"


def _gained(amount: float) -> str:
    return f"{'gained' if amount >= 0 else 'lost'} {_dollars(amount)}"


def _days(parts: list[tuple[int, float]]) -> float:
    """How long the money was in, on average."""
    return sum(days * paid for days, paid in parts) / sum(paid for _, paid in parts)


def _patience(lots: list[dict]) -> str | None:
    """Whether what rose was sold sooner than what fell. Still holding a loss counts as keeping it."""
    rose, fell = [], []
    for lot in lots:
        for p in lot["parts"]:
            days = (date.fromisoformat(p["until"]) - date.fromisoformat(lot["day"])).days
            if p["sold"] and p["back"] > p["paid"]:
                rose.append((days, p["paid"]))
            elif p["back"] < p["paid"]:
                fell.append((days, p["paid"]))
    if min(len(rose), len(fell)) < LEAST:
        return None
    up, down = _days(rose), _days(fell)
    if down > LONGER * max(up, 1):
        return (
            f"You sold what had risen after {up:,.0f} days on average, and kept what had fallen for {down:,.0f}. "
            "Many people do this, because selling at a loss hurts."
        )
    if up > LONGER * max(down, 1):
        return f"You kept what rose for {up:,.0f} days on average, and what fell for {down:,.0f}."
    return None


def _after_sales() -> str | None:
    """What the shares that were sold did afterwards."""
    by: dict[str, list[dict]] = {}
    for t in practice.trades():
        by.setdefault(t["symbol"], []).append(t)
    today = datetime.now(market.NY).date()
    sales = [s for symbol, ts in by.items() for s in afterwards._one(symbol, ts, today)[0]]
    if len(sales) < LEAST:
        return None
    more = sum(s["kept"] - s["got"] for s in sales)
    better = sum(s["kept"] < s["got"] for s in sales)
    what = "more" if more > 0 else "less"
    return (
        f"What you sold would be worth {_dollars(more)} {what} today than what you got for it. "
        f"{better} of {len(sales)} sales have saved you money so far."
    )


def view() -> dict:
    """{purchases, lessons, reasons, missing}. The purchases are the newest first."""
    orders = practice.orders("filled")
    by: dict[str, list[dict]] = {}
    for o in sorted(orders, key=lambda o: (o["at"], o["id"])):
        by.setdefault(o["symbol"], []).append(o)
    out = {"purchases": [], "lessons": [], "reasons": [], "missing": [], "few": True}
    if sum(o["side"] == "buy" for o in orders) < LEAST:
        return out

    def one(symbol: str) -> list[dict] | None:
        try:
            return _follow(symbol, by[symbol])
        except Exception:
            log.warning("The practice trades in %s could not be followed", symbol, exc_info=True)
            return None

    with ThreadPoolExecutor(6) as pool:
        found = dict(zip(by, pool.map(one, by), strict=True))
    out["missing"] = sorted(s for s, lots in found.items() if lots is None)
    lots = [lot for each in found.values() for lot in each or [] if lot["parts"]]
    if len(lots) < LEAST:
        return out
    fund = _add_fund(lots)
    done = sorted((_purchase(lot, fund) for lot in lots), key=lambda p: (p["day"], p["id"]), reverse=True)
    out |= {"purchases": done, "few": len(done) < MANY}

    gain, count = sum(p["gain"] for p in done), len(done)
    if fund:
        better = sum(p["gain_pct"] > p["fund_pct"] for p in done)
        same = sum(p["paid"] * p["fund_pct"] / 100 for p in done)
        out["lessons"].append(
            f"{better} of your {count} purchases did better than an S&P 500 fund on the same days. Together they "
            f"{_gained(gain)}. The same money in the fund would have {_gained(same)}."
        )
    best = max(done, key=lambda p: p["gain"])
    if count > LEAST and gain > 0 and best["gain"] > gain / 2:
        out["lessons"].append(
            f"One purchase, {best['symbol']}, gained {_dollars(best['gain'])}. All the others together "
            f"{_gained(gain - best['gain'])}."
        )
    out["lessons"] += [s for s in (_patience(lots), _after_sales()) if s]

    reasons: dict[str | None, list[dict]] = {}
    for p in done:
        reasons.setdefault(p["why"], []).append(p)
    if any(reasons):
        for why, some in reasons.items():
            paid = sum(p["paid"] for p in some)
            of = lambda k, some=some, paid=paid: sum(p["paid"] * p[k] for p in some) / paid  # noqa: E731
            out["reasons"].append(
                {
                    "why": why,
                    "count": len(some),
                    "gain_pct": of("gain_pct"),
                    "fund_pct": of("fund_pct") if fund else None,
                }
            )
        out["reasons"].sort(key=lambda r: (r["why"] is None, -r["count"]))
    return out
