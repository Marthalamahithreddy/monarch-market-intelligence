"""What someone is saving for, and how the same plan would have ended from every month since 1926.

It is not a forecast. Each month of the past is taken as a possible start, and the plan is lived through from there,
with the market and the rising prices of those years. Every result is in today's money.
"""

import math
from contextlib import closing
from datetime import date, datetime

import numpy as np

from . import accounts, inflation, market, past
from .portfolio import BadTrade, connect

MOST = 10
LONGEST = 40 * 12  # months. Beyond that the past holds too few separate stretches
LARGEST = 1e9
SAFE = 80  # percent of past starts from which a plan counts as fairly safe, and as ahead
EVEN = 50  # and as on track
POINTS = 60  # on the chart, about
TYPED_IN = ("name", "amount", "until", "monthly", "stocks", "counts", "saved", "fee", "tax", "bonds")
DEAREST, TAXED = 5, 60  # percent: the largest yearly fee, and the largest tax
# When `saved` was typed in, and where the plan began: the day, whose money `amount` is in, and what there was.
FIELDS = ("id", *TYPED_IN, "noted", "began", "first")
PLAN = ("until", "monthly", "stocks", "bonds", "counts", "fee")  # with the amount. Changing one starts the check afresh
TYPED = "typed"  # `counts` is this, "all", or the number of an account


def _today() -> date:
    return datetime.now(market.NY).date()


def _count(day: str) -> int:
    """Of a month, as in 2026-12, or the month of a day."""
    return int(day[:4]) * 12 + int(day[5:7]) - 1


def _month(count: int) -> str:
    return f"{count // 12}-{count % 12 + 1:02d}"


# --- What the user typed in -------------------------------------------------------------------------


def saved() -> list[dict]:
    """The soonest first."""
    with closing(connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM goals ORDER BY until, id").fetchall()
    return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def check_costs(fee: float, tax: float) -> None:
    if not 0 <= fee <= DEAREST:
        raise BadTrade(f"The yearly fee must be between 0 and {DEAREST} percent.")
    if not 0 <= tax <= TAXED:
        raise BadTrade(f"The tax must be between 0 and {TAXED} percent.")


def check_parts(stocks: float, bonds: float) -> None:
    if not 0 <= stocks <= 100:
        raise BadTrade("The part in stocks must be between 0 and 100 percent.")
    if not 0 <= bonds <= 100:
        raise BadTrade("The part in bonds must be between 0 and 100 percent.")
    if stocks + bonds > 100 + 1e-9:
        raise BadTrade("Stocks and bonds together cannot be more than 100 percent.")


def _tidy(new: dict) -> dict:
    new = {"fee": 0.0, "tax": 0.0, "bonds": 0.0} | new
    check_costs(new["fee"], new["tax"])
    name = " ".join(new["name"].split())
    if not name:
        raise BadTrade("Give the goal a name.")
    if not (math.isfinite(new["amount"]) and 0 < new["amount"] <= LARGEST):
        raise BadTrade("The amount must be more than zero.")
    if not all(math.isfinite(new[k]) and 0 <= new[k] <= LARGEST for k in ("monthly", "saved")):
        raise BadTrade("What you have and what you add must be zero or more.")
    check_parts(new["stocks"], new["bonds"])
    away = _count(new["until"]) - _count(f"{_today()}")
    if not 1 <= away <= LONGEST:
        raise BadTrade(f"Choose a month from next month to {LONGEST // 12} years from now.")
    if new["counts"] not in {TYPED, "all", *(str(a["id"]) for a in accounts.saved())}:
        raise BadTrade("That account no longer exists.")
    return {**new, "name": name, "saved": new["saved"] if new["counts"] == TYPED else 0.0}


def add(new: dict) -> int:
    new = _tidy(new)
    if len(saved()) >= MOST:
        raise BadTrade(f"MMI holds up to {MOST} goals.")
    new["noted"] = _today().isoformat()
    with closing(connect()) as con, con:
        return con.execute(
            f"INSERT INTO goals ({', '.join(new)}) VALUES ({', '.join(f':{k}' for k in new)})", new
        ).lastrowid


def change(goal: int, new: dict) -> bool:
    """A new name, or a newer figure for what there is, keeps the starting point. A new plan gets a new one."""
    new = _tidy(new)
    old = next((g for g in saved() if g["id"] == goal), None)
    if old is None:
        return False
    if all(new[k] == old[k] for k in PLAN) and abs(new["amount"] - _in_todays_money(old)) < 1:
        new["amount"] = old["amount"]  # which was in the money of the day it began
    else:
        new |= {"began": None, "first": None}
    new["noted"] = _today().isoformat()
    sets = ", ".join(f"{k}=:{k}" for k in new)
    with closing(connect()) as con, con:
        return con.execute(f"UPDATE goals SET {sets} WHERE id=:id", {**new, "id": goal}).rowcount > 0


def _begin(goal: dict, have: float) -> None:
    """The check compares with this day. It is kept as soon as it is known what there was."""
    today = _today().isoformat()
    goal |= {"began": today, "first": have, "noted": goal["noted"] or today}
    with closing(connect()) as con, con:
        con.execute("UPDATE goals SET began=:began, first=:first, noted=:noted WHERE id=:id AND began IS NULL", goal)


def delete(goal: int) -> bool:
    with closing(connect()) as con, con:
        return con.execute("DELETE FROM goals WHERE id=?", (goal,)).rowcount > 0


def _risen(since: str | None) -> float:
    """How many of today's dollars one dollar of an earlier day equals."""
    if since is None or since == _today().isoformat():
        return 1.0
    return inflation.into_money_of(_today())[0](date.fromisoformat(since))


def _in_todays_money(goal: dict) -> float:
    return goal["amount"] * _risen(goal["began"])


# --- Living through the past ------------------------------------------------------------------------


class Plans:
    """One way of dividing money between stocks, bonds and cash, put back in line every month."""

    def __init__(self, stocks: float, known: past.Past | None = None, fee: float = 0.0, bonds: float = 0.0):
        """`stocks` and `bonds` are percent, and the rest is cash.

        `fee` is the percent that funds take out of the money each year, whatever the market does.
        """
        known = known or past.past()
        part, held, kept = stocks / 100, bonds / 100, (1 - fee / 100) ** (1 / 12)
        made = part * known.stocks + (1 - part) * known.cash
        if held:
            known = known.with_bonds()
            made = part * known.stocks + held * known.bonds + max(0.0, 1 - part - held) * known.cash
        self.grown = np.r_[1.0, np.cumprod((1 + made) * kept)]
        self.bought = np.r_[0.0, np.cumsum(1 / self.grown)]  # units that $1 a month buys
        self.prices = known.prices

    def of(self, months: int, starts: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        """What $1 now, and $1 at the start of every month, came to from each start, in the money of that start.

        The monthly dollars stay the same, so rising prices make each one worth a little less than the last.
        """
        s = np.arange(len(self.grown) - months if starts is None else starts)
        worth = self.grown[s + months] * self.prices[s] / self.prices[s + months]
        return worth / self.grown[s], worth * (self.bought[s + months] - self.bought[s])

    def shrunk(self, months: int, starts: int | None = None) -> np.ndarray:
        """What a dollar put in is worth at the end, in the money of the start."""
        s = np.arange(len(self.grown) - months if starts is None else starts)
        return self.prices[s] / self.prices[s + months]

    def after_tax(self, months: int, have: float, monthly: float, tax: float, starts: int | None = None) -> np.ndarray:
        """What is left when everything is sold and the gain is taxed. Tax does not care that prices rose."""
        once, each = self.of(months, starts)
        ends = have * once + monthly * each
        put_in = (have + monthly * months) * self.shrunk(months, starts)
        return ends - tax / 100 * np.maximum(0.0, ends - put_in)


def _reached(ends: np.ndarray, amount: float) -> float:
    return 100 * float(np.mean(ends >= amount * (1 - 1e-9)))


def _enough(plans: Plans, months: int, amount: float, have: float, tax: float) -> float:
    """The least to add each month to reach the amount from `SAFE` percent of the starts, in whole dollars.

    What is left is the smaller of the money itself and the money less tax, so both must reach the amount.
    """
    (once, each), shrunk, part = plans.of(months), plans.shrunk(months), tax / 100
    untaxed = (amount - have * once) / each
    taxed = (amount - have * ((1 - part) * once + part * shrunk)) / ((1 - part) * each + part * months * shrunk)
    need = np.sort(np.maximum(0.0, np.maximum(untaxed, taxed)))
    return float(math.ceil(round(need[math.ceil(len(need) * SAFE / 100) - 1], 6)))


def outcome(
    amount: float,
    months: int,
    monthly: float,
    have: float,
    stocks: float,
    fee: float = 0.0,
    tax: float = 0.0,
    bonds: float = 0.0,
) -> dict:
    plans = Plans(stocks, fee=fee, bonds=bonds)
    ends = plans.after_tax(months, have, monthly, tax)
    reached = _reached(ends, amount)

    later = None
    if reached < SAFE:
        for n in range(months + 1, LONGEST + 1):
            if _reached(plans.after_tax(n, have, monthly, tax), amount) >= SAFE:
                later = n
                break

    step = max(1, round(months / POINTS))
    curve = []
    for n in sorted({*range(0, months, step), months}):
        poor, middle, good = np.percentile(plans.after_tax(n, have, monthly, tax, len(ends)), [10, 50, 90])
        curve.append({"month": n, "poor": float(poor), "middle": float(middle), "good": float(good)})
    return {
        "reached": reached,
        "worst": float(ends.min()),
        "poor": curve[-1]["poor"],
        "middle": curve[-1]["middle"],
        "good": curve[-1]["good"],
        "put_in": have + monthly * months,
        "starts": len(ends),
        "separate": (len(plans.grown) - 1) // months,
        "monthly": _enough(plans, months, amount, have, tax),
        "later": later,
        "count_on": float(np.sort(ends)[len(ends) - math.ceil(len(ends) * SAFE / 100)]),
        "curve": curve,
    }


def expected(goal: dict, today: date) -> float | None:
    """What the plan would have come to by now after a middling stretch of the past. None in its first month.

    A figure that was typed in is compared with the month it was typed in, because it has not moved since.
    """
    until = goal["noted"] if goal["counts"] == TYPED else today.isoformat()
    months = _count(until) - _count(goal["began"])
    if months < 1:
        return None
    # Before tax, like what there is now.
    once, each = Plans(goal["stocks"], fee=goal["fee"], bonds=goal["bonds"]).of(months)
    return float(np.median(goal["first"] * once + goal["monthly"] * each)) * _risen(goal["began"])


def standing(have: float, amount: float, months: int, reached: float | None) -> str:
    """In a word, from how many past starts the plan gets there from here."""
    if have >= amount:
        return "there"
    if months < 1:
        return "over"
    return "ahead" if reached >= SAFE else "even" if reached >= EVEN else "behind"


# --- The page ---------------------------------------------------------------------------------------


def _source(scope: str, name: str) -> dict:
    """A home is left out, because it is not savings."""
    split = accounts.whole(scope, bond_funds=True)
    parts = None if split is None else {x["group"]: x["value"] for x in split if x["group"] != "property"}
    value = None if parts is None else sum(parts.values())
    out = {"counts": scope, "name": name, "value": value, "stocks": None, "bonds": None}
    if value:
        cash, bonds = (100 * parts.get(k, 0.0) / value for k in ("cash", "bond"))
        out |= {"stocks": 100 - cash - bonds, "bonds": bonds}
    return out


def _sources() -> list[dict]:
    """What a goal can count: everything, or one account."""
    known = accounts.saved()
    return [
        _source("all", "Everything you own"),
        *(_source(str(a["id"]), a["name"]) for a in known if len(known) > 1),
    ]


def _values(goals: list[dict]) -> dict[str, float | None]:
    """What there is for each choice of what counts, looked up only where a goal needs it."""
    known = {str(a["id"]) for a in accounts.saved()}
    # An account that is gone was empty, so what is left is everything.
    return {c: _source(c if c in known else "all", "")["value"] for c in {g["counts"] for g in goals} - {TYPED}}


def _one(goal: dict, have: float | None) -> dict:
    """A goal with its outcome from here, and how it stands."""
    today = _today()
    months = _count(goal["until"]) - _count(today.isoformat())
    if have is not None and goal["began"] is None:
        _begin(goal, have)
    amount = _in_todays_money(goal)
    out = {**goal, "amount": amount, "set": goal["amount"], "have": have, "months": months}
    out |= {"result": None, "standing": None, "expected": None}
    if have is None:
        return out
    if months >= 1:
        out["result"] = r = outcome(
            amount, months, goal["monthly"], have, goal["stocks"], goal["fee"], goal["tax"], goal["bonds"]
        )
        out["expected"] = expected(goal, today)
        now = _count(today.isoformat())
        r["curve"] = [{**p, "month": _month(now + p["month"])} for p in r["curve"]]
        r["later"] = r["later"] and _month(now + r["later"])
    out["standing"] = standing(have, amount, months, out["result"] and out["result"]["reached"])
    return out


def check() -> list[dict]:
    """How each goal stands, for other pages. Without a goal nothing is looked up, and no source is asked."""
    goals = saved()
    values = _values(goals)
    found = [_one(g, g["saved"] if g["counts"] == TYPED else values[g["counts"]]) for g in goals]
    for g in found:
        if g["result"]:
            g["result"] = {k: v for k, v in g["result"].items() if k != "curve"}
    return found


def view() -> dict:
    sources = _sources()
    values = {s["counts"]: s["value"] for s in sources}
    known = past.past().months
    goals = [_one(g, g["saved"] if g["counts"] == TYPED else values.get(g["counts"], values["all"])) for g in saved()]
    linked = [g["counts"] for g in goals if g["counts"] != TYPED]
    return {
        "goals": goals,
        "sources": sources,
        "twice": len(linked) > len(set(linked)) or ("all" in linked and len(linked) > 1),
        "safe": SAFE,
        "first": known[0],
        "last": known[-1],
    }
