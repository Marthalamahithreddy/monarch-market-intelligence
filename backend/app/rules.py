"""Practising a rule: it says when to buy or sell, the user decides, and only pretend money moves.

Each rule has a pretend account of its own, so it can be compared with the user's own choices. What a rule says comes
from finished trading days, the same way as in the tester (saving.py and strategy.py), and nothing is ordered until the
user agrees. An order is therefore a little later than in the test, and gets the price of its own moment.
"""

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from . import market, practice, saving, strategy
from .indicators import atr
from .portfolio import DUST, MARKET, BadTrade, work_out

log = logging.getLogger(__name__)
MOST = 3
# The daily prices are kept for half an hour, so a copy made just before the close must run out first.
FINAL = timedelta(minutes=35)
FIELDS = ("id", "symbol", "strategy", "amount", "monthly", "fall", "setting", "stop", "target", "started")
FIELDS += ("fund_price", "skipped")
KNOWN = saving.RULES | strategy.STRATEGIES


def saved() -> list[dict]:
    with closing(practice._connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM rules ORDER BY id").fetchall()
    return [dict(zip(FIELDS, r, strict=True)) for r in rows]


def _get(rule_id: int) -> dict:
    found = next((r for r in saved() if r["id"] == rule_id), None)
    if found is None:
        raise BadTrade("You no longer practise that rule.")
    return found


# --- Prices of finished days ----------------------------------------------------------------------


def last_finished(now: datetime) -> date:
    """The latest trading day whose closing price is final."""
    day = now.astimezone(market.NY).date()
    while not (hours := market.session(day)) or hours[1] + FINAL > now:
        day -= timedelta(days=1)
    return day


def finished(symbol: str, adjusted: bool, now: datetime) -> pd.DataFrame:
    """Daily prices up to the last finished day. An older copy would make the rule say something out of date."""
    last = pd.Timestamp(last_finished(now))
    bars = market.daily(symbol, 10, adjusted)
    bars = bars[bars.index <= last]
    if bars.empty or bars.index[-1] < last:
        raise market.DataUnavailable(f"The latest closing price of {symbol} has not arrived yet. Try again later.")
    return bars


# --- Starting and stopping ------------------------------------------------------------------------


def start(symbol: str, name: str, amount: float, fall: float, fee: float) -> int:
    saves = name in saving.RULES
    if not saves and not practice.LEAST <= amount <= practice.MOST:
        raise BadTrade(f"Start with ${practice.LEAST:,} to ${practice.MOST:,}.")
    fall = fall if name == "fall" else None
    now = practice._now()
    practice.tradable(symbol)
    setting = stop = target = None
    if name == "fall" and len(finished(symbol, False, now)) < saving.YEAR:
        raise BadTrade(f"{symbol} needs a year of prices for this rule.")
    if not saves:
        bars = finished(symbol, True, now)
        if len(bars) < strategy.WARMUP + strategy.TRAIN_DAYS:
            raise BadTrade(f"{symbol} needs about 4 years of prices for this rule.")
        prep = strategy.prepare(bars, name)
        setting, stop, target = strategy.best(prep, len(bars) - strategy.TRAIN_DAYS, len(bars), fee)
    fund = market.live(MARKET[0])["price"]
    with practice.LOCK:
        mine = saved()
        if any((r["symbol"], r["strategy"], r["fall"]) == (symbol, name, fall) for r in mine):
            raise BadTrade("You already practise this rule.")
        if len(mine) >= MOST:
            raise BadTrade(f"You can practise up to {MOST} rules at once. Stop one first.")
        values = (symbol, name, amount, saves, fall, setting, stop, target, now.isoformat(timespec="seconds"), fund)
        with closing(practice._connect()) as con, con:
            return con.execute(
                f"INSERT INTO rules ({', '.join(FIELDS[1:-1])}) VALUES ({', '.join('?' * len(values))})", values
            ).lastrowid


def stop(rule_id: int) -> bool:
    with practice.LOCK, closing(practice._connect()) as con, con:
        con.execute("DELETE FROM rule_orders WHERE rule=?", (rule_id,))
        con.execute("DELETE FROM interest WHERE account=?", (rule_id,))
        return con.execute("DELETE FROM rules WHERE id=?", (rule_id,)).rowcount > 0


# --- What a rule says -----------------------------------------------------------------------------


def follow(bars: pd.DataFrame, rule: dict, since: date) -> tuple[bool, date | None]:
    """Whether the rule would own the stock after the last day, and the close at which it decided that.

    The same steps as the tester: decide at a close, trade at the next opening, and watch the stop and the target.
    """
    entries, exits = (s.to_numpy() for s in strategy.signals(bars, rule["strategy"], int(rule["setting"])))
    risk = (atr(bars["High"], bars["Low"], bars["Close"]) / bars["Close"]).to_numpy()
    days = [d.date() for d in bars.index]
    holding, said, low, high = False, None, 0.0, np.inf
    for i in range(max(1, bars.index.searchsorted(pd.Timestamp(since))), len(bars)):
        bar = bars.iloc[i]
        if holding:
            if bar["Low"] <= low or bar["High"] >= high:
                holding, said = False, days[i]
            elif exits[i - 1]:
                holding, said = False, days[i - 1]
        elif entries[i - 1] and not exits[i - 1]:
            holding, said = True, days[i - 1]
            low = bar["Open"] * (1 - min(0.95, rule["stop"] * risk[i - 1]))
            high = bar["Open"] * (1 + rule["target"] * risk[i - 1]) if rule["target"] else np.inf
            if bar["Low"] <= low or bar["High"] >= high:  # on the day it was bought, at that day's first price
                holding, said = False, days[i]
    if holding and exits[-1]:
        return False, days[-1]
    if not holding and entries[-1] and not exits[-1]:
        return True, days[-1]
    return holding, said


def _first_day(started: datetime) -> date:
    """The first day the rule could trade on."""
    hours = market.session(started.astimezone(market.NY).date())
    return hours[0].date() if hours and started < hours[1] else market.next_open(started).date()


def _on(day: date) -> str:
    return f"{day:%b} {day.day}"


def _saver(rule: dict, now: datetime, orders: list[dict]) -> tuple[dict | None, str]:
    symbol, began = rule["symbol"], datetime.fromisoformat(rule["started"])
    paid = practice.paydays(began, now)[-1]
    done = any(o["status"] in ("waiting", "filled") and datetime.fromisoformat(o["placed"]) >= paid for o in orders)
    comes = next(p for p in practice.paydays(began, now + timedelta(days=62)) if p > now).date()
    again = f"${rule['amount']:,.10g} more arrives on {_on(comes)}."
    if rule["strategy"] == "monthly":
        if done:
            return None, f"Nothing to do. {again}"
        why = "This month's money has arrived, and the rule buys whatever the price."
        return {"id": f"buy {paid.date()}", "side": "buy", "why": why}, again
    close = finished(symbol, False, now)["Close"]
    high = close.rolling(saving.YEAR).max()
    below = 100 * (1 - close.iloc[-1] / high.iloc[-1])
    size = f"{rule['fall']:g}%"
    where = f"{symbol} closed {below:.1f}% below its highest close of the past year"
    low = (close <= high * (1 - rule["fall"] / 100)).to_numpy()
    if not low[-1]:
        return None, f"{where}. The rule waits for {size}. {again}"
    if done:
        return None, f"{where}, and you have bought. {again}"
    run = len(low) - int(np.argmin(low[::-1]))  # the first day of this fall
    fell = close.index[run if not low.all() else 0].date()
    return {"id": f"buy {max(fell, paid.date())}", "side": "buy", "why": f"{where}. You chose {size}."}, again


def _trader(rule: dict, now: datetime, owned: float) -> tuple[dict | None, str]:
    symbol = rule["symbol"]
    began = datetime.fromisoformat(rule["started"])
    holds, said = follow(finished(symbol, True, now), rule, _first_day(began))
    label = KNOWN[rule["strategy"]]["label"]
    if holds and owned <= DUST:
        why = f"{label} said to buy after the close on {_on(said)}."
        return {"id": f"buy {said}", "side": "buy", "why": why}, "The rule is in, and you are not."
    if not holds and owned > DUST and said:
        why = f"{label} said to sell after the close on {_on(said)}."
        return {"id": f"sell {said}", "side": "sell", "why": why}, "The rule is out, and you are not."
    if holds:
        return None, f"Nothing to do. The rule keeps {symbol} until it says to sell."
    return None, f"Nothing to do. The rule waits for a sign to buy {symbol}."


def advice(rule: dict) -> tuple[dict | None, str]:
    """What to do now, if anything, and one sentence on where things stand."""
    now, key = practice._now(), rule["id"]
    practice.settle(now, key)
    orders = practice.orders(rule=key)
    if any(o["status"] == "waiting" for o in orders):
        return None, "Your order is waiting to trade."
    found = work_out(practice.trades(key), practice._quote, True)
    if any(f is None for f in found.values()):
        raise market.DataUnavailable(f"No price is available for {rule['symbol']} right now.")
    owned = practice._owned(found, rule["symbol"])
    says, note = _saver(rule, now, orders) if rule["monthly"] else _trader(rule, now, owned)
    if not says:
        return None, note
    if says["id"] == rule["skipped"]:
        return None, f"You passed on the last {says['side']}. {note}"
    if says["side"] == "sell":
        return says | {"shares": owned, "dollars": None}, note
    # Rounded down, because an order for more than there is would be refused.
    dollars = math.floor(practice.money_left(found, key) * 100 + 1e-6) / 100
    if dollars < 1:
        return None, "The rule would buy, but there is no money left."
    return says | {"shares": None, "dollars": dollars}, note


def answer(rule_id: int, said: str, agree: bool) -> dict | None:
    """Do what the rule said, or pass on it. Refused if the rule has changed its mind since the page was opened."""
    with practice.LOCK:
        rule = _get(rule_id)
        says, _ = advice(rule)
        if not says or says["id"] != said:
            raise BadTrade("The rule no longer says that. Look at what it says now.")
        if agree:
            return practice.place(rule["symbol"], says["side"], says["shares"], says["dollars"], None, rule_id)
        with closing(practice._connect()) as con, con:
            con.execute("UPDATE rules SET skipped=? WHERE id=?", (said, rule_id))
    return None


# --- What the page shows --------------------------------------------------------------------------


def _says(rule: dict) -> dict:
    try:
        says, note = advice(rule)
        return {"says": says, "note": note, "error": None}
    except Exception as exc:
        log.warning("Could not work out what rule %s says", rule["id"], exc_info=True)
        known = isinstance(exc, (market.DataUnavailable, BadTrade))
        return {"says": None, "note": None, "error": str(exc) if known else "This rule could not be checked right now."}


def _one(rule: dict) -> dict:
    keep = ("id", "symbol", "strategy", "amount", "monthly", "fall", "started")
    out = {k: rule[k] for k in keep} | {"monthly": bool(rule["monthly"]), "label": KNOWN[rule["strategy"]]["label"]}
    return out | _says(rule) | {"account": practice.view(rule["id"])}


def view() -> dict:
    with ThreadPoolExecutor(MOST) as pool:
        return {"most": MOST, "rules": list(pool.map(_one, saved()))}


def waiting() -> int:
    """How many rules want an answer, for the mark in the menu."""
    with ThreadPoolExecutor(MOST) as pool:
        return sum(bool(r["says"]) for r in pool.map(_says, saved()))


def messages() -> list[dict]:
    """What the rules want now, for the list of notifications."""
    out, mine = [], saved()
    with ThreadPoolExecutor(MOST) as pool:
        found = list(pool.map(_says, mine))
    for rule, state in zip(mine, found, strict=True):
        says, symbol = state["says"], rule["symbol"]
        if not says:
            continue
        label = KNOWN[rule["strategy"]]["label"]
        what = f"${says['dollars']:,.10g} of {symbol}" if says["dollars"] else f"your {symbol}"
        out.append(
            {
                "id": f"rule {rule['id']} {rule['started']} {says['id']}",
                "symbol": symbol,
                "kind": "rule",
                "title": f"Practice: {says['side']} {symbol}?",
                "text": f"Your practice rule {label} says to {says['side']} {what}, with pretend money. {says['why']}\n"
                "Answer it in MMI, under Practice.",
            }
        )
    return out
