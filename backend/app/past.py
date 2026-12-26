"""A century of US stock, bond and cash returns, month by month, and what prices did meanwhile.

The returns come from Kenneth French's data library: every US-listed company by size, with dividends, and one-month
Treasury bills for cash. They start in July 1926, so the 1930s, the 1970s and 2000 to 2009 are all in them.

Nobody gives away the returns of bonds, so they are worked out from interest rates: a ten-year US government bond is
bought at last month's rate and sold a month later at the new one. The rates are the Federal Reserve's monthly
averages. Until April 1953 they are those of all its bonds with ten years or more to run, because the ten-year rate
begins then. They come with MMI up to 2025, because they no longer change, and the newer ones are Yahoo's.
"""

import io
import json
import logging
import re
import zipfile
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import requests

from . import feeds, inflation, market
from .cache import ttl_cache

log = logging.getLogger(__name__)
FEED = "Kenneth French: returns since 1926"
URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip"
OLD = Path(__file__).with_name("old_rates.json")
RATE = "^TNX"  # the ten-year rate at Yahoo, in percent
BIGGEST = 5_000_000  # bytes, once unpacked
LEAST = 1_100  # months. Fewer means that the file was cut short
MONTH = re.compile(r"^\s*(\d{4})(\d{2}),\s*(-?[\d.]+),[^,]*,[^,]*,\s*(-?[\d.]+)\s*$")


class Past(NamedTuple):
    months: list[str]
    stocks: np.ndarray  # the return of each month, 0.01 for 1%
    cash: np.ndarray
    prices: np.ndarray  # the price index before the first month and after each one
    bonds: np.ndarray  # not a number in the newest months, if their rate could not be had

    def with_bonds(self) -> "Past":
        """Up to the last month whose bonds are known."""
        n = int(np.argmin(np.r_[np.isfinite(self.bonds), False]))
        return Past(self.months[:n], self.stocks[:n], self.cash[:n], self.prices[: n + 1], self.bonds[:n])


def _get() -> bytes:
    answer = requests.get(URL, headers={"User-Agent": "monarch-market-intelligence/2.0"}, timeout=20)
    answer.raise_for_status()
    return answer.content


def read(content: bytes) -> dict[str, list[float]]:
    """{"1926-07": [stocks, cash]} in percent. The file gives stocks as what they made above cash."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        (name,) = z.namelist()
        if z.getinfo(name).file_size > BIGGEST:
            raise market.DataUnavailable("the past returns could not be read")
        text = z.read(name).decode("latin-1")
    out = {}
    for m in filter(None, map(MONTH.match, text.splitlines())):
        above, cash = float(m[3]), float(m[4])
        if above > -99 and cash > -99:  # how the file marks a figure it lacks
            out[f"{m[1]}-{m[2]}"] = [round(above + cash, 4), cash]
    if len(out) < LEAST or np.any(np.diff([_count(m) for m in out]) != 1):
        raise market.DataUnavailable("the past returns could not be read")
    return out


def _count(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:])


@ttl_cache(6 * 3600)
def returns() -> dict[str, list[float]]:
    """A new month changes little, so the file is only asked for every 30 days."""
    path = feeds.SAVED / "returns.json"
    if market.is_recent(path, 30 * 24):
        return json.loads(path.read_text())
    return feeds.with_copy(FEED, "returns", lambda: read(_get()))


def interest(days: pd.DatetimeIndex) -> pd.Series | None:
    """What $1 in Treasury bills earned from each day to the next. None if the rates could not be had.

    A month's return is spread evenly over its days. Months that are not in the file yet get the latest rate.
    """
    try:
        cash = {_count(m): np.log1p(r[1] / 100) for m, r in returns().items()}
    except Exception:
        log.warning("Interest is left out", exc_info=True)
        return None
    first, last = min(cash), max(cash)
    month = np.asarray(days.year * 12 + days.month)
    known = np.arange(first, max(month.max(), last) + 1)
    rates = np.array([cash.get(m, cash[last]) for m in known])
    before = np.r_[0.0, np.cumsum(rates)]  # up to the start of each month
    at = month - first
    level = before[at] + rates[at] * np.asarray(days.day) / np.asarray(days.days_in_month)
    return pd.Series(np.r_[0.0, np.expm1(np.diff(level))], days)


def a_year(earned: pd.Series | None) -> float | None:
    """The same as one percentage a year."""
    if earned is None or len(earned) < 2:
        return None
    years = (earned.index[-1] - earned.index[0]).days / 365.25
    return round(float(np.expm1(np.log1p(earned.iloc[1:]).sum() / years)) * 100, 2)


def bond_returns(rates: pd.Series) -> pd.Series:
    """What a ten-year bond made in each month but the first, from its rate in percent at the end of each.

    It is bought at a price of 1, which pays the old rate. Its price a month later is what its payments, twice a
    year, are worth at the new rate.
    """
    old, new = rates.shift(1) / 100, rates / 100
    kept = (1 + new / 2) ** -(2 * (10 - 1 / 12))
    return (old / new * (1 - kept) + kept + old / 12 - 1).iloc[1:]


def _old_rates(name: str) -> pd.Series:
    found = json.loads(OLD.read_text())[name]
    return pd.Series(found["rates"], pd.period_range(found["from"], periods=len(found["rates"]), freq="M"))


def bonds() -> pd.Series:
    """The bond returns by month. Where the two old rates meet, the returns are joined, because the rates differ."""
    ten = _old_rates("ten")
    try:
        daily = market.daily(RATE, market.ALL_YEARS, True)["Close"]
        newer = daily.groupby(daily.index.to_period("M")).mean()
        ten = pd.concat([ten, newer[newer.index > ten.index[-1]]])
        ten = ten.reindex(pd.period_range(ten.index[0], ten.index[-1]))  # a month without a rate leaves a gap
    except Exception:
        log.warning("The newest bond returns are missing", exc_info=True)
    return pd.concat([bond_returns(_old_rates("long")), bond_returns(ten)])


@ttl_cache(6 * 3600)
def past() -> Past:
    found, prices = returns(), inflation.months()
    at = [_count(m) for m in found]
    levels = np.interp([at[0] - 1, *at], [_count(m) for m in prices], list(prices.values()))
    both = np.array(list(found.values())) / 100
    held = bonds().reindex(pd.PeriodIndex(list(found), freq="M")).to_numpy()
    return Past(list(found), both[:, 0], both[:, 1], levels, held)
