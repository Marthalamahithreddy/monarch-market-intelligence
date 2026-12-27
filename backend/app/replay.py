"""Replay the past: a real stock with its name and dates hidden, played week by week.

The page only ever gets what an investor could have seen at that moment. The name, the dates and the later prices stay
here until the round is over. Prices are scaled so that the first week of the round is $100, because the real ones
could give the company away.
"""

import json
import logging
import random
import sqlite3
import threading
from contextlib import closing
from datetime import date
from typing import NamedTuple

import numpy as np
import pandas as pd

from . import financials, many, market, past, portfolio, practice
from .screener import clean

log = logging.getLogger(__name__)
LOCK = threading.RLock()
CASH = 10_000.0
BEFORE = 104  # weeks shown before the first choice
WEEKS = 52  # weeks played
GAP = 0.0005  # paid on each side of a trade, as for a large company in Practice
TRIES = 6
RECENT = 60  # companies that do not come back at once
NOTHING = "Start a round first."


class Stretch(NamedTuple):
    """Two years before the round, the round itself, and the year after it if there is one."""

    bars: pd.DataFrame
    ends: np.ndarray  # the place of each week's last day in `bars`
    zero: int  # the place of the round's first week in `ends`


def week_ends(days: pd.DatetimeIndex) -> np.ndarray:
    weeks = days.to_period("W-FRI")
    return np.flatnonzero(np.r_[weeks[1:] != weeks[:-1], True])


# --- Choosing a stock and a time ------------------------------------------------------------------


def _usable(bars: pd.DataFrame) -> bool:
    return bool((bars[["Open", "Close"]] > 0).all(axis=None))


def possible(bars: pd.DataFrame, first: pd.Timestamp) -> list[pd.Timestamp]:
    """The weeks in which a round could begin: two years of prices before it and a whole year after it."""
    ends = week_ends(bars.index)[:-1]  # the last week may not be over yet
    return [d for d in bars.index[ends[BEFORE : len(ends) - WEEKS]] if d >= first]


def pick(avoid: set[str]) -> tuple[str, date]:
    """Any company of the S&P 500, and any week it can begin in. Neither is chosen by how it went."""
    names = [s for s in market.members()["symbol"] if s not in avoid] or market.members()["symbol"].tolist()
    first = many.prices(portfolio.MARKET[0], True).index[0]
    for symbol in random.sample(names, min(TRIES, len(names))):
        try:
            bars = many.prices(symbol, True)
        except Exception:
            log.warning("No history of %s to replay", symbol, exc_info=True)
            continue
        weeks = possible(bars, first)
        if weeks:
            start = random.choice(weeks)
            at = bars.index.get_loc(start)
            if _usable(bars.iloc[max(0, at - 5 * BEFORE - 20) : at + 5 * WEEKS + 20]):
                return symbol, start.date()
    raise market.DataUnavailable("No past prices could be loaded right now. Try again in a minute.")


def stretch(symbol: str, start: date) -> Stretch:
    bars = many.prices(symbol, True)
    ends = week_ends(bars.index)
    zero = int(np.searchsorted(bars.index[ends], pd.Timestamp(start)))
    if zero < BEFORE or zero + WEEKS >= len(ends):
        raise market.DataUnavailable("The past prices of this round could not be loaded. Try again in a minute.")
    return Stretch(bars, ends, zero)


# --- Playing --------------------------------------------------------------------------------------


def run(bars: pd.DataFrame, ends: np.ndarray, choices: list[int], rates: pd.Series | None) -> tuple[list, list]:
    """What the money was worth at the end of each week, and the trades.

    A choice is made after a week's last price, so it is carried out at the first price of the next week. The part is
    only set again when the choice changes. What waits outside the stock earns interest.
    """
    opens, closes = bars["Open"].to_numpy(), bars["Close"].to_numpy()
    earned = np.zeros(len(bars)) if rates is None else rates.reindex(bars.index).fillna(0).to_numpy()
    cash, shares, held = CASH, 0.0, 0
    worth, trades = [CASH], []
    for week, choice in enumerate(choices, 1):
        for i in range(ends[week - 1] + 1, ends[week] + 1):
            cash *= 1 + earned[i]
            if choice != held and i == ends[week - 1] + 1:
                price = opens[i]
                more = (cash + shares * price) * choice / 100 - shares * price
                if choice == 0:
                    cash, shares = cash + shares * price * (1 - GAP), 0.0
                elif more > 0:
                    spent = min(more, cash)
                    cash, shares = cash - spent, shares + spent / (price * (1 + GAP))
                else:
                    cash, shares = cash - more * (1 - GAP), shares + more / price
                trades.append({"week": week, "side": "buy" if choice > held else "sell"})
                held = choice
        worth.append(float(cash + shares * closes[ends[week]]))
    return worth, trades


def _connect() -> sqlite3.Connection:
    return practice._connect()


def _now_playing(con: sqlite3.Connection) -> dict | None:
    """The newest round, over or not."""
    row = con.execute("SELECT id, symbol, start, choices, ended FROM replays ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    number, symbol, start, choices, ended = row
    return {
        "id": number,
        "symbol": symbol,
        "start": date.fromisoformat(start),
        "choices": json.loads(choices),
        "over": ended is not None,
    }


def begin() -> dict:
    """A new round. One that was not played to its end is dropped, and does not count."""
    with LOCK:
        with closing(_connect()) as con:
            seen = {s for (s,) in con.execute("SELECT symbol FROM replays ORDER BY id DESC LIMIT ?", (RECENT,))}
        symbol, start = pick(seen)
        with closing(_connect()) as con, con:
            # Added before the old one goes, so that the two never share a number.
            new = con.execute("INSERT INTO replays (symbol, start, choices) VALUES (?, ?, '[]')", (symbol, str(start)))
            con.execute("DELETE FROM replays WHERE ended IS NULL AND id<>?", (new.lastrowid,))
        return view()


def play(number: int, week: int, part: int, weeks: int) -> dict:
    """Goes on by some weeks with this part of the money in the stock.

    A press that comes twice, or from an old page, changes nothing: it names a week that is already over.
    """
    with LOCK:
        with closing(_connect()) as con:
            now = _now_playing(con)
        if not now:
            raise market.DataUnavailable(NOTHING)
        if now["id"] == number and not now["over"] and week == len(now["choices"]):
            choices = [*now["choices"], *[part] * min(weeks, WEEKS - week)]
            ended = _result(now, choices) if len(choices) == WEEKS else None
            with closing(_connect()) as con, con:
                con.execute("UPDATE replays SET choices=? WHERE id=?", (json.dumps(choices), number))
                if ended:
                    con.execute(
                        "UPDATE replays SET ended=?, yours=?, held=?, fund=? WHERE id=?",
                        (practice._now().isoformat(timespec="seconds"), *ended, number),
                    )
        return view()


def _lines(of: Stretch, choices: list[int]) -> dict:
    """The player's money, the same money in the stock all the time, and in an S&P 500 fund, week by week."""
    ends = of.ends[of.zero : of.zero + len(choices) + 1]
    days = of.bars.index
    rates = past.interest(pd.date_range(days[ends[0]], days[ends[-1]]))
    if rates is not None:  # weekends earn too, so each trading day gets what came since the one before
        level = np.log1p(rates).cumsum().reindex(days[ends[0] : ends[-1] + 1])
        rates = np.expm1(level.diff().fillna(0))
    yours, trades = run(of.bars, ends, choices, rates)
    always = [100] * len(choices)
    held, _ = run(of.bars, ends, always, rates)
    index = many.prices(portfolio.MARKET[0], True)
    places = np.searchsorted(index.index, days[ends], side="right") - 1
    fund, _ = run(index, places, always, rates)
    return {"yours": yours, "held": held, "fund": fund, "trades": trades, "interest": rates is not None}


def _result(now: dict, choices: list[int]) -> tuple[float, float, float]:
    lines = _lines(stretch(now["symbol"], now["start"]), choices)
    return tuple((lines[k][-1] / CASH - 1) * 100 for k in ("yours", "held", "fund"))


# --- What the page gets ---------------------------------------------------------------------------


def _member(symbol: str) -> dict:
    rows = market.members()
    found = rows[rows["symbol"] == symbol]
    return found.iloc[0].to_dict() if len(found) else {"name": symbol, "sector": None}


def _extremes(of: Stretch, choices: list[int]) -> dict:
    """The stock's best and worst week, and how much of the money was in it then."""
    closes = of.bars["Close"].to_numpy()[of.ends[of.zero : of.zero + WEEKS + 1]]
    moves = (closes[1:] / closes[:-1] - 1) * 100
    return {
        name: {"week": int(i) + 1, "move": float(moves[i]), "part": choices[int(i)]}
        for name, i in (("best", moves.argmax()), ("worst", moves.argmin()))
    }


def _reveal(now: dict, of: Stretch, lines: dict) -> dict:
    """All that was hidden."""
    days, closes = of.bars.index, of.bars["Close"].to_numpy()
    first, last = of.ends[of.zero], of.ends[of.zero + WEEKS]
    later = of.ends[of.zero + 2 * WEEKS] if of.zero + 2 * WEEKS < len(of.ends) - 1 else None
    return {
        "symbol": now["symbol"],
        "name": _member(now["symbol"])["name"],
        "start": days[first].date().isoformat(),
        "end": days[last].date().isoformat(),
        "dates": [days[i].date().isoformat() for i in of.ends[of.zero - BEFORE : of.zero + WEEKS + 1]],
        "held": lines["held"],
        "fund": lines["fund"],
        "market": portfolio.MARKET[1],
        "after": float((closes[later] / closes[last] - 1) * 100) if later is not None else None,
        **_extremes(of, now["choices"]),
    }


def _score(con: sqlite3.Connection) -> dict | None:
    rows = con.execute(
        "SELECT symbol, start, yours, held, fund FROM replays WHERE ended IS NOT NULL ORDER BY id DESC"
    ).fetchall()
    if not rows:
        return None
    return {
        "played": len(rows),
        "beat_held": sum(r[2] > r[3] for r in rows),
        "beat_fund": sum(r[2] > r[4] for r in rows),
        "yours": float(np.mean([r[2] for r in rows])),
        "held": float(np.mean([r[3] for r in rows])),
        "fund": float(np.mean([r[4] for r in rows])),
        "last": [dict(zip(("symbol", "start", "yours", "held", "fund"), r, strict=True)) for r in rows[:10]],
    }


def view() -> dict:
    """The round as far as it was played, and the score. `round` is None before the first one."""
    with closing(_connect()) as con:
        now, score = _now_playing(con), _score(con)
    if not now:
        return {"round": None, "score": score}
    of = stretch(now["symbol"], now["start"])
    week = len(now["choices"])
    lines = _lines(of, now["choices"])
    closes = of.bars["Close"].to_numpy()[of.ends[of.zero - BEFORE : of.zero + week + 1]]
    prices = 100 * closes / closes[BEFORE]
    return {
        "round": {
            "id": now["id"],
            "week": week,
            "weeks": WEEKS,
            "before": BEFORE,
            "sector": _member(now["symbol"])["sector"],
            "prices": [round(float(p), 2) for p in prices],
            "parts": now["choices"],
            "worth": lines["yours"],
            "trades": lines["trades"],
            "interest": lines["interest"],
            "reveal": _reveal(now, of, lines) if now["over"] else None,
        },
        "score": score,
    }


def business() -> dict:
    """What the company's reports said, from those that were out by then. Only percentages: amounts would name it.

    Every part is None when the SEC has no figures from that time, which is so before about 2009.
    """
    with closing(_connect()) as con:
        now = _now_playing(con)
    if not now:
        raise market.DataUnavailable(NOTHING)
    out = {"id": now["id"], "week": len(now["choices"]), "pe": None, "loss": False, "growth": None, "margin": None}
    of = stretch(now["symbol"], now["start"])
    day = of.bars.index[of.ends[of.zero + out["week"]]].date().isoformat()
    try:
        data = financials.financials(now["symbol"])
        if data["source"] != "sec":  # Yahoo gives no day on which a report came out
            return out
        known = [y for y in [*data["earlier"], *data["annual"]] if y["filed"] <= day]
        if known:
            out["growth"], out["margin"] = clean(known[-1]["revenue_growth"]), clean(known[-1]["net_margin"])
            out["loss"] = (known[-1]["net_income"] or 0) < 0
            priced = [v for v in data["valuation"] if v["date"] <= day]
            out["pe"] = priced[-1]["pe"] if priced else None
    except Exception:
        log.warning("No reports for the replay", exc_info=True)
    return out
