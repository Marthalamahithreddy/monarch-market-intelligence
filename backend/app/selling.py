"""What to know before selling: the gain, how long the shares were held, and why they were bought.

Nothing here says whether to sell. The tax lines are the general US rules, and leave out everything personal.
"""

import logging
from datetime import date, datetime, timedelta

from . import journal, market, portfolio, upcoming, watchlist

log = logging.getLogger(__name__)
WASH = timedelta(days=30)  # buying this close to a sale at a loss puts the loss off, before or after it
SOON = timedelta(days=30)


def long_from(bought: date) -> date:
    """The first day on which a sale counts as held for more than a year. The day of purchase is not counted."""
    begins = bought + timedelta(days=1)
    try:
        return begins.replace(year=begins.year + 1)
    except ValueError:  # February 29
        return date(begins.year + 1, 3, 1)


def lots(trades: list[dict]) -> list[dict]:
    """The purchases that are still held, oldest first. Earlier sales used up the oldest shares."""
    left: list[dict] = []
    for t in trades:
        if t["side"] == "buy":
            each = (t["shares"] * t["price"] + t["fee"]) / t["shares"]
            left.append({"day": date.fromisoformat(t["day"]), "shares": t["shares"], "each": each})
            continue
        gone = t["shares"]
        while left and gone > portfolio.DUST:
            used = min(gone, left[0]["shares"])
            left[0]["shares"] -= used
            gone -= used
            if left[0]["shares"] < portfolio.DUST:
                left.pop(0)
    return left


def sale(held: list[dict], shares: float, price: float, today: date) -> dict:
    """What selling some of the shares would realise, oldest first, split by how long they were held."""
    parts = {kind: {"shares": 0.0, "cost": 0.0, "value": 0.0} for kind in ("long", "short")}
    left, turns = shares, None
    for lot in held:
        used = min(left, lot["shares"])
        if used < portfolio.DUST:
            break
        left -= used
        over = today >= long_from(lot["day"])
        if not over:
            turns = long_from(lot["day"])  # the last of them to pass one year
        part = parts["long" if over else "short"]
        part["shares"] += used
        part["cost"] += used * lot["each"]
        part["value"] += used * price
    out = {k: {**p, "gain": p["value"] - p["cost"]} if p["shares"] else None for k, p in parts.items()}
    some = [p for p in out.values() if p]
    gain = sum(p["gain"] for p in some)
    recent = [lot["day"] for lot in held if today - lot["day"] <= WASH]
    return {
        "shares": sum(p["shares"] for p in some),
        "value": sum(p["value"] for p in some),
        "cost": sum(p["cost"] for p in some),
        "gain": gain,
        **out,
        "all_long_on": turns.isoformat() if turns else None,
        "loss": any(p["gain"] < 0 for p in some),
        "bought_lately": max(recent).isoformat() if recent else None,
    }


def _coming(symbol: str, today: date) -> list[dict]:
    """Dates soon enough to matter for a decision today."""
    out = []
    try:
        ex = market.profile(symbol).get("ex_dividend")
        if ex and today < date.fromisoformat(ex) <= today + SOON:
            out.append({"kind": "dividend", "day": ex, "confirmed": True})
    except Exception:
        log.warning("No dividend date for %s", symbol, exc_info=True)
    try:
        results = upcoming.next_results(symbol)
        if results["date"] and today <= date.fromisoformat(results["date"]) <= today + SOON:
            out.append({"kind": "results", "day": results["date"], "confirmed": results["confirmed"]})
    except Exception:
        log.warning("No results date for %s", symbol, exc_info=True)
    return sorted(out, key=lambda c: c["day"])


def check(symbol: str, shares: float | None) -> dict:
    trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
    if not trades:
        raise market.DataUnavailable(f"You have no trades in {symbol}.")
    first = date.fromisoformat(trades[0]["day"])
    history = portfolio._history(symbol, first)
    held = lots([portfolio.in_todays_shares(t, history["splits"]) for t in trades])
    owned = sum(lot["shares"] for lot in held)
    if owned < portfolio.DUST:
        raise market.DataUnavailable(f"You no longer own {symbol}.")
    if shares is not None and not 0 < shares <= owned + portfolio.DUST:
        raise portfolio.BadTrade(f"You own {owned:,.4f}".rstrip("0").rstrip(".") + f" shares of {symbol}.")
    quote = watchlist.latest_quote(symbol)
    today = datetime.now(market.NY).date()
    spun = [d.date() for d in history["spun"].index if d.date() > held[0]["day"]]
    return {
        "symbol": symbol,
        "name": quote["name"],
        "owned": owned,
        "price": quote["price"],
        "price_time": quote["price_time"],
        "sale": sale(held, owned if shares is None else min(shares, owned), quote["price"], today),
        "spun_off": spun[-1].isoformat() if spun else None,
        "reason": next(iter(journal.view(symbol)), None),
        "coming": _coming(symbol, today),
    }
