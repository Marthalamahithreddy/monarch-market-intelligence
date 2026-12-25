"""What the funds someone owns cost them, and which of them hold mostly the same companies."""

import logging
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from . import funds, market

log = logging.getLogger(__name__)
GROWTH = 0.06  # a year before fees. An assumption, which the page states
YEARS = (10, 20)
ALIKE = 50  # percent in common from which two funds hold mostly the same


def given_up(value: float, fee: float, years: int, growth: float = GROWTH) -> float:
    """How much less a sum would be after some years, because the fee is taken every year. `fee` is in percent."""
    return value * ((1 + growth) ** years - ((1 + growth) * (1 - fee / 100)) ** years)


def in_common(one: list[dict], other: list[dict]) -> float:
    """The percentage of two funds that is the same: for each company, the smaller of its two weights."""
    names = {funds.plain_name(r["name"]): r["cusip"][:6] for r in [*one, *other] if r["cusip"]}

    def weights(rows: list[dict]) -> dict[str, float]:
        out: dict[str, float] = {}
        for r in rows:
            name = funds.plain_name(r["name"])
            key = r["cusip"][:6] if r["cusip"] else names.get(name, name)
            out[key] = out.get(key, 0.0) + max(0.0, r["weight"])
        return out

    a, b = weights(one), weights(other)
    return sum(min(a[k], b[k]) for k in a.keys() & b.keys())


def _pairs(symbols: list[str]) -> list[dict]:
    """Only for funds whose full list is known. The ten largest companies alone would understate it."""

    def full(symbol: str) -> list[dict] | None:
        try:
            data = funds.inside(symbol)
        except Exception:
            log.info("No list of holdings for %s", symbol)
            return None
        return data["rows"] if data["full"] else None

    with ThreadPoolExecutor(4) as pool:
        rows = {s: r for s, r in zip(symbols, pool.map(full, symbols), strict=True) if r}
    found = [{"funds": [a, b], "same": in_common(rows[a], rows[b])} for a, b in combinations(rows, 2)]
    return sorted((f for f in found if f["same"] >= ALIKE), key=lambda f: -f["same"])


def of_portfolio(holdings: list[dict]) -> dict | None:
    """None without a fund."""
    mine = [h for h in holdings if h.get("group") == "fund"]
    if not mine:
        return None

    def fee(symbol: str) -> float | None:
        try:
            return market.sort_of(symbol)["fee"]
        except Exception:
            log.warning("No fee for %s", symbol, exc_info=True)
            return None

    with ThreadPoolExecutor(4) as pool:
        fees = list(pool.map(fee, [h["symbol"] for h in mine]))
    rows = [
        {
            "symbol": h["symbol"],
            "name": h["name"],
            "value": h["value"],
            "fee": f,
            "yearly": h["value"] * f / 100,
            "later": [given_up(h["value"], f, y) for y in YEARS],
        }
        for h, f in zip(mine, fees, strict=True)
        if f is not None
    ]
    rows.sort(key=lambda r: -r["yearly"])
    value = sum(r["value"] for r in rows)
    yearly = sum(r["yearly"] for r in rows)
    return {
        "funds": rows,
        "yearly": yearly,
        "fee": 100 * yearly / value if value else None,
        "later": [{"years": y, "amount": sum(r["later"][i] for r in rows)} for i, y in enumerate(YEARS)],
        "growth": 100 * GROWTH,
        "unknown": [h["symbol"] for h, f in zip(mine, fees, strict=True) if f is None],
        "alike": _pairs([h["symbol"] for h in mine]),
    }
