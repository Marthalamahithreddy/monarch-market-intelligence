"""The dividends that the shares someone owns should bring over the next twelve months.

Only a company's board decides a dividend, so this repeats the past year's pattern and calls it expected. A date
counts as announced only when the company has set it.
"""

import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from statistics import median

import pandas as pd

from . import dividends, market, portfolio

log = logging.getLogger(__name__)
YEAR = timedelta(days=364)  # 52 weeks, so a payment stays on the same weekday
NEAR = timedelta(days=45)  # an announced date this close to an expected one replaces it
EVEN = 1.02  # payments within a year that differ by less than this are one steady amount


def _stopped(regular: pd.Series, today: date) -> bool:
    """Whether the next payment is so late that there will probably be none."""
    days = list(regular.index[-5:])
    gap = median([(b - a).days for a, b in zip(days, days[1:], strict=False)] or [365])
    return (today - days[-1].date()).days > 1.5 * gap + 45


def expected(paid: pd.Series, today: date, announced: date | None = None) -> list[dict]:
    """The next twelve months of payments for one share."""
    paid = paid[paid > 0]
    if paid.empty:
        return []
    regular = paid[~dividends.one_offs(paid)]
    if regular.empty or _stopped(regular, today):
        return []
    days = [d.date() for d in regular.index]
    # Those of the past year come round again. So does one from just before, if this year's is late.
    again = [
        d > today - YEAR or (d > today - YEAR - NEAR and not any(abs(d + YEAR - e) <= NEAR for e in days)) for d in days
    ]
    last_year = regular[again]
    # After a raise, the newest amount is the best guess for all. Uneven payers, such as funds, repeat last year's.
    newest = float(regular.iloc[-1])
    changes = (last_year / last_year.shift()).dropna()
    steady = int((changes.map(lambda c: max(c, 1 / c)) > EVEN).sum()) <= 1
    out = [
        {
            "day": max(d.date() + YEAR, today + timedelta(days=1)),
            "each": newest if steady else float(v),
            "announced": False,
        }
        for d, v in last_year.items()
    ]
    if announced and announced > today:
        same = min(out, key=lambda p: abs(p["day"] - announced), default=None)
        if same and abs(same["day"] - announced) <= NEAR:
            same |= {"day": announced, "announced": True}
        else:
            out.append({"day": announced, "each": newest, "announced": True})
    return sorted(out, key=lambda p: p["day"])


def calendar(payments: list[dict], today: date) -> list[dict]:
    """Twelve months from this one, with what each should bring."""
    totals: defaultdict[str, float] = defaultdict(float)
    for p in payments:
        totals[p["day"].strftime("%Y-%m")] += p["amount"]
    months = pd.period_range(pd.Timestamp(today), periods=13, freq="M")
    out = [{"month": str(m), "amount": totals[str(m)]} for m in months]
    return out if out[-1]["amount"] else out[:-1]


def of_portfolio(holdings: list[dict]) -> dict | None:
    if not holdings:
        return None
    today = datetime.now(market.NY).date()

    def one(holding: dict) -> list[dict] | None:
        symbol = holding["symbol"]
        try:
            paid = portfolio.history(symbol, 5)["dividends"]
            ex = market.profile(symbol).get("ex_dividend")
            found = expected(paid, today, date.fromisoformat(ex) if ex else None)
        except Exception:
            log.warning("No dividends for %s", symbol, exc_info=True)
            return None
        return [{"symbol": symbol, **p, "amount": p["each"] * holding["shares"]} for p in found]

    with ThreadPoolExecutor(4) as pool:
        found = dict(zip([h["symbol"] for h in holdings], pool.map(one, holdings), strict=True))
    payments = sorted((p for ps in found.values() for p in ps or []), key=lambda p: (p["day"], p["symbol"]))
    total, value = sum(p["amount"] for p in payments), sum(h["value"] for h in holdings)
    return {
        "total": total,
        "yield": 100 * total / value if value else None,
        "months": calendar(payments, today),
        "payments": [{**p, "day": p["day"].isoformat()} for p in payments],
        "none": sorted(s for s, ps in found.items() if ps == []),
        "failed": sorted(s for s, ps in found.items() if ps is None),
    }
