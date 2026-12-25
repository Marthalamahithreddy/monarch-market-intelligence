"""The same amount put into one thing every week or month, typed in once.

MMI works out each purchase from the real closing price of its day. Nothing is saved until the user agrees, because
only their broker knows what was really bought. A plan that still runs is kept, so that MMI can ask when the next
purchases are due.
"""

import calendar
import logging
import math
from collections.abc import Iterator
from contextlib import closing
from datetime import date, datetime, timedelta

import pandas as pd

from . import accounts, backup, market, portfolio
from .financials import split_factor
from .portfolio import BadTrade, connect

log = logging.getLogger(__name__)
MOST = 30  # plans
SMALLEST, LARGEST = 1, 1e7  # dollars
STEPS = {"week": 7, "fortnight": 14, "month": None}  # days
CLOSED = 7  # days. No holiday lasts as long: the longest break since 1980 was six, in September 2001
NEAR = 4  # days between a purchase and the one a broker lists, which can carry the day the money moved
ALIKE = 0.05  # part of the amount, for a price other than the closing one, or a broker that rounds the shares
FIELDS = ("id", "symbol", "account", "amount", "every", "since", "done")


def _now() -> datetime:
    return datetime.now(market.NY)


def _tidy(plan: dict) -> dict:
    """The plan in a standard form, or BadTrade."""
    checked = portfolio.tidy({**plan, "day": plan["since"], "side": "buy", "shares": 1, "price": 1, "fee": 0})
    amount, until = float(plan["amount"]), plan.get("until")
    if not (math.isfinite(amount) and SMALLEST <= amount <= LARGEST):
        raise BadTrade(f"The amount must be from ${SMALLEST} to ${LARGEST:,.0f}.")
    if plan["every"] not in STEPS:
        raise BadTrade("Choose every week, every two weeks or every month.")
    if until and until < plan["since"]:
        raise BadTrade("The last purchase cannot come before the first one.")
    known = portfolio.names()
    account = next(iter(known)) if plan.get("account") is None else plan["account"]
    if account not in known:
        raise BadTrade("That account no longer exists.")
    return {"symbol": checked["symbol"], "account": account, "amount": amount, "every": plan["every"]} | {
        "since": plan["since"],
        "until": until,
    }


def _planned(since: date, every: str) -> Iterator[date]:
    """The days the money is meant to go in. A month without a 31st uses its last day."""
    n = 0
    while True:
        if step := STEPS[every]:
            yield since + timedelta(days=n * step)
        else:
            month = since.year * 12 + since.month - 1 + n
            year, month = month // 12, month % 12 + 1
            yield date(year, month, min(since.day, calendar.monthrange(year, month)[1]))
        n += 1


def _last_day(symbol: str) -> date:
    """The latest day whose closing price is final."""
    now = _now()
    return now.date() - timedelta(days=1) if portfolio.kind(symbol) == "crypto" else market.last_session(now)


def _purchases(plan: dict) -> tuple[list[dict], date | None]:
    """What the plan bought so far, in the shares of each day, and the first day with a price if that came later.

    A planned day without trading counts for the next one with it, as brokers do.
    """
    symbol, since = plan["symbol"], plan["since"]
    history = portfolio._history(symbol, since)
    last = pd.Timestamp(_last_day(symbol))
    close = history["close"].dropna()
    close = close[close.index <= last]
    out, late = [], None
    for planned in _planned(since, plan["every"]):
        at = close.index.searchsorted(pd.Timestamp(planned))
        if at == len(close) or (plan.get("until") and planned > plan["until"]):
            break
        day = close.index[at].date()
        if (day - planned).days >= CLOSED:
            late = close.index[0].date() if at == 0 else late
            continue
        price = float(close.iloc[at]) * split_factor(history["splits"], day)
        if not price > 0:
            continue
        shares = round(plan["amount"] / price, 8 if portfolio.kind(symbol) == "crypto" else 6)
        if shares <= 0:
            raise BadTrade(f"One share of {portfolio.called(symbol)} costs far more than ${plan['amount']:,.2f}.")
        out.append(
            {"symbol": symbol, "day": day.isoformat(), "side": "buy", "shares": shares, "price": round(price, 6)}
            | {"fee": 0.0, "planned": planned.isoformat()}
        )
    return out, late


def _compare(plan: dict, found: list[dict]) -> list[dict]:
    """Marks the purchases that are saved already, whether typed in, from a file or from this plan."""
    mine = [
        t
        for t in portfolio.saved()
        if (t["symbol"], t["account"], t["side"]) == (plan["symbol"], plan["account"], "buy") and not t["source"]
    ]
    cost = lambda t: t["shares"] * t["price"]  # noqa: E731
    away = lambda a, b: abs((date.fromisoformat(a["day"]) - date.fromisoformat(b["day"])).days)  # noqa: E731
    pairs = [
        (away(new, old), n, i)
        for n, new in enumerate(found)
        for i, old in enumerate(mine)
        if away(new, old) <= NEAR and abs(cost(new) - cost(old)) <= ALIKE * plan["amount"]
    ]
    twins, used = {}, set()
    for _, n, i in sorted(pairs):  # the closest in time first, so that each saved one counts once
        if n not in twins and i not in used:
            twins[n] = mine[i]
            used.add(i)
    out = []
    for n, new in enumerate(found):
        twin, why = twins.get(n), None
        kind = "new" if twin is None else "same" if portfolio._exact(twin) == portfolio._exact(new) else "near"
        if kind == "near":
            why = f"You saved one much like it: {portfolio._plain(twin['day'])}, ${cost(twin):,.2f}."
        out.append({**new, "line": n + 1, "kind": kind, "add": kind == "new", "why": why})
    return out


def look(plan: dict) -> dict:
    """Every purchase of a plan until today, and which of them to add. Nothing is saved."""
    plan = _tidy(plan)
    found, late = _purchases(plan)
    called, problems = portfolio.called(plan["symbol"]), []
    if late:
        problems.append(f"{called} has no prices before {portfolio._plain(late)}, so earlier purchases are left out.")
    return {"trades": _compare(plan, found), "problems": problems}


def add(plan: dict, days: list[date]) -> None:
    """Save the purchases of these days. Without a last day the plan is kept, and the next ones are asked about."""
    plan = _tidy(plan)
    found, _ = _purchases(plan)
    chosen = {d.isoformat() for d in days}
    if chosen - {t["day"] for t in found}:
        raise BadTrade("These purchases have changed. Look at them again.")
    goes_on = plan["until"] is None
    same = [p for p in saved() if all(p[k] == plan[k] for k in ("symbol", "account", "amount", "every"))]
    if goes_on and not same and len(saved()) >= MOST:
        raise BadTrade(f"MMI remembers up to {MOST} regular purchases.")
    if not chosen and not goes_on:
        raise BadTrade("Tick at least one purchase.")
    backup.before("adding regular purchases")
    if chosen:
        portfolio.add([_trade(t) for t in found if t["day"] in chosen], plan["account"])
    if goes_on:
        done = found[-1]["planned"] if found else ""
        row = (plan["symbol"], plan["account"], plan["amount"], plan["every"], f"{plan['since']}", done)
        with closing(connect()) as con, con:
            con.executemany("DELETE FROM regular WHERE id=?", [(p["id"],) for p in same])
            con.execute("INSERT INTO regular (symbol, account, amount, every, since, done) VALUES (?,?,?,?,?,?)", row)


def _trade(found: dict) -> dict:
    return {k: found[k] for k in portfolio.FIELDS}


# --- Plans that still run ---------------------------------------------------------------------------


def saved() -> list[dict]:
    with closing(connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM regular ORDER BY symbol, id").fetchall()
    return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def _due(plan: dict) -> list[dict]:
    """The purchases since the last answer, with a mark on those that are saved already."""
    whole = {**plan, "since": date.fromisoformat(plan["since"])}
    return _compare(plan, [t for t in _purchases(whole)[0] if t["planned"] > plan["done"]])


def view(scope: str = "all") -> list[dict]:
    """Every plan that still runs, with the purchases that are due and not saved."""
    ids, today, out = accounts.within(scope), _now().date(), []
    for plan in (p for p in saved() if p["account"] in ids):
        try:
            due = [t for t in _due(plan) if t["add"]]
        except Exception:
            log.warning("The regular purchases of %s could not be checked", plan["symbol"], exc_info=True)
            due = []
        coming = next(d for d in _planned(date.fromisoformat(plan["since"]), plan["every"]) if d > today)
        out.append({**plan, "due": due, "next": coming.isoformat()})
    return out


def answer(number: int, until: date, bought: bool) -> bool:
    """Add what was due up to a day, or leave it out. Either way it is not asked about again."""
    plan = next((p for p in saved() if p["id"] == number), None)
    if plan is None:
        return False
    due = [t for t in _due(plan) if t["day"] <= until.isoformat()]
    if not due:
        return True
    new = [_trade(t) for t in due if t["add"]]
    if bought and new:
        backup.before("adding regular purchases")
        portfolio.add(new, plan["account"])
    with closing(connect()) as con, con:
        con.execute("UPDATE regular SET done=? WHERE id=?", (due[-1]["planned"], number))
    return True


def stop(number: int) -> bool:
    """Forget the plan. The purchases stay."""
    with closing(connect()) as con, con:
        return con.execute("DELETE FROM regular WHERE id=?", (number,)).rowcount > 0
