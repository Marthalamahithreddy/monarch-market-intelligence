"""What to know before selling: the gain, how long the shares were held, and why they were bought.

Nothing here says whether to sell. The tax lines are the general US rules, and leave out everything personal.
"""

import logging
from datetime import date, datetime, timedelta

from . import accounts, journal, market, portfolio, upcoming, watchlist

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


def lots(trades: list[dict], least: float = portfolio.DUST) -> list[dict]:
    """The purchases of one stock that are still held, oldest first. Earlier sales used up the oldest shares."""
    left: list[dict] = []
    for t in trades:
        if t["side"] == "spin":
            for lot in left:
                lot["each"] *= 1 - t["part"]
            continue
        if t.get("lots"):
            left += [dict(lot) for lot in t["lots"]]
            continue
        if t["side"] == "buy":
            each = (t["shares"] * t["price"] + t["fee"]) / t["shares"]
            left.append({"day": date.fromisoformat(t["day"]), "shares": t["shares"], "each": each})
            continue
        gone = t["shares"]
        while left and gone > least:
            used = min(gone, left[0]["shares"])
            left[0]["shares"] -= used
            gone -= used
            if left[0]["shares"] < least:
                left.pop(0)
    return left


def steps(symbol: str, every: list[dict], until: str = "9999") -> list[dict]:
    """The trades of one stock in an account, in today's shares, ready for `lots`. `every` is all the account's trades.

    Shares received in a spin-off keep the day and a part of the cost of the shares they came from, as US tax does.
    """
    mine = [t for t in every if t["symbol"] == symbol and t["day"] < until]
    if not mine:
        return []
    splits = portfolio.own_history(symbol, date.fromisoformat(mine[0]["day"]))["splits"]
    parts: dict[str, float] = {}
    for t in portfolio.given_away(symbol, every):
        if t["day"] < until:
            parts[t["day"]] = parts.get(t["day"], 0.0) + t["part"]
    out = [(day, 0, {"side": "spin", "day": day, "part": part}) for day, part in parts.items()]
    for t in mine:
        now = portfolio.in_todays_shares(t, splits) | {"then": t["shares"]}
        if t.get("source"):
            old = lots(steps(t["source"], every, t["day"]), portfolio.dust(t["source"]))
            whole = sum(lot["shares"] for lot in old)
            now["lots"] = [
                {"day": lot["day"], "shares": n, "each": lot["each"] * lot["shares"] * t["part"] / n}
                for lot in old
                if (n := now["shares"] * lot["shares"] / whole)
            ]
        out.append((t["day"], 1, now))
    return [t for *_, t in sorted(out, key=lambda s: s[:2])]


def sale(held: list[dict], shares: float, price: float, today: date, least: float = portfolio.DUST) -> dict:
    """What selling some of the shares would realise, oldest first, split by how long they were held."""
    parts = {kind: {"shares": 0.0, "cost": 0.0, "value": 0.0} for kind in ("long", "short")}
    left, turns = shares, None
    for lot in held:
        used = min(left, lot["shares"])
        if used < least:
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


def _held(symbol: str, scope: str) -> tuple[list[dict], dict]:
    """The accounts that still own the stock, the largest first, each with its lots."""
    trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
    if not trades:
        raise market.DataUnavailable(f"You have no trades in {portfolio.called(symbol)}.")
    history = portfolio.own_history(symbol, date.fromisoformat(trades[0]["day"]))
    out = []
    for a in accounts.holding(symbol, scope):
        left = lots(steps(symbol, a["every"]), portfolio.dust(symbol))
        owned = sum(lot["shares"] for lot in left)
        if owned >= portfolio.dust(symbol):
            out.append({**{k: a[k] for k in ("id", "name", "retirement")}, "shares": owned, "lots": left})
    return sorted(out, key=lambda a: a["shares"], reverse=True), history


def _count(owned: float, symbol: str) -> str:
    number = f"{owned:,.8f}".rstrip("0").rstrip(".")
    name = portfolio.called(symbol)
    of = {"share": f"shares of {name}", "crypto": name, "gold": "ounces of gold"}
    return f"{number} {of[portfolio.kind(symbol)]}"


def check(symbol: str, shares: float | None, scope: str = "all") -> dict:
    """For one account, because the oldest shares are counted in each account by itself."""
    owners, history = _held(symbol, scope)
    if not owners:
        raise market.DataUnavailable(f"You no longer own {portfolio.called(symbol)}.")
    seller = owners[0]
    held, owned, least = seller["lots"], seller["shares"], portfolio.dust(symbol)
    if shares is not None and not 0 < shares <= owned + least:
        where = f" in {seller['name']}" if len(portfolio.names()) > 1 else ""
        raise portfolio.BadTrade(f"You own {_count(owned, symbol)}{where}.")
    mine = [portfolio.in_todays_shares(t, history["splits"]) for t in portfolio.saved() if t["symbol"] == symbol]
    history, quote, left = portfolio._priced(symbol, mine, history, watchlist.latest_quote)
    kind = portfolio.kind(symbol)
    today = datetime.now(market.NY).date()
    spun = [d.date() for d in history["spun"].index if d.date() > held[0]["day"]]
    result = sale(held, owned if shares is None else min(shares, owned), quote["price"], today, least)
    # A purchase in any of the accounts counts for the rule about losses.
    everywhere = [lot["day"] for a in _held(symbol, "all")[0] for lot in a["lots"] if today - lot["day"] <= WASH]
    result["bought_lately"] = max(everywhere).isoformat() if everywhere else None
    return {
        "symbol": symbol,
        "name": portfolio.called(symbol) if kind != "share" else quote["name"],
        "kind": kind,
        "owned": owned,
        "price": quote["price"],
        "price_time": quote["price_time"],
        "sale": result,
        "account": seller["id"],
        "retirement": seller["retirement"],
        "accounts": [{k: a[k] for k in ("id", "name", "shares")} for a in owners],
        "spun_off": spun[-1].isoformat() if spun else None,
        "divided": any(t.get("source") and symbol in (t["source"], t["symbol"]) for t in portfolio.saved()),
        "reason": next(iter(journal.view(symbol)), None),
        "coming": _coming(symbol, today) if kind == "share" and not left else [],
    }
