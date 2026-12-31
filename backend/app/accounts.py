"""The user's accounts, such as one at each broker or one for a family member, and what each holds.

A "scope" says which accounts to show: "all", an account's number, or "person:" and a name.
"""

import logging
import math
import re
from collections import Counter
from contextlib import closing
from datetime import date, datetime

import pandas as pd

from . import inflation, market, own, portfolio
from .portfolio import BadTrade, connect

log = logging.getLogger(__name__)
MOST = 20
PERSON = "person:"


def saved() -> list[dict]:
    with closing(connect()) as con:
        rows = con.execute("SELECT id, name, owner, retirement FROM accounts ORDER BY id").fetchall()
    return [{"id": i, "name": n, "owner": o, "retirement": bool(r)} for i, n, o, r in rows]


def _tidy(name: str, owner: str, but: int | None = None) -> tuple[str, str]:
    name, owner = " ".join(name.split()), " ".join(owner.split())
    if not name:
        raise BadTrade("Give the account a name.")
    others = [a for a in saved() if a["id"] != but]
    if name.casefold() in (a["name"].casefold() for a in others):
        raise BadTrade(f"You already have an account named {name}.")
    # "mum" and "Mum" are the same person.
    owner = next((a["owner"] for a in others if a["owner"].casefold() == owner.casefold()), owner)
    return name, owner


def add(name: str, owner: str, retirement: bool) -> int:
    name, owner = _tidy(name, owner)
    if len(saved()) >= MOST:
        raise BadTrade(f"MMI holds up to {MOST} accounts.")
    with closing(connect()) as con, con:
        row = con.execute("INSERT INTO accounts (name, owner, retirement) VALUES (?, ?, ?)", (name, owner, retirement))
        return row.lastrowid


def change(account: int, name: str, owner: str, retirement: bool) -> bool:
    name, owner = _tidy(name, owner, but=account)
    with closing(connect()) as con, con:
        values = (name, owner, retirement, account)
        return con.execute("UPDATE accounts SET name=?, owner=?, retirement=? WHERE id=?", values).rowcount > 0


def delete(account: int) -> bool:
    """Only an empty account can go, so that no trade is lost by mistake."""
    known = [a["id"] for a in saved()]
    if account not in known:
        return False
    if len(known) == 1:
        raise BadTrade("This is your only account. You can rename it.")
    used = any(t["account"] == account for t in portfolio.saved())
    if used or any(account in (m["source"], m["target"]) for m in portfolio.moves()):
        raise BadTrade("This account still has trades or moved shares. Move or delete them first.")
    if own.saved({account}):
        raise BadTrade("This account still has cash or other things. Delete them first.")
    with closing(connect()) as con, con:
        con.execute("DELETE FROM accounts WHERE id=?", (account,))
        con.execute("DELETE FROM regular WHERE account=?", (account,))
    return True


def within(scope: str) -> set[int]:
    """The accounts a scope means."""
    everyone = saved()
    if scope == "all":
        return {a["id"] for a in everyone}
    if scope.startswith(PERSON):
        found = {a["id"] for a in everyone if a["owner"] == scope.removeprefix(PERSON)}
    else:
        found = {a["id"] for a in everyone if str(a["id"]) == scope}
    if not found:
        raise market.DataUnavailable("That account no longer exists.")
    return found


# --- Moving ---------------------------------------------------------------------------------------


def _both(source: int, target: int) -> None:
    if source == target or not {source, target} <= {a["id"] for a in saved()}:
        raise BadTrade("Choose two different accounts.")


def move(symbol: str, day: date, shares: float, source: int, target: int) -> None:
    """Shares that a broker transferred. It is not a sale, so nothing is gained or lost."""
    _both(source, target)
    if not (math.isfinite(shares) and shares > 0):
        raise BadTrade("Shares must be above zero.")
    if not date(1980, 1, 1) <= day <= datetime.now(market.NY).date():
        raise BadTrade("That is not a possible date.")
    new = {"symbol": symbol, "day": day.isoformat(), "shares": shares, "source": source, "target": target}
    trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
    if not trades:
        raise BadTrade(f"You have no trades in {portfolio.called(symbol)}.")
    portfolio.check_sales(symbol, trades, [*(m for m in portfolio.moves() if m["symbol"] == symbol), new])
    with closing(connect()) as con, con:
        con.execute(
            """INSERT INTO moves (symbol, day, shares, source, target)
               VALUES (:symbol, :day, :shares, :source, :target)""",
            new,
        )


def undo_move(move_id: int) -> bool:
    moves = portfolio.moves()
    gone = next((m for m in moves if m["id"] == move_id), None)
    if gone is None:
        return False
    symbol = gone["symbol"]
    trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
    portfolio.check_sales(symbol, trades, [m for m in moves if m["symbol"] == symbol and m is not gone])
    with closing(connect()) as con, con:
        con.execute("DELETE FROM moves WHERE id=?", (move_id,))
    return True


def correct(symbol: str, source: int, target: int) -> int:
    """Put every trade in a stock into another account, for trades that were entered in the wrong one."""
    _both(source, target)
    trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
    wrong = [t["id"] for t in trades if t["account"] == source]
    if not wrong:
        raise BadTrade(f"That account has no trades in {portfolio.called(symbol)}.")
    after = [{**t, "account": target} if t["account"] == source else t for t in trades]
    portfolio.check_sales(symbol, after)
    with closing(connect()) as con, con:
        con.executemany("UPDATE trades SET account=? WHERE id=?", [(target, i) for i in wrong])
        con.execute("UPDATE regular SET account=? WHERE symbol=? AND account=?", (target, symbol, source))
    return len(wrong)


# --- What each holds ------------------------------------------------------------------------------


def _all_trades() -> list[dict]:
    """Every trade, in the account where its shares are now."""
    trades, moved = portfolio.saved(), portfolio.moves()
    out = [t for t in trades if t["symbol"] not in {m["symbol"] for m in moved}]
    for symbol in sorted({m["symbol"] for m in moved}):
        mine = [t for t in trades if t["symbol"] == symbol]
        try:
            splits = portfolio.own_history(symbol, date.fromisoformat(mine[0]["day"]))["splits"]
        except Exception:
            # Without prices the stock has no value either, and the page says so.
            log.warning("Splits of %s could not be checked", symbol, exc_info=True)
            splits = pd.Series(dtype=float)
        try:
            out += portfolio.by_account(symbol, mine, [m for m in moved if m["symbol"] == symbol], splits)
        except BadTrade:
            log.warning("The moves of %s do not fit its trades", symbol, exc_info=True)
            out += mine
    return portfolio._in_order(out)


def trades(scope: str = "all") -> list[dict]:
    """What the sums are worked out from. For every account together, that is each trade as it was entered."""
    ids = within(scope)
    if scope == "all":
        return portfolio._in_order(portfolio.saved())
    return [t for t in _all_trades() if t["account"] in ids]


def _summary(accounts: list[dict], real: bool = False) -> list[dict]:
    """The value and gain of each account. They add up to the whole."""
    every = _all_trades()
    prices = inflation.try_money_of(datetime.now(market.NY).date()) if real else None
    out = []
    each = [portfolio.work_out([t for t in every if t["account"] == a["id"]]) for a in accounts]
    day = portfolio.last_day(*each)  # the same for all, so that they add up
    for a, found in zip(accounts, each, strict=True):
        if prices:
            found = {s: f and portfolio.after_inflation(f, prices[0]) for s, f in found.items()}
        known = all(found.values())
        rows = [f["row"] for f in found.values() if f]
        out.append(
            {
                "id": a["id"],
                "own": sum(x["value"] for x in own.saved({a["id"]})),
                "value": sum(r["value"] for r in rows) if known else None,
                "gain": sum(r["gain"] for r in rows) if known else None,
                "day_change": portfolio.day_change(found, day) if known else None,
            }
        )
    return out


# Percent of the money, without a home, from which one thing deserves a warning.
LARGE = {"stock": 20, "gold": 20, "crypto": 10}


def split(holdings: list[dict], things: list[dict]) -> list[dict]:
    """How everything is divided: stocks, funds, cash and so on, the largest first."""
    groups: Counter = Counter()
    for h in holdings:
        groups[h["group"]] += h["value"]
    for x in things:
        groups[x["kind"]] += x["value"]
    whole = sum(groups.values())
    return [{"group": g, "value": v, "weight": 100 * v / whole} for g, v in groups.most_common() if v > 0]


def large(holdings: list[dict], things: list[dict]) -> list[dict]:
    """Single companies, and crypto and gold as a whole, that are a large part of the money.

    A home is left out of the sum. It would make every other part look small, and it cannot be sold in a hurry.
    """
    parts = split(holdings, [x for x in things if x["kind"] != "property"])
    whole = sum(p["value"] for p in parts)
    found = [{"group": "stock", "name": h["symbol"], "value": h["value"]} for h in holdings if h["group"] == "stock"]
    found += [
        {"group": p["group"], "name": None, "value": p["value"]} for p in parts if p["group"] in ("crypto", "gold")
    ]
    out = [{**f, "weight": 100 * f["value"] / whole} for f in found if f["value"] > 0]
    return sorted((f for f in out if f["weight"] >= LARGE[f["group"]]), key=lambda f: -f["weight"])


def whole(scope: str, bond_funds: bool = False) -> list[dict] | None:
    """`split` for a scope on its own. None while a price is missing.

    With `bond_funds`, funds of bonds count as bonds, and funds of Treasury bills and the like as cash.
    """
    out = portfolio.overview(portfolio.work_out(trades(scope)))
    if not out["complete"]:
        return None
    holdings = out["holdings"]
    if bond_funds:
        holdings = [h | {"group": fund_kind(h["name"])} if h["group"] == "fund" else h for h in holdings]
    return split(holdings, own.saved(within(scope)))


# What a fund holds, by its name. One that bets on a fall, or with borrowed money, moves unlike what it is named after.
BETS = re.compile(r"ultrashort|ultrapro|\b(?:bull|bear|inverse|short (?:\d|high))\b|\d(?:\.\d+)?x\b", re.IGNORECASE)
NEAR_CASH = re.compile(r"\bt-?bills?\b|\bmoney market\b|\bultra[- ]short\b|\b0-[13] (?:month|year)\b", re.IGNORECASE)
BONDS = re.compile(
    r"\bi?bonds?\b|\btreasur(?:y|ies)\b|\bfixed[- ]income\b|\bmuni(?:cipals?)?\b|\baggregate\b", re.IGNORECASE
)


def fund_kind(name: str) -> str:
    if BETS.search(name):
        return "fund"
    return "cash" if NEAR_CASH.search(name) else "bond" if BONDS.search(name) else "fund"


def view(scope: str = "all", against: str = "sp500", real: bool = False) -> dict:
    ids, accounts = within(scope), saved()
    out = portfolio.view(trades(scope), against, real)
    entered = [t for t in portfolio.saved() if t["account"] in ids]
    shown = [a for a in accounts if a["id"] in ids]
    things = own.saved(ids)
    typed = sum(x["value"] for x in things)
    shares = out["total"]["value"] if out["total"] else None if entered or out["holdings"] else 0.0
    return out | {
        "own": things,
        # Kept out of `total`, which a fund is compared with. None while a price is missing.
        "together": None if shares is None else shares + typed,
        "split": [] if shares is None else split(out["holdings"], things),
        "large": [] if shares is None else large(out["holdings"], things),
        "trades": entered[::-1],  # as the user typed them in
        "moves": [m for m in portfolio.moves() if {m["source"], m["target"]} & ids][::-1],
        "accounts": accounts,
        "scope": scope,
        "parts": _summary(shown, out["inflation"] is not None) if len(shown) > 1 else [],
    }


def holding(symbol: str, scope: str) -> list[dict]:
    """The accounts in a scope that have traded a stock, with their trades in it, and `every` trade."""
    every, ids = _all_trades(), within(scope)
    out = [{**a, "every": [t for t in every if t["account"] == a["id"]]} for a in saved()]
    out = [{**a, "trades": [t for t in a["every"] if t["symbol"] == symbol]} for a in out]
    return [a for a in out if a["trades"] and a["id"] in ids]
