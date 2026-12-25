"""Where new money would go to bring someone closer to the mix they chose, without selling. Arithmetic, not advice."""

import math
from contextlib import closing

from .portfolio import BadTrade, connect

KINDS = ("fund", "stock", "bond", "cash", "gold", "crypto")  # a home and the like cannot be topped up


def saved() -> dict[str, float]:
    """Percent for each kind. Empty until the user has chosen."""
    with closing(connect()) as con:
        return dict(con.execute("SELECT kind, percent FROM mix").fetchall())


def save(wanted: dict[str, float]) -> None:
    if set(wanted) - set(KINDS) or not all(math.isfinite(p) and 0 <= p <= 100 for p in wanted.values()):
        raise BadTrade("Each part must be between 0 and 100 percent.")
    total = sum(wanted.values())
    if abs(total - 100) > 0.05:
        raise BadTrade(f"The parts must add up to 100%. They add up to {total:.1f}%.".replace(".0%", "%"))
    with closing(connect()) as con, con:
        con.execute("DELETE FROM mix")
        con.executemany("INSERT INTO mix VALUES (?, ?)", [(k, p) for k, p in wanted.items() if p > 0])


def divide(now: dict[str, float], wanted: dict[str, float], amount: float) -> dict[str, float]:
    """The new money for each kind. What is furthest short gets the most, and nothing gets less than zero.

    The shortfalls add up to at least the amount, because whatever is above its part makes the others fall shorter.
    """
    whole = sum(now.values()) + amount
    parts = sum(wanted.values())
    short = {k: max(0.0, whole * p / parts - now.get(k, 0.0)) for k, p in wanted.items()}
    total = sum(short.values())
    return {k: amount * s / total if total else 0.0 for k, s in short.items()}


def exact(now: dict[str, float], wanted: dict[str, float]) -> float | None:
    """The least new money that would reach the mix without a sale. None if something owned is not wanted at all."""
    parts = sum(wanted.values())
    if any(v > 0 and not wanted.get(k) for k, v in now.items()):
        return None
    whole = sum(now.values())
    return max(0.0, max((now.get(k, 0.0) * parts / p for k, p in wanted.items() if p), default=0.0) - whole)


def plan(split: list[dict], amount: float) -> dict:
    """`split` is everything owned by kind, from accounts.split."""
    now = {x["group"]: x["value"] for x in split if x["group"] in KINDS}
    whole, wanted = sum(now.values()), saved()
    new = divide(now, wanted, amount) if wanted else {}
    after = whole + amount
    return {
        "amount": amount,
        "chosen": bool(wanted),
        "rows": [
            {
                "kind": k,
                "value": now.get(k, 0.0),
                "now": 100 * now.get(k, 0.0) / whole if whole else 0.0,
                "wanted": wanted.get(k, 0.0),
                "add": new.get(k, 0.0),
                "after": 100 * (now.get(k, 0.0) + new.get(k, 0.0)) / after if after else 0.0,
            }
            for k in KINDS
        ],
        "exact": exact(now, wanted) if wanted else None,
        "left_out": sum(x["value"] for x in split if x["group"] not in KINDS),
    }
