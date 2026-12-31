"""How long money would have lasted while someone lives from it, from every month since 1926.

The other side of goals.py. What is taken out each month rises with prices, so it always buys the same. Every result
is in today's money. There can be single sums too, such as an inheritance or a car. Nothing that is typed in here is
saved by the app.
"""

import math

import numpy as np

from . import accounts, goals, market, past
from .portfolio import BadTrade

SAFE = 90  # percent of past starts. Stricter than for a goal, because running out is worse than being late
LONGEST = 40  # years
LARGEST = 1e9


class Living:
    """Taking the same amount of today's money out at the start of every month, with one way of dividing the rest.

    `sums` are single ones by their month, in today's money too: more than zero comes in, less than zero goes out.
    Each one moves before that month's payment.
    """

    def __init__(
        self,
        stocks: float,
        known: past.Past | None = None,
        fee: float = 0.0,
        bonds: float = 0.0,
        sums: dict[int, float] | None = None,
    ):
        plans = goals.Plans(stocks, known, fee, bonds)
        self.real = plans.grown / plans.prices  # growth beyond rising prices
        self.taken = np.r_[0.0, np.cumsum(1 / self.real[:-1])]  # units sold for $1 a month
        self.sums = sums or {}

    def starts(self, months: int) -> np.ndarray:
        return np.arange(len(self.real) - months)

    def _sold(self, s: np.ndarray, after: int) -> np.ndarray:
        """Units sold for payments of $1 until then."""
        return self.taken[s + after] - self.taken[s]

    def _moved(self, s: np.ndarray, until: int) -> np.ndarray:
        """Units that the single sums before a month brought in, less those they took out."""
        return sum((x / self.real[s + m] for m, x in self.sums.items() if m < until), np.zeros(len(s)))

    def _tight(self, months: int) -> list[tuple[int, int]]:
        """Where money can run short: just before a sum comes in, just after one goes out, and at the end.

        Each is the number of payments until then, and the month before which sums count.
        """
        return [*((m, m + (x < 0)) for m, x in self.sums.items()), (months, months)]

    def need(self, months: int, spend: float = 1.0) -> np.ndarray:
        """The least money that lasts so many months, from each start."""
        s = self.starts(months)
        short = [spend * self._sold(s, after) - self._moved(s, until) for after, until in self._tight(months)]
        return self.real[s] * np.max(short, axis=0)

    def most(self, have: float, months: int) -> np.ndarray:
        """The most that can be taken out each month from each start. Nothing if the sums alone are too much."""
        s = self.starts(months)
        each = [(have / self.real[s] + self._moved(s, u)) / self._sold(s, after) for after, u in self._tight(months)]
        return np.maximum(0.0, np.min(each, axis=0))

    def left(self, have: float, spend: float, after: int, months: int) -> np.ndarray:
        """What is left after some of the months, before the next payment. Nothing once a payment was too much."""
        s = self.starts(months)
        units = have / self.real[s] + self._moved(s, after + 1) - spend * self._sold(s, after)
        left = self.real[s + after] * units
        return np.where((left > 1e-6 * have) & (self.lasted(have, spend, months) >= after), left, 0.0)

    def lasted(self, have: float, spend: float, months: int) -> np.ndarray:
        """How many whole payments there was money for, up to all of them. A sum that was too much ends it as well."""
        s = self.starts(months)
        lasted, going = np.full(len(s), months), np.ones(len(s), bool)
        for until in [*self.sums, months]:
            units = have / self.real[s] + self._moved(s, until)
            enough = (self.taken[s] + units / spend) * (1 + 1e-12)
            paid = np.minimum(np.searchsorted(self.taken, enough, side="right") - 1 - s, until)
            out = min(0.0, self.sums.get(until, 0.0)) / self.real[s + until]
            gone = going & ((paid < until) | (units - spend * self._sold(s, until) + out < 1e-9 * out))
            lasted[gone], going = paid[gone], going & ~gone
        return lasted


def outcome(
    have: float,
    spend: float,
    years: int,
    stocks: float,
    fee: float = 0.0,
    tax: float = 0.0,
    bonds: float = 0.0,
    sums: dict[int, float] | None = None,
) -> dict:
    """`spend` is what is left to live from. `tax` is the percent of what is taken out that goes to tax."""
    known = past.past()
    kept = 1 - tax / 100
    moved = {m: x if x > 0 else x / kept for m, x in (sums or {}).items()}
    living, months = Living(stocks, known, fee, bonds, moved), 12 * years
    taken = spend / kept
    need, lasted = living.need(months, taken), living.lasted(have, taken, months)
    worst = int(np.lexsort((-need, lasted))[0])  # where it was gone first, or else where it came closest to that
    tenth = int(np.sort(lasted)[math.ceil(len(lasted) / 10) - 1])
    step = max(1, round(months / goals.POINTS))
    curve = []
    # The month before a single sum too, so that the lines show it as a step.
    steps = {n for m in moved for n in (m - 1, m)}
    for n in sorted({*range(0, months, step), *steps, months}):
        poor, middle, good = np.percentile(living.left(have, taken, n, months), [10, 50, 90])
        curve.append({"month": n, "poor": float(poor), "middle": float(middle), "good": float(good)})
    # The smallest number of dollars that is enough from at least SAFE percent of the starts, and from all of them.
    safe, most = math.ceil(len(need) * SAFE / 100) - 1, np.sort(living.most(have, months))[::-1]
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
        "spend": float(math.floor(kept * most[safe] + 1e-6)),
        "have": float(math.ceil(np.sort(need)[safe] - 1e-6)),
        "always": float(math.floor(kept * most[-1] + 1e-6)),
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
    sums: list[dict] | None = None,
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
    today = goals._today().isoformat()
    # The form remembers its sums. One whose month has come is in what there is by now.
    sums = goals.tidy_sums([x for x in sums or [] if x["month"] > today[:7]], 12 * years - 1)
    known = past.past().months
    out = {"now": have, "spending": spend, "years": years, "stocks": stocks, "safe": SAFE}
    out |= {"bonds": bonds, "fee": fee, "tax": tax, "sums": sums}
    return (
        out
        | {"first": known[0], "last": known[-1]}
        | outcome(have, spend, years, stocks, fee, tax, bonds, goals.by_month(sums, today))
    )
