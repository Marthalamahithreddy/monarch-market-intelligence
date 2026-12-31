"""What someone is saving for, and how the same plan would have ended from every month since 1926.

It is not a forecast. Each month of the past is taken as a possible start, and the plan is lived through from there,
with the market and the rising prices of those years. Every result is in today's money.

What is added each month can rise once a year, and there can be single sums, such as an inheritance or a car. A start
from which there was not enough money for one of them does not count as having got there.
"""

import json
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
TYPED_IN = ("name", "amount", "until", "monthly", "stocks", "counts", "saved", "fee", "tax", "bonds", "rise", "sums")
DEAREST, TAXED, STEEPEST = 5, 60, 20  # percent: the largest yearly fee, tax and yearly rise of what is added
MOST_SUMS = 10
# When `saved` was typed in, and where the plan began: the day, whose money `amount` is in, and what there was.
FIELDS = ("id", *TYPED_IN, "noted", "began", "first")
# Changing one of these starts the check afresh, and so does another amount, monthly payment or single sum.
PLAN = ("until", "stocks", "bonds", "counts", "fee", "rise")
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
    found = [dict(zip(FIELDS, r, strict=True)) for r in rows]
    return [g | {"sums": json.loads(g["sums"])} for g in found]


def _write(goal: dict) -> dict:
    return goal | {"sums": json.dumps(goal["sums"])}


def tidy_sums(sums: list[dict], months: int) -> list[dict]:
    """Single sums by their month: more than zero comes in, and less than zero is taken out, in today's money."""
    if len(sums) > MOST_SUMS:
        raise BadTrade(f"A plan holds up to {MOST_SUMS} one-time sums.")
    now = _count(f"{_today()}")
    for x in sums:
        if not (math.isfinite(x["amount"]) and 0 < abs(x["amount"]) <= LARGEST):
            raise BadTrade("A one-time sum must be more than zero.")
        if not 1 <= _count(x["month"]) - now <= months:
            raise BadTrade(
                "The month of a one-time sum must be after this one, and no later than the plan's last month."
            )
    kept = [{"month": x["month"], "amount": x["amount"], "name": " ".join(x["name"].split())} for x in sums]
    return sorted(kept, key=lambda x: (x["month"], x["amount"], x["name"]))


def by_month(sums: list[dict], since: str, risen: float = 1.0) -> dict[int, float]:
    """What comes in or goes out so many months after a day. One in the same month pays for the other."""
    found: dict[int, float] = {}
    for x in sums:
        month = _count(x["month"]) - _count(since)
        found[month] = found.get(month, 0.0) + x["amount"] * risen
    return dict(sorted(found.items()))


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
    new = {"fee": 0.0, "tax": 0.0, "bonds": 0.0, "rise": 0.0, "sums": []} | new
    check_costs(new["fee"], new["tax"])
    name = " ".join(new["name"].split())
    if not name:
        raise BadTrade("Give the goal a name.")
    if not (math.isfinite(new["amount"]) and 0 < new["amount"] <= LARGEST):
        raise BadTrade("The amount must be more than zero.")
    if not all(math.isfinite(new[k]) and 0 <= new[k] <= LARGEST for k in ("monthly", "saved")):
        raise BadTrade("What you have and what you add must be zero or more.")
    check_parts(new["stocks"], new["bonds"])
    if not 0 <= new["rise"] <= STEEPEST:
        raise BadTrade(f"What you add can rise by 0 to {STEEPEST} percent a year.")
    away = _count(new["until"]) - _count(f"{_today()}")
    if not 1 <= away <= LONGEST:
        raise BadTrade(f"Choose a month from next month to {LONGEST // 12} years from now.")
    if new["counts"] not in {TYPED, "all", *(str(a["id"]) for a in accounts.saved())}:
        raise BadTrade("That account no longer exists.")
    new["sums"] = tidy_sums(new["sums"], away)
    return {**new, "name": name, "saved": new["saved"] if new["counts"] == TYPED else 0.0}


def add(new: dict) -> int:
    new = _tidy(new)
    if len(saved()) >= MOST:
        raise BadTrade(f"MMI holds up to {MOST} goals.")
    new["noted"] = _today().isoformat()
    with closing(connect()) as con, con:
        return con.execute(
            f"INSERT INTO goals ({', '.join(new)}) VALUES ({', '.join(f':{k}' for k in new)})", _write(new)
        ).lastrowid


def change(goal: int, new: dict) -> bool:
    """A new name, or a newer figure for what there is, keeps the starting point. A new plan gets a new one."""
    new = _tidy(new)
    old = next((g for g in saved() if g["id"] == goal), None)
    if old is None:
        return False
    past, ahead = _divided(old)
    same = len(new["sums"]) == len(ahead) and all(
        a["month"] == b["month"] and abs(a["amount"] - b["amount"]) < 1
        for a, b in zip(new["sums"], _dearer(ahead, old), strict=False)
    )
    same = same and all(new[k] == old[k] for k in PLAN) and abs(new["monthly"] - _added_now(old)) < 0.01
    if same and abs(new["amount"] - _in_todays_money(old)) < 1:
        # Those were in the money of the day it began.
        named = [b | {"name": a["name"]} for a, b in zip(new["sums"], ahead, strict=True)]
        new |= {"amount": old["amount"], "monthly": old["monthly"], "sums": past + named}
    else:
        new |= {"began": None, "first": None}
    new["noted"] = _today().isoformat()
    sets = ", ".join(f"{k}=:{k}" for k in new)
    with closing(connect()) as con, con:
        return con.execute(f"UPDATE goals SET {sets} WHERE id=:id", {**_write(new), "id": goal}).rowcount > 0


def _begin(goal: dict, have: float) -> None:
    """The check compares with this day. It is kept as soon as it is known what there was."""
    today = _today().isoformat()
    goal |= {"began": today, "first": have, "noted": goal["noted"] or today}
    kept = {k: goal[k] for k in ("began", "first", "noted", "id")}
    with closing(connect()) as con, con:
        con.execute("UPDATE goals SET began=:began, first=:first, noted=:noted WHERE id=:id AND began IS NULL", kept)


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


def _gone_by(goal: dict) -> int:
    """Whole months since the plan began."""
    return _count(f"{_today()}") - _count(goal["began"]) if goal["began"] else 0


def _added_now(goal: dict) -> float:
    """What the plan adds each month by now. It rises after every twelfth month."""
    return goal["monthly"] * (1 + goal["rise"] / 100) ** (_gone_by(goal) // 12)


def _divided(goal: dict) -> tuple[list[dict], list[dict]]:
    """The single sums whose month has come, which are in what there is by now, and those still ahead."""
    now = _count(f"{_today()}")
    past = [x for x in goal["sums"] if _count(x["month"]) <= now]
    return past, goal["sums"][len(past) :]


def _dearer(sums: list[dict], goal: dict) -> list[dict]:
    """The same in today's money."""
    risen = _risen(goal["began"]) if sums else 1.0
    return [x | {"amount": x["amount"] * risen} for x in sums]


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

    def _pieces(self, since: int, until: int, rise: float, into: int) -> list[tuple[int, int, float]]:
        """The months from one to another in stretches with the same payment, and how much larger that is by then.

        `into` is how many months of its first year the plan has behind it. The payment rises after the twelfth.
        """
        if not rise:
            return [(since, until, 1.0)]
        edges = [since, *range(since + 12 - (into + since) % 12, until, 12), until]
        return [(a, b, (1 + rise / 100) ** ((into + a) // 12)) for a, b in zip(edges, edges[1:], strict=False)]

    def _units(self, s: np.ndarray, since: int, until: int, rise: float, into: int) -> np.ndarray:
        """What payments of $1 a month buy between two months of the plan."""
        return sum(
            times * (self.bought[s + b] - self.bought[s + a]) for a, b, times in self._pieces(since, until, rise, into)
        )

    def paid(self, since: int, until: int, rise: float = 0.0, into: int = 0) -> float:
        """The dollars that payments of $1 a month come to."""
        return sum(times * (b - a) for a, b, times in self._pieces(since, until, rise, into))

    def of(
        self, months: int, starts: int | None = None, rise: float = 0.0, into: int = 0
    ) -> tuple[np.ndarray, np.ndarray]:
        """What $1 now, and $1 at the start of every month, came to from each start, in the money of that start.

        The monthly dollars rise only as the plan says, so rising prices make each one worth a little less.
        """
        s = np.arange(len(self.grown) - months if starts is None else starts)
        worth = self.grown[s + months] * self.prices[s] / self.prices[s + months]
        return worth / self.grown[s], worth * self._units(s, 0, months, rise, into)

    def shrunk(self, months: int, starts: int | None = None) -> np.ndarray:
        """What a dollar put in is worth at the end, in the money of the start."""
        s = np.arange(len(self.grown) - months if starts is None else starts)
        return self.prices[s] / self.prices[s + months]

    def walk(
        self,
        months: int,
        have: float,
        monthly: float,
        rise: float = 0.0,
        into: int = 0,
        sums: dict[int, float] | None = None,
        starts: int | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What there was at the end, what had been put in, and whether a sum to take out was more than there was.

        Both amounts are in the money of the start. `sums` are too, by their month: a car costs more dollars later on.
        """
        s = np.arange(len(self.grown) - months if starts is None else starts)
        short = np.zeros(len(s), bool)
        due = [(m, amount) for m, amount in (sums or {}).items() if m <= months]
        if not due:
            once, each = self.of(months, starts, rise, into)
            put_in = (have + monthly * self.paid(0, months, rise, into)) * self.shrunk(months, starts)
            return have * once + monthly * each, put_in, short
        units, put_in, at = have / self.grown[s], np.full(len(s), float(have)), 0
        for m, amount in [*due, (months, 0.0)]:
            units = units + monthly * self._units(s, at, m, rise, into)
            put_in = put_in + monthly * self.paid(at, m, rise, into)
            there = units * self.grown[s + m]
            moved = amount * self.prices[s + m] / self.prices[s]
            missing = there + moved < -1e-9 * abs(moved)
            short |= missing
            moved = np.where(missing, -there, moved)  # no more than there is
            units, put_in, at = np.maximum(0.0, units + moved / self.grown[s + m]), put_in + moved, m
        shrunk = self.shrunk(months, starts)
        return units * self.grown[s + months] * shrunk, put_in * shrunk, short

    def after_tax(
        self,
        months: int,
        have: float,
        monthly: float,
        tax: float,
        starts: int | None = None,
        rise: float = 0.0,
        into: int = 0,
        sums: dict[int, float] | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """What is left when everything is sold and the gain is taxed, and where a sum was more than there was.

        Tax does not care that prices rose. What was gained on a sum taken out earlier is taxed at the end too.
        """
        ends, put_in, short = self.walk(months, have, monthly, rise, into, sums, starts)
        return np.maximum(0.0, ends - tax / 100 * np.maximum(0.0, ends - put_in)), short


def _reached(ends: np.ndarray, short: np.ndarray, amount: float) -> float:
    return 100 * float(np.mean((ends >= amount * (1 - 1e-9)) & ~short))


def _enough(
    plans: Plans,
    months: int,
    amount: float,
    have: float,
    tax: float,
    rise: float = 0.0,
    into: int = 0,
    sums: dict[int, float] | None = None,
) -> float:
    """The least to add each month to reach the amount from `SAFE` percent of the starts, in whole dollars.

    What is left is the smaller of the money itself and the money less tax, so both must reach the amount. And there
    must be enough on the way for every sum that is taken out.
    """
    (once, each), shrunk, part = plans.of(months, None, rise, into), plans.shrunk(months), tax / 100
    s, sums = np.arange(len(once)), sums or {}
    real = plans.grown / plans.prices

    def moved(until: int) -> np.ndarray | float:
        """What the sums so far have come to by then."""
        return sum(x * real[s + until] / real[s + m] for m, x in sums.items() if m <= until)

    put_in = have * shrunk + sum(x * plans.prices[s + m] / plans.prices[s + months] for m, x in sums.items())
    fixed = have * once + moved(months)
    untaxed = (amount - fixed) / each
    taxed = (amount - ((1 - part) * fixed + part * put_in)) / (
        (1 - part) * each + part * plans.paid(0, months, rise, into) * shrunk
    )
    need = np.maximum(0.0, np.maximum(untaxed, taxed))
    for m, x in sums.items():
        if x < 0:
            held, added = plans.of(m, len(s), rise, into)
            need = np.maximum(need, -(have * held + moved(m)) / added)
    need = np.sort(need)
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
    rise: float = 0.0,
    into: int = 0,
    sums: dict[int, float] | None = None,
) -> dict:
    """`rise` is in percent a year, `into` the months since it last rose, and `sums` single ones by their month."""
    plans, sums = Plans(stocks, fee=fee, bonds=bonds), sums or {}
    way = {"rise": rise, "into": into, "sums": sums}
    ends, short = plans.after_tax(months, have, monthly, tax, **way)
    reached = _reached(ends, short, amount)

    later = None
    if reached < SAFE:
        for n in range(months + 1, LONGEST + 1):
            if _reached(*plans.after_tax(n, have, monthly, tax, **way), amount) >= SAFE:
                later = n
                break

    step = max(1, round(months / POINTS))
    curve = []
    # The month before a single sum too, so that the lines show it as a step.
    steps = {n for m in sums for n in (m - 1, m)}
    for n in sorted({*range(0, months, step), *steps, months}):
        poor, middle, good = np.percentile(plans.after_tax(n, have, monthly, tax, len(ends), **way)[0], [10, 50, 90])
        curve.append({"month": n, "poor": float(poor), "middle": float(middle), "good": float(good)})
    return {
        "reached": reached,
        "short": 100 * float(np.mean(short)),
        "worst": float(ends.min()),
        "poor": curve[-1]["poor"],
        "middle": curve[-1]["middle"],
        "good": curve[-1]["good"],
        "put_in": have + monthly * plans.paid(0, months, rise, into) + sum(x for x in sums.values() if x > 0),
        "starts": len(ends),
        "separate": (len(plans.grown) - 1) // months,
        "monthly": _enough(plans, months, amount, have, tax, **way),
        "later": later,
        "count_on": float(np.sort(np.where(short, 0.0, ends))[len(ends) - math.ceil(len(ends) * SAFE / 100)]),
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
    plans, sums = Plans(goal["stocks"], fee=goal["fee"], bonds=goal["bonds"]), by_month(goal["sums"], goal["began"])
    # Before tax, like what there is now.
    ends, _, _ = plans.walk(months, goal["first"], goal["monthly"], goal["rise"], 0, sums)
    return float(np.median(ends)) * _risen(goal["began"])


def standing(have: float, amount: float, months: int, reached: float | None, to_pay: bool = False) -> str:
    """In a word, from how many past starts the plan gets there from here. `to_pay` means that a sum still goes out."""
    if have >= amount and not (to_pay and months >= 1):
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
    amount, monthly, ahead = _in_todays_money(goal), _added_now(goal), _dearer(_divided(goal)[1], goal)
    out = {**goal, "amount": amount, "set": goal["amount"], "have": have, "months": months}
    # A figure that was typed in does not know of a sum whose month has come since.
    missed = goal["counts"] == TYPED and any(x["month"] > goal["noted"][:7] for x in _divided(goal)[0])
    out |= {"monthly": monthly, "sums": ahead, "missed": missed}
    out |= {"result": None, "standing": None, "expected": None}
    if have is None:
        return out
    if months >= 1:
        way = {k: goal[k] for k in ("stocks", "fee", "tax", "bonds", "rise")}
        way |= {"into": _gone_by(goal) % 12, "sums": by_month(ahead, today.isoformat())}
        out["result"] = r = outcome(amount, months, monthly, have, **way)
        out["expected"] = expected(goal, today)
        # In the calculation, what goes out in a month pays for what comes in. Here each counts by itself.
        r["put_in"] += sum(max(0.0, x["amount"]) for x in ahead) - sum(max(0.0, x) for x in way["sums"].values())
        now = _count(today.isoformat())
        r["curve"] = [{**p, "month": _month(now + p["month"])} for p in r["curve"]]
        r["later"] = r["later"] and _month(now + r["later"])
    to_pay = any(x["amount"] < 0 for x in ahead)
    out["standing"] = standing(have, amount, months, out["result"] and out["result"]["reached"], to_pay)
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
