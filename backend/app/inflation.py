"""What money of another day is worth, by the US consumer price index. It is only asked for when the user wants it.

The index is the Bureau of Labor Statistics' own (CPI-U, all items, not seasonally adjusted, which is never revised).
The years up to 2016 come with MMI, because they no longer change. Everyone's MMI asks for the same ones after
that, so a request says nothing about when someone began to invest.
"""

import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from functools import cache
from pathlib import Path

import numpy as np
import requests

from . import feeds, market
from .cache import ttl_cache

log = logging.getLogger(__name__)
FEED = "Bureau of Labor Statistics: inflation"
URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
SERIES = "CUUR0000SA0"
SPAN = 10  # years in one answer, at most
OLD = Path(__file__).with_name("old_prices.json")  # twelve figures for each year from 1926 to 2016
FIRST = 2017
Price = Callable[[date], float]


def _get(first: int, last: int) -> dict:
    answer = requests.post(
        URL,
        json={"seriesid": [SERIES], "startyear": str(first), "endyear": str(last)},
        headers={"User-Agent": "monarch-market-intelligence/2.0"},
        timeout=15,
    )
    answer.raise_for_status()
    return answer.json()


def read(answer: dict) -> dict[str, float]:
    """The index by month, as in {"2026-11": 336.04}. A month nobody measured, such as October 2025, is left out."""
    if answer.get("status") != "REQUEST_SUCCEEDED":
        raise market.DataUnavailable(f"no inflation figures: {' '.join(answer.get('message') or ['no reason given'])}")
    out = {}
    for x in answer["Results"]["series"][0]["data"]:
        month = int(x["period"].removeprefix("M"))  # 13 is the average of the year
        if month <= 12 and x["value"].replace(".", "", 1).isdigit():
            out[f"{x['year']}-{month:02d}"] = float(x["value"])
    if not out:
        raise market.DataUnavailable("the inflation figures could not be read")
    return out


def _fetch() -> dict[str, float]:
    this = datetime.now(market.NY).year
    # Counted back from this year, because a request for a year without a figure yet would bring nothing.
    spans = [(max(FIRST, last - SPAN + 1), last) for last in range(this, FIRST - 1, -SPAN)]
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(lambda s: read(_get(*s)), spans))
    return dict(sorted((m, v) for part in found for m, v in part.items()))


def _old() -> dict[str, float]:
    years = json.loads(OLD.read_text())
    return {f"{year}-{n:02d}": value for year, twelve in years.items() for n, value in enumerate(twelve, 1)}


@ttl_cache(6 * 3600)
def months() -> dict[str, float]:
    """Since 1926. A new figure comes once a month, so it is asked for once a day at most."""
    path = feeds.SAVED / "inflation.json"
    if market.is_recent(path, 24):
        return _old() | json.loads(path.read_text())
    return _old() | feeds.with_copy(FEED, "inflation", _fetch)


def into_money_of(end: date) -> tuple[Price, str]:
    """How many dollars of `end` one dollar of another day equals, and the last month that is counted.

    A month's figure stands for its middle, and days between are in proportion. After the last figure prices
    count as flat, because nobody knows better yet.
    """
    known = months()
    days = np.array([date.fromisoformat(f"{m}-15").toordinal() for m in known])
    levels = np.array(list(known.values()))
    last = np.interp(end.toordinal(), days, levels)

    @cache  # each holding asks for the same days again
    def worth(day: date) -> float:
        return float(last / np.interp(day.toordinal(), days, levels))

    return worth, min(max(known), f"{end:%Y-%m}")


def try_money_of(end: date) -> tuple[Price, str] | None:
    """None if the figures cannot be had. The page then shows plain dollars and says so."""
    try:
        return into_money_of(end)
    except Exception:
        log.warning("No inflation figures", exc_info=True)
        return None


MISSING = "The inflation figures could not be loaded, so this is before inflation. Try again later."
