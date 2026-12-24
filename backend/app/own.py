"""What the user owns and types in by hand: cash, bonds, property and anything without a price that MMI can look up.

Each is a figure the user gave, with its date. MMI never changes it, and it never counts in a return.
"""

import math
from contextlib import closing
from datetime import date, datetime

from . import market, portfolio
from .portfolio import BadTrade, connect

MOST = 100
LARGEST = 1e12
KINDS = {"cash": "Cash", "bond": "Bond", "property": "Property", "crypto": "Crypto", "other": "Other"}
FIELDS = ("id", "account", "kind", "name", "value", "day")


def saved(accounts: set[int] | None = None) -> list[dict]:
    """The largest first."""
    with closing(connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM own ORDER BY value DESC, id").fetchall()
    out = [dict(zip(FIELDS, r, strict=True)) for r in rows]
    return [x for x in out if accounts is None or x["account"] in accounts]


def _tidy(new: dict) -> dict:
    if new["kind"] not in KINDS:
        raise BadTrade("Choose what it is.")
    name = " ".join(new["name"].split())
    if not name and new["kind"] != "cash":
        raise BadTrade("Give it a name.")
    value = float(new["value"])
    if not (math.isfinite(value) and 0 <= value <= LARGEST):
        raise BadTrade("The value must be zero or more.")
    if not date(1980, 1, 1) <= new["day"] <= datetime.now(market.NY).date():
        raise BadTrade("That is not a possible date.")
    if new["account"] not in portfolio.names():
        raise BadTrade("That account no longer exists.")
    return {**new, "name": name or KINDS["cash"], "value": value, "day": new["day"].isoformat()}


def add(new: dict) -> int:
    new = _tidy(new)
    if len(saved()) >= MOST:
        raise BadTrade(f"MMI holds up to {MOST} of these.")
    with closing(connect()) as con, con:
        return con.execute(
            "INSERT INTO own (account, kind, name, value, day) VALUES (:account, :kind, :name, :value, :day)", new
        ).lastrowid


def change(own_id: int, new: dict) -> bool:
    new = _tidy(new)
    with closing(connect()) as con, con:
        done = con.execute(
            "UPDATE own SET account=:account, kind=:kind, name=:name, value=:value, day=:day WHERE id=:id",
            {**new, "id": own_id},
        )
        return done.rowcount > 0


def delete(own_id: int) -> bool:
    with closing(connect()) as con, con:
        return con.execute("DELETE FROM own WHERE id=?", (own_id,)).rowcount > 0
