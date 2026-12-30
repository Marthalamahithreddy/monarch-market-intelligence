"""What a company pays its shareholders, whether it has cut that, and whether it can afford it."""

import logging
from datetime import date, datetime, timedelta
from statistics import median

import pandas as pd

from . import financials, market, portfolio
from .cache import ttl_cache

log = logging.getLogger(__name__)
RECENT = 10  # years. How a company pays now is judged by these
RECORDS = 50
USUAL = (30, 91, 182, 365)  # days between payments
ONE_OFF = 1.9  # times the payments around it
CUT = 0.97  # smaller drops come from rounding and exchange rates
SPIN = timedelta(days=200)  # a cut this soon after a spin-off belongs to it
MOST = 4  # cuts in ten years. With more, falling payments are how it works
RELIABLE = "1973"  # Yahoo's records from before show cuts that never were, such as GE's in 1967
PAUSE = 500  # days without a payment


def one_offs(paid: pd.Series) -> pd.Series:
    """Which payments were extras, such as Costco's $15 in 2024: far above those before and after."""
    values = list(paid)
    out = []
    for i, v in enumerate(values):
        before, after = values[max(0, i - 4) : i], values[i + 1 : i + 5]
        # The largest before it, because a company that pays once a year can double that within a few years.
        alone = bool(before) and v > ONE_OFF * max(before) and (not after or v > ONE_OFF * median(after))
        # Without a later payment, a jump could also be a new and higher level. Only a wild one is an extra.
        out.append(alone and (bool(after) or v > 2 * ONE_OFF * max(before)))
    return pd.Series(out, index=paid.index, dtype=bool)


def times_a_year(paid: pd.Series) -> pd.Series:
    """How often it was paying at each payment."""
    gaps = [(b - a).days for a, b in zip(paid.index, paid.index[1:], strict=False)]
    gaps = [*gaps, gaps[-1]] if gaps else [91]
    # A single late or early payment must not change this, so each uses the middle of its neighbours.
    steady = [median(gaps[max(0, i - 1) : i + 2]) for i in range(len(gaps))]
    return pd.Series([365 // min(USUAL, key=lambda u: abs(u - g)) for g in steady], index=paid.index)


def yearly_rates(paid: pd.Series) -> pd.Series:
    """What each payment comes to in a year, so that a change from twice to four times a year is not a cut."""
    return paid * times_a_year(paid)


def switches(paid: pd.Series, since: pd.Timestamp) -> int:
    """How many times it changed how often it pays, leaving out breaks."""
    times = times_a_year(paid)[lambda t: t.index >= since]
    times = times[times > 1]
    return int((times.diff().fillna(0) != 0).sum())


def cuts(paid: pd.Series, spun: pd.Series) -> list[dict]:
    """Payments below both the one before and the one a year earlier.

    Many foreign companies pay a small dividend and a large one each year, so the one before is not enough.
    """
    rates = yearly_rates(paid)
    out = []
    for i, (day, rate) in enumerate(rates.items()):
        year_ago = [(abs((day - d).days - 365), r) for d, r in rates.items() if 290 <= (day - d).days <= 440]
        if not year_ago or rate >= CUT * min(rates.iloc[i - 1], min(year_ago)[1]):
            continue
        near = any(-SPIN / 4 <= day - s <= SPIN for s in spun.index)
        out.append({"day": day.date().isoformat(), "before": float(rates.iloc[i - 1]), "after": rate, "spun": near})
    return out


def paid_less(paid: pd.Series, cut: dict) -> bool:
    """Whether an old cut is real: each of the two years from it brought less than the year before it.

    In old records a payment can be missing, or not adjusted for a split. Exxon looks as if it cut in 2001, and did not.
    """
    day, year = pd.Timestamp(cut["day"]), pd.Timedelta(days=360)

    def brought(start: pd.Timestamp) -> float:
        return paid[(paid.index >= start) & (paid.index < start + year)].sum()

    before = brought(day - year)
    if cut["day"] < RELIABLE or cut["before"] > 1.5 * before:  # two payments close together look like a high rate
        return False
    return bool(max(brought(day), brought(day + year)) < CUT * before)


def paused(paid: pd.Series) -> dict | None:
    """The latest stretch without payments that later started again."""
    for a, b in reversed(list(zip(paid.index, paid.index[1:], strict=False))):
        if (b - a).days > PAUSE:
            return {"after": a.date().isoformat(), "until": b.date().isoformat()}
    return None


def raised_in_a_row(paid: pd.Series, year: int) -> tuple[int, bool]:
    """For how many years in a row it paid more than the year before, and whether the records start too late to tell.

    More means a higher last payment, or a higher total: a raise in the middle of a year can show in only one.
    """
    rates = yearly_rates(paid)
    last, total = rates.groupby(rates.index.year).last(), paid.groupby(paid.index.year).sum()

    def more(y: int, whole: bool = True) -> bool:
        if y not in last.index or y - 1 not in last.index:
            return False
        return last[y] > 1.0005 * last[y - 1] or (whole and total[y] > 1.0005 * total[y - 1])

    count, y = 0, year if more(year, False) else year - 1  # this year's raise can still come
    while more(y):
        count, y = count + 1, y - 1
    return count, bool(y == last.index[0] and year - y >= RECORDS - 1)


def cover(annual: list[dict], sector: str | None) -> dict | None:
    """The part of a year's money that went to dividends.

    Free cash flow means little at a bank, and a property company's profit is lowered by wear on
    buildings that it never pays in cash. Each is measured by what suits it, over three years, because
    one year can be odd: Coca-Cola's 2024 had a $6 billion tax deposit.
    """
    kind, line = "spare", "free_cash_flow"
    if sector in ("Financial Services", "Financials"):
        kind, line = "profit", "net_income"
    elif sector == "Real Estate":
        kind, line = "operating", "operating_cash_flow"
    years = [y for y in annual[-3:] if y.get("dividends_paid") and y[line] is not None]
    if not years or years[-1] is not annual[-1]:
        return None
    paid, of = sum(y["dividends_paid"] for y in years), sum(y[line] for y in years)
    return {
        "kind": kind,
        "share": 100 * paid / of if of > 0 else None,
        "paid": paid,
        "of": of,
        "years": len(years),
        "period_end": years[-1]["period_end"],
        "url": years[-1]["sources"].get("dividends_paid"),
    }


def describe(paid: pd.Series, spun: pd.Series, price: float, today: date, steady: bool = True) -> dict:
    """`steady` is False for funds and foreign companies, whose payments change every time."""
    extra = one_offs(paid)
    days = extra.index[extra]
    since = pd.Timestamp(today - timedelta(days=round(365.25 * RECENT)))
    if any((b - a).days < 250 for a, b in zip(days, days[1:], strict=False)) or switches(paid[~extra], since) > 1:
        # ConocoPhillips in 2022 and others pay by their results, so nothing stands out as an extra or a cut.
        steady, extra = False, extra & False
    regular = paid[~extra]
    gap = median([(b - a).days for a, b in zip(regular.index[-5:], regular.index[-4:], strict=False)] or [365])
    stopped = (today - regular.index[-1].date()).days > 1.5 * gap + 45
    year = paid[paid.index > pd.Timestamp(today - timedelta(days=365))]
    first = paid.index[0].year
    sums = {k: s.groupby(s.index.year).sum() for k, s in (("regular", regular), ("extra", paid[extra]))}
    found = cuts(regular, spun) if steady else []
    if sum(c["day"] >= since.date().isoformat() for c in found) > MOST:
        steady, found = False, []
    found = [c for c in found if c["day"] >= since.date().isoformat() or paid_less(regular, c)]
    raised, more = raised_in_a_row(regular, today.year) if steady and not stopped else (0, False)
    return {
        "years": [
            {"year": y, "regular": float(sums["regular"].get(y, 0)), "extra": float(sums["extra"].get(y, 0))}
            for y in range(first, today.year + 1)
        ],
        "last12": float(year.sum()),
        "last12_extra": float(year[extra.reindex(year.index)].sum()),
        "yield": 100 * float(year[~extra.reindex(year.index)].sum()) / price if price else None,
        "times": 365 // min(USUAL, key=lambda u: abs(u - gap)),
        "last": {"day": regular.index[-1].date().isoformat(), "amount": float(regular.iloc[-1])},
        "since": paid.index[0].year,
        "stopped": stopped,
        "steady": steady,
        "raised": raised,
        "raised_more": more,  # the records do not go back far enough to count them all
        "cuts": found,
        "paused": paused(regular),
    }


@ttl_cache(3600)
def dividends(symbol: str) -> dict:
    """`pays` is None for a company that never paid any."""
    profile = market.profile(symbol)
    history = portfolio.history(symbol, market.ALL_YEARS)
    paid = history["dividends"]
    out = {"pays": None, "next": None, "cover": None}
    if paid.empty:
        return out
    today = datetime.now(market.NY).date()
    foreign = profile["currency"] not in (None, "USD")
    out["pays"] = describe(paid, history["spun"], profile["price"], today, not foreign and not profile.get("fund"))
    ahead = profile.get("ex_dividend")
    if ahead and ahead > today.isoformat():
        out["next"] = ahead
    if not profile.get("fund") and not out["pays"]["stopped"]:
        try:
            accounts = financials.financials(symbol)
            if found := cover(accounts["annual"], profile["sector"]):
                out["cover"] = {**found, "currency": accounts.get("currency") or "USD"}
        except Exception:
            log.warning("No figures to set %s's dividends against", symbol, exc_info=True)
    return out
