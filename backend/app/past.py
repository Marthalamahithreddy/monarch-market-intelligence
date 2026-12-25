"""A century of US stock and cash returns, month by month, and what prices did meanwhile.

The returns come from Kenneth French's data library: every US-listed company by size, with dividends, and one-month
Treasury bills for cash. They start in July 1926, so the 1930s, the 1970s and 2000 to 2009 are all in them.
"""

import io
import json
import re
import zipfile
from typing import NamedTuple

import numpy as np
import requests

from . import feeds, inflation, market
from .cache import ttl_cache

FEED = "Kenneth French: returns since 1926"
URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip"
BIGGEST = 5_000_000  # bytes, once unpacked
LEAST = 1_100  # months. Fewer means that the file was cut short
MONTH = re.compile(r"^\s*(\d{4})(\d{2}),\s*(-?[\d.]+),[^,]*,[^,]*,\s*(-?[\d.]+)\s*$")


class Past(NamedTuple):
    months: list[str]
    stocks: np.ndarray  # the return of each month, 0.01 for 1%
    cash: np.ndarray
    prices: np.ndarray  # the price index before the first month and after each one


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


@ttl_cache(6 * 3600)
def past() -> Past:
    found, prices = returns(), inflation.months()
    at = [_count(m) for m in found]
    levels = np.interp([at[0] - 1, *at], [_count(m) for m in prices], list(prices.values()))
    both = np.array(list(found.values())) / 100
    return Past(list(found), both[:, 0], both[:, 1], levels)
