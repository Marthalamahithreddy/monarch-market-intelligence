"""The same amount put into one thing every week or month, or each dividend put back into its stock, typed in once.

MMI works out each purchase from the real closing price of its day. Nothing is saved until the user agrees, because
only their broker knows what was really bought. A plan that still runs is kept, so that MMI can ask when the next
purchases are due.
"""

import calendar
import logging
import math
from bisect import bisect_left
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
DIVIDEND = "dividend"  # instead of one of the steps: each time the stock pays
CLOSED = 7  # days. No holiday lasts as long: the longest break since 1980 was six, in September 2001
NEAR = 4  # days between a purchase and the one a broker lists, which can carry the day the money moved
ALIKE = 0.05  # part of the amount, for a price other than the closing one, or a broker that rounds the shares
PAID = {True: 4, False: 20}  # days from the ex-dividend day to the payment, for a fund and for a company
PAID_BY = timedelta(days=60)  # no later than this
FITS = 0.05  # part by which MMI's sum of reinvested shares may differ from the broker's and still be made to agree
FIELDS = ("id", "symbol", "account", "amount", "every", "since", "done")


def _now() -> datetime:
    return datetime.now(market.NY)


def _tidy(plan: dict) -> dict:
    """The plan in a standard form, or BadTrade."""
    checked = portfolio.tidy({**plan, "day": plan["since"], "side": "buy", "shares": 1, "price": 1, "fee": 0})
    reinvests = plan["every"] == DIVIDEND
    amount, until = 0.0 if reinvests else float(plan["amount"]), plan.get("until")
    if not reinvests and not (math.isfinite(amount) and SMALLEST <= amount <= LARGEST):
        raise BadTrade(f"The amount must be from ${SMALLEST} to ${LARGEST:,.0f}.")
    if not reinvests and plan["every"] not in STEPS:
        raise BadTrade("Choose every week, every two weeks or every month.")
    if reinvests and portfolio.kind(checked["symbol"]) != "share":
        raise BadTrade(f"{portfolio.called(checked['symbol'])} pays no dividends.")
    if until and until < plan["since"]:
        raise BadTrade("The last purchase cannot come before the first one.")
    known = portfolio.names()
    account = next(iter(known)) if plan.get("account") is None else plan["account"]
    if account not in known:
        raise BadTrade("That account no longer exists.")
    return {"symbol": checked["symbol"], "account": account, "amount": amount, "every": plan["every"]} | {
        "since": plan["since"],
        "until": until,
        "fit": plan.get("fit"),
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
    away = lambda a, b: abs((date.fromisoformat(a["day"]) - date.fromisoformat(b["day"])).days)  # noqa: E731
    pairs = [
        (away(new, old), n, i)
        for n, new in enumerate(found)
        for i, old in enumerate(mine)
        if away(new, old) <= NEAR and abs(_cost(new) - _cost(old)) <= ALIKE * plan["amount"]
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
            why = _much_like(twin)
        out.append({**new, "line": n + 1, "kind": kind, "add": kind == "new", "why": why})
    return out


# --- Dividends put back into the stock ----------------------------------------------------------------


def _days_to_pay(symbol: str) -> int:
    """From the ex-dividend day to the payment. Yahoo has both for the latest dividend only.

    The gap hardly changes. Next to the real days of nine stocks and funds over ten years, the shares bought were
    within 2%.
    """
    try:
        found = market.profile(symbol)
    except Exception:
        log.warning("No payment day for %s", symbol, exc_info=True)
        return PAID[False]
    days = found.get("days_to_pay")
    return PAID[bool(found.get("fund"))] if days is None else days


def _last_time_without(mine: list[dict], after: list[float]) -> str:
    """The day the shares held now began to come in, after any time with none."""
    start = 0
    for i, left in enumerate(after[:-1], 1):
        if left <= 0:
            start = i
    return mine[start]["day"]


class Reinvested:
    """What the dividends of one stock in one account would have bought."""

    def __init__(self, symbol: str, account: int):
        self.symbol, called = symbol, portfolio.called(symbol)
        mine = [t for t in accounts._all_trades() if (t["account"], t["symbol"]) == (account, symbol)]
        if not mine:
            raise BadTrade(f"You have no trades in {called} in that account. Add its purchases first.")
        history = portfolio._history(symbol, date.fromisoformat(mine[0]["day"]))
        self.splits = history["splits"]
        today = [portfolio.in_todays_shares(t, self.splits) for t in mine]
        after = portfolio.running(today)
        if after[-1] <= 0:
            raise BadTrade(f"You own no {called} in that account now.")
        self.began = _last_time_without(mine, after)
        self.days, self.after = [t["day"] for t in mine], after
        self.bought = [t for t in mine if t["side"] == "buy" and not t["source"]]
        close = history["close"].dropna()
        self.close = close[close.index <= pd.Timestamp(_last_day(symbol))]
        self.paid = [(d.date(), float(each)) for d, each in history["dividends"].items() if each > 0]
        self.wait = timedelta(days=_days_to_pay(symbol)) if self.paid else timedelta(0)

    def _held(self, day: str) -> float:
        """The saved shares that a dividend with this ex-dividend day goes to."""
        at = bisect_left(self.days, day)
        return self.after[at - 1] if at else 0.0

    def rows(self, since: str, until: str | None = None, answered: str = "") -> list[dict]:
        """A purchase for each payment, with a mark on those saved already. Each one earns the dividends after it."""
        out, new, left = [], [], list(self.bought)
        for i, (ex, each) in enumerate(self.paid):
            paid = ex + self.wait
            if ex.isoformat() <= self.began or paid.isoformat() < since or paid.isoformat() <= answered:
                continue
            at = self.close.index.searchsorted(pd.Timestamp(paid))
            if at == len(self.close) or (until and paid.isoformat() > until):
                break
            held = self._held(ex.isoformat())
            if held <= portfolio.DUST:
                continue
            day = self.close.index[at].date()
            cash = each * (held + sum(n for bought, n in new if bought < ex))
            factor = split_factor(self.splits, day)
            price = float(self.close.iloc[at]) * factor
            shares = round(cash / price, 6) if price > 0 else 0
            if shares <= 0:
                continue
            end = min([ex + PAID_BY, *(d for d, _ in self.paid[i + 1 : i + 2])])
            twin = self._twin(left, cash, day, ex, end)
            row = {"symbol": self.symbol, "day": day.isoformat(), "side": "buy", "shares": shares, "fee": 0.0}
            row |= {"price": round(cash / shares, 6), "planned": paid.isoformat(), "line": len(out) + 1}
            row |= {"kind": "new", "add": True, "why": None}
            if twin:
                left.remove(twin)
                same = portfolio._exact(twin) == portfolio._exact(row)
                why = None if same else _much_like(twin)
                row |= {"kind": "same" if same else "near", "add": False, "why": why}
            else:
                new.append((day, shares * factor))
            out.append(row)
        return out

    @staticmethod
    def _twin(left: list[dict], cash: float, day: date, ex: date, end: date) -> dict | None:
        """The saved purchase made with this dividend. No other one is as near and as large."""
        alike = [
            t
            for t in left
            if ex <= date.fromisoformat(t["day"]) < end and abs(_cost(t) - cash) <= max(ALIKE * cash, 0.02)
        ]
        return min(alike, key=lambda t: abs(date.fromisoformat(t["day"]) - day), default=None)

    def total(self, rows: list[dict]) -> float:
        """The shares still to add, in today's shares."""
        return sum(t["shares"] * split_factor(self.splits, date.fromisoformat(t["day"])) for t in rows if t["add"])

    def fitted(self, rows: list[dict], shares: float) -> list[dict]:
        """The same dividends at slightly other prices, so that they add up to what the broker shows."""
        total = self.total(rows)
        if not total or abs(shares / total - 1) > FITS:
            return rows
        out = []
        for t in rows:
            n = round(t["shares"] * shares / total, 6)
            out.append({**t, "shares": n, "price": round(_cost(t) / n, 6)} if t["add"] and n > 0 else t)
        return out


def _cost(trade: dict) -> float:
    return trade["shares"] * trade["price"]


def _much_like(twin: dict) -> str:
    return f"You saved one much like it: {portfolio._plain(twin['day'])}, ${_cost(twin):,.2f}."


def _found(plan: dict, answered: str = "") -> tuple[list[dict], list[str]]:
    """Every purchase of a tidy plan after the ones answered, marked if it is saved, and what the user should know."""
    called, since = portfolio.called(plan["symbol"]), f"{plan['since']}"
    if plan["every"] != DIVIDEND:
        found, late = _purchases({**plan, "since": date.fromisoformat(since)})
        early = late and f"{called} has no prices before {portfolio._plain(late)}, so earlier purchases are left out."
        return _compare(plan, [t for t in found if t["planned"] > answered]), [early] if early else []
    of = Reinvested(plan["symbol"], plan["account"])
    rows = of.rows(since, plan.get("until") and f"{plan['until']}", answered)
    if plan.get("fit"):
        rows = of.fitted(rows, plan["fit"])
    problems = []
    if not of.paid:
        problems.append(f"{called} paid no dividends since you first bought it.")
    elif since < of.began and of.began != of.days[0]:
        problems.append(f"You had no {called} just before {portfolio._plain(of.began)}, so earlier ones are left out.")
    return rows, problems


def look(plan: dict) -> dict:
    """Every purchase of a plan until today, and which of them to add. Nothing is saved."""
    trades, problems = _found(_tidy(plan))
    return {"trades": trades, "problems": problems}


def add(plan: dict, days: list[date]) -> None:
    """Save the purchases of these days. Without a last day the plan is kept, and the next ones are asked about."""
    plan = _tidy(plan)
    found, _ = _found(plan)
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
    return _found(plan, plan["done"])[0]


def view(scope: str = "all") -> list[dict]:
    """Every plan that still runs, with the purchases that are due and not saved."""
    ids, today, out = accounts.within(scope), _now().date(), []
    for plan in (p for p in saved() if p["account"] in ids):
        try:
            due = [t for t in _due(plan) if t["add"]]
        except Exception:
            log.warning("The regular purchases of %s could not be checked", plan["symbol"], exc_info=True)
            due = []
        coming = None  # only the company knows when it pays next
        if plan["every"] != DIVIDEND:
            coming = next(d for d in _planned(date.fromisoformat(plan["since"]), plan["every"]) if d > today)
        out.append({**plan, "due": due, "next": coming and coming.isoformat()})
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
