"""How long money would have lasted while someone lives from it, from every month since 1926.

The other side of goals.py. What is taken out each month rises with prices, so it always buys the same. Every result
is in today's money. Nothing that is typed in here is saved by the app.
"""

import math

import numpy as np

from . import accounts, goals, market, past
from .portfolio import BadTrade

SAFE = 90  # percent of past starts. Stricter than for a goal, because running out is worse than being late
LONGEST = 40  # years
LARGEST = 1e9


class Living:
    """Taking $1 of today's money out at the start of every month, with one way of dividing the rest."""

    def __init__(self, stocks: float, known: past.Past | None = None, fee: float = 0.0, bonds: float = 0.0):
        plans = goals.Plans(stocks, known, fee, bonds)
        self.real = plans.grown / plans.prices  # growth beyond rising prices
        self.taken = np.r_[0.0, np.cumsum(1 / self.real[:-1])]  # units sold for $1 a month

    def starts(self, months: int) -> np.ndarray:
        return np.arange(len(self.real) - months)

    def need(self, months: int) -> np.ndarray:
        """The money that is used up exactly by that many months, from each start."""
        s = self.starts(months)
        return self.real[s] * (self.taken[s + months] - self.taken[s])

    def left(self, have: float, spend: float, after: int, months: int) -> np.ndarray:
        """What is left after some of the months, before the next payment. Nothing once a payment was too much."""
        s = self.starts(months)
        units = have / self.real[s] - spend * (self.taken[s + after] - self.taken[s])
        left = self.real[s + after] * units
        return np.where(left > 1e-6 * have, left, 0.0)

    def lasted(self, have: float, spend: float, months: int) -> np.ndarray:
        """How many whole payments there was money for, up to all of them."""
        s = self.starts(months)
        enough = (self.taken[s] + have / (spend * self.real[s])) * (1 + 1e-12)
        return np.minimum(np.searchsorted(self.taken, enough, side="right") - 1 - s, months)


def outcome(
    have: float, spend: float, years: int, stocks: float, fee: float = 0.0, tax: float = 0.0, bonds: float = 0.0
) -> dict:
    """`spend` is what is left to live from. `tax` is the percent of what is taken out that goes to tax."""
    known = past.past()
    living, months = Living(stocks, known, fee, bonds), 12 * years
    kept = 1 - tax / 100
    taken = spend / kept
    need, lasted = living.need(months), living.lasted(have, taken, months)
    worst = int(np.lexsort((-need, lasted))[0])  # where it was gone first, or else where it came closest to that
    tenth = int(np.sort(lasted)[math.ceil(len(lasted) / 10) - 1])
    step = max(1, round(months / goals.POINTS))
    curve = []
    for n in sorted({*range(0, months, step), months}):
        poor, middle, good = np.percentile(living.left(have, taken, n, months), [10, 50, 90])
        curve.append({"month": n, "poor": float(poor), "middle": float(middle), "good": float(good)})
    # The smallest number of dollars that is enough from at least SAFE percent of the starts, and from all of them.
    safe = float(np.sort(need)[math.ceil(len(need) * SAFE / 100) - 1])
    return {
        "starts": len(need),
        "lasted": int((lasted == months).sum()),
        "separate": (len(living.real) - 1) // months,
        "taken": taken,
        "rate": 100 * 12 * taken / have,
        "worst": {"start": known.months[worst], "months": int(lasted[worst])},
        # From 1 in 10 starts the money was gone by then. None if it lasted.
        "poor_months": tenth if tenth < months else None,
        "poor": curve[-1]["poor"],
        "middle": curve[-1]["middle"],
        "good": curve[-1]["good"],
        "spend": float(math.floor(kept * have / safe + 1e-6)),
        "have": float(math.ceil(taken * safe - 1e-6)),
        "always": float(math.floor(kept * have / need.max() + 1e-6)),
        "curve": curve,
    }


def view(
    counts: str,
    saved: float,
    spend: float,
    years: int,
    stocks: float,
    fee: float = 0.0,
    tax: float = 0.0,
    bonds: float = 0.0,
) -> dict:
    """`counts` says what there is, as for a goal: a figure that is typed in, everything or one account."""
    if counts == goals.TYPED:
        have = saved
    else:
        have = accounts.whole(counts)
        if have is None:
            raise market.DataUnavailable("A price is missing, so what you have cannot be added up right now.")
        have = sum(x["value"] for x in have if x["group"] != "property")
    if not (math.isfinite(have) and 0 < have <= LARGEST):
        raise BadTrade("There must be some money to begin with.")
    if not (math.isfinite(spend) and 0 < spend <= LARGEST):
        raise BadTrade("What you take out must be more than zero.")
    if not 1 <= years <= LONGEST:
        raise BadTrade(f"Choose from 1 to {LONGEST} years.")
    goals.check_parts(stocks, bonds)
    goals.check_costs(fee, tax)
    known = past.past().months
    out = {"now": have, "spending": spend, "years": years, "stocks": stocks, "safe": SAFE}
    out |= {"bonds": bonds, "fee": fee, "tax": tax}
    return out | {"first": known[0], "last": known[-1]} | outcome(have, spend, years, stocks, fee, tax, bonds)
