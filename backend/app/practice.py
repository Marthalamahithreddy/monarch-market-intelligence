"""Practice trading: pretend money, real prices, and the same sums as the real portfolio.

Nothing here can reach a broker. An order gets the first real price after it was placed:
  - while the market is open, the latest price, or the next one if that is out of date;
  - while it is closed, the opening price of the next trading day, whatever the user saw the evening before;
  - with a limit, the first time the price goes past the limit;
  - with a stop loss, the next price after the stock has fallen to it. A target beside it is a limit, and whichever is
    reached first ends the order. Both can be given with a purchase, and wait from the moment it is filled.
Orders are filled whenever the account is opened, from the prices of the time, so the app need not be running.

Each rule being practised (see rules.py) has an account of its own, which works the same way. `rule` says which one is
meant, and None is the user's own practice account. The two are kept in separate tables.

Cash earns what US Treasury bills pay, counted by the day and paid on the first of each month.
"""

import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta
from time import monotonic

import pandas as pd

from . import departed, market, past, portfolio, renamed, watchlist
from .config import DATA
from .financials import split_factor, undo_spin_offs
from .portfolio import BadTrade
from .screener import clean

log = logging.getLogger(__name__)
DB = DATA / "practice.db"
LOCK = threading.RLock()
LEAST, MOST = 100, 1_000_000
WAITING = 50  # orders at once
FRESH = 5 * 60  # seconds. An older price is not the one a real order would get
GOOD_FOR = timedelta(days=90)  # a limit order, as at most brokers
MINUTES, FIVES = timedelta(days=6), timedelta(days=58)  # how far back Yahoo keeps 1-minute and 5-minute prices
CENT = 0.005
# Buyers pay slightly more than the last price and sellers get slightly less. Half of a typical gap, by company value.
GAPS = ((1e10, 0.0001), (1e9, 0.0005), (0, 0.002))
FIELDS = ("id", "symbol", "side", "shares", "dollars", "limit_price", "placed", "status", "at", "price", "filled")
# `stop_price` belongs to a sale, whose `limit_price` is then the target. The other two belong to a purchase.
NEWER = ("stop_price", "then_stop", "then_target")
LATER = dict.fromkeys(NEWER, "REAL") | {"why": "TEXT"}  # columns that were added after the first version
FIELDS += ("reason", *LATER)
# Why someone buys, chosen with the order and never afterwards, when the result would colour it.
WHY = ("report", "fell", "rose", "news", "tip", "years")
# How a waiting sale with a stop loss is saved. MMI up to v2.1 does not know what a stop loss is, and would sell at once
# if it were put back and found such an order waiting.
GUARDING = "guarding"
LEFT = "It no longer trades, so you were paid its last price."
RECENT = timedelta(days=30)  # for how long the page tells about something that happened by itself
_no_rates = 0.0  # until when the interest rates are not asked for
_seen: datetime | None = None  # when `messages` last looked at the orders


def _now() -> datetime:
    return datetime.now(market.NY)


# --- Saved account and orders ---------------------------------------------------------------------


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS account (id INTEGER PRIMARY KEY CHECK (id = 1), cash REAL NOT NULL,
           started TEXT NOT NULL, fund_price REAL)"""
    )
    # `shares` or `dollars` is what was asked for, and `filled` the shares that were traded.
    con.execute(
        """CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL,
           shares REAL, dollars REAL, limit_price REAL, placed TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'waiting',
           at TEXT, price REAL, filled REAL, reason TEXT)"""
    )
    # `amount` arrives every month if `monthly`, and otherwise once. `skipped` is the last advice turned down.
    con.execute(
        """CREATE TABLE IF NOT EXISTS rules (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, strategy TEXT NOT NULL,
           amount REAL NOT NULL, monthly INTEGER NOT NULL, fall REAL, setting REAL, stop REAL, target REAL,
           started TEXT NOT NULL, fund_price REAL NOT NULL, skipped TEXT)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS rule_orders (id INTEGER PRIMARY KEY, rule INTEGER NOT NULL, symbol TEXT NOT NULL,
           side TEXT NOT NULL, shares REAL, dollars REAL, limit_price REAL, placed TEXT NOT NULL,
           status TEXT NOT NULL DEFAULT 'waiting', at TEXT, price REAL, filled REAL, reason TEXT)"""
    )
    # Interest. `account` is the rule, or 0 for the user's own. The first row is 0, and says since when it counts.
    con.execute(
        """CREATE TABLE IF NOT EXISTS interest (account INTEGER NOT NULL, day TEXT NOT NULL, amount REAL NOT NULL,
           PRIMARY KEY (account, day))"""
    )
    # Rounds of Replay the past. `choices` is the percent of the money in the stock, week by week. A round that is
    # over has the gains in percent: the player's, of holding the stock, and of the fund.
    con.execute(
        """CREATE TABLE IF NOT EXISTS replays (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, start TEXT NOT NULL,
           choices TEXT NOT NULL, ended TEXT, yours REAL, held REAL, fund REAL)"""
    )
    for table in ("orders", "rule_orders"):
        there = {c[1] for c in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in LATER.items():
            if name not in there:
                try:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
                except sqlite3.OperationalError as exc:
                    if "duplicate column" not in str(exc):  # another part of the app did it at the same moment
                        raise
    return con


def _table(rule: int | None) -> str:
    return "orders" if rule is None else "rule_orders"


def paydays(started: datetime, now: datetime) -> list[datetime]:
    """When monthly money arrives: at the start, and then as trading opens for the first time in each month."""
    out = [started]
    month = started.astimezone(market.NY).date().replace(day=1)
    while True:
        month = (month + timedelta(days=32)).replace(day=1)
        opens = market.next_open(datetime(month.year, month.month, 1, tzinfo=market.NY))
        if opens > now:
            return out
        out.append(opens)


def symbols() -> set[str]:
    """Everything in an order or a rule."""
    with closing(_connect()) as con:
        return {
            s for table in ("orders", "rules", "rule_orders") for (s,) in con.execute(f"SELECT symbol FROM {table}")
        }


def account(rule: int | None = None) -> dict | None:
    """`paid` is each payment into the account, and `cash` their sum."""
    with closing(_connect()) as con:
        if rule is None:
            row = con.execute("SELECT cash, started, fund_price, 0 FROM account").fetchone()
        else:
            row = con.execute("SELECT amount, started, fund_price, monthly FROM rules WHERE id=?", (rule,)).fetchone()
    if row is None:
        return None
    started = datetime.fromisoformat(row[1])
    paid = [(at, row[0]) for at in (paydays(started, _now()) if row[3] else [started])]
    return {"cash": sum(a for _, a in paid), "started": started, "fund_price": row[2], "paid": paid}


def orders(status: str | None = None, rule: int | None = None) -> list[dict]:
    mine, which = ("", ()) if rule is None else ("WHERE rule=?", (rule,))
    with closing(_connect()) as con:
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM {_table(rule)} {mine} ORDER BY id", which).fetchall()
    found = [dict(zip(FIELDS, r, strict=True)) for r in rows]
    for o in found:
        if o["status"] == GUARDING:
            o["status"] = "waiting"
    return [o for o in found if status in (None, o["status"])]


def trades(rule: int | None = None) -> list[dict]:
    """The filled orders, in the form the portfolio works with."""
    return [
        {"id": o["id"], "symbol": o["symbol"], "day": o["at"][:10], "at": f"{o['at']} {o['id']:09}", "side": o["side"]}
        | {"shares": o["filled"], "price": o["price"], "fee": 0.0}
        for o in orders("filled", rule)
    ]


def start(cash: float) -> None:
    if not LEAST <= cash <= MOST:
        raise BadTrade(f"Start with ${LEAST:,} to ${MOST:,}.")
    fund = market.live(portfolio.MARKET[0])["price"]
    with LOCK, closing(_connect()) as con, con:
        if con.execute("SELECT 1 FROM account").fetchone():
            raise BadTrade("You already have a practice portfolio. Close it first to start again.")
        con.execute("INSERT INTO account VALUES (1, ?, ?, ?)", (cash, _now().isoformat(timespec="seconds"), fund))


def close() -> None:
    with LOCK, closing(_connect()) as con, con:
        con.execute("DELETE FROM account")
        con.execute("DELETE FROM orders")
        con.execute("DELETE FROM interest WHERE account=0")


# --- What an order gets ---------------------------------------------------------------------------


def half_gap(cap: float | None, fund: bool) -> float:
    if fund:
        return GAPS[0][1]
    return next(gap for least, gap in GAPS if (cap or 0) >= least)


def _gap_of(symbol: str) -> float:
    try:
        quote = market.quote_now(symbol)
        fund = bool(quote) and quote.get("quoteType", "EQUITY") != "EQUITY"
        if quote and (fund or quote.get("marketCap")):
            return half_gap(quote.get("marketCap"), fund)
        profile = market.profile(symbol)
        return half_gap(profile["market_cap"], bool(profile.get("fund")))
    except Exception:
        log.warning("No size for %s, so the widest gap is used", symbol, exc_info=True)
        return GAPS[-1][1]


def deal(price: float, side: str, gap: float) -> float:
    """The price with the gap added or taken away, in cents, or finer for a stock under a dollar."""
    price *= 1 + gap if side == "buy" else 1 - gap
    return round(price, 2 if price >= 1 else 4)


def prices_after(symbol: str, placed: datetime, now: datetime, until: datetime) -> pd.DataFrame:
    """Open, high and low of every step of trading that began after an order was placed, oldest first.

    `until` is when the order runs out, which can be long before `now`.
    """
    placed, now = placed.astimezone(market.NY), now.astimezone(market.NY)
    recent = (now - MINUTES).date()  # from here on there are prices for every minute
    parts = []
    first = placed.date()
    if first < recent:  # it waited for days, or the app was not opened
        hours = market.session(first)
        # Part of the first day, if it was placed while the market was open.
        if hours and hours[0] < placed < hours[1] and now - placed < FIVES:
            parts.append(market.bars(symbol, first, 5))
        days = market.daily(symbol, 5, False)[["Open", "High", "Low"]]
        later = first if hours and placed <= hours[0] else first + timedelta(days=1)
        days = days[(days.index >= pd.Timestamp(later)) & (days.index < pd.Timestamp(recent))]
        days.index = (days.index + pd.Timedelta(hours=9.5)).tz_localize(market.NY)
        parts.append(days)
    parts.append(market.bars(symbol, max(first, recent), 1))
    parts = [p.tz_convert("UTC") for p in parts if len(p)]
    if not parts:
        return pd.DataFrame(columns=["Open", "High", "Low"])
    found = pd.concat(parts).tz_convert(market.NY)
    return found[(found.index >= placed) & (found.index <= min(now, until))]


def steps_since(symbol: str, placed: datetime, now: datetime, until: datetime) -> pd.DataFrame:
    """The same prices as they really were, for one share of the day an order was placed.

    Yahoo shows past prices in today's shares, and lowers those from before a spin-off.
    """
    steps = prices_after(symbol, placed, now, until)
    return as_they_were(steps, portfolio._history(symbol, placed.date()), placed.date())


def as_they_were(steps: pd.DataFrame, history: dict, placed: date) -> pd.DataFrame:
    if steps.empty:
        return steps
    days = pd.DatetimeIndex(steps.index).tz_convert(market.NY).tz_localize(None).normalize()
    lowered = undo_spin_offs(history["spun"], days).to_numpy()
    return steps.mul(lowered * split_factor(history["splits"], placed), axis=0)


def match(order: dict, steps: pd.DataFrame, gap: float) -> tuple[datetime, float] | None:
    """When an order trades, and at what price. None while it waits."""
    limit, stop, side = order["limit_price"], order["stop_price"], order["side"]
    buying = side == "buy"
    for at, step in steps.iterrows():
        first = deal(float(step["Open"]), side, gap)
        if limit is None and stop is None:
            return at.to_pydatetime(), first
        if stop is not None and step["Open"] <= stop:  # it opened below the stop loss, and a seller gets no more
            return at.to_pydatetime(), first
        if limit is not None and (first <= limit if buying else first >= limit):  # past the limit: a better price
            return at.to_pydatetime(), first
        # If one step touches both, the stop loss counts, because nothing says which came first.
        if stop is not None and step["Low"] <= stop:
            return at.to_pydatetime(), deal(stop, side, gap)
        # Touching the limit is not enough: others may have been ahead in the queue.
        if limit is not None and (step["Low"] < limit if buying else step["High"] > limit):
            return at.to_pydatetime(), limit
    return None


def _closer(
    order: dict, found: tuple[datetime, float], opening: float, now: datetime, gap: float
) -> tuple[datetime, float]:
    """The same trade from 5-minute prices, if only its day is known. That tells what came first within the day.

    A trade at the opening price needs none of this, and the daily prices have the official one.
    """
    day = found[0].astimezone(market.NY).date()
    if found[1] == deal(opening, order["side"], gap):
        return found
    if day >= (now.astimezone(market.NY) - MINUTES).date() or now - found[0] >= FIVES:
        return found
    placed = datetime.fromisoformat(order["placed"])
    steps = market.bars(order["symbol"], day, 5)
    steps = steps[steps.index >= placed]
    return (
        match(order, as_they_were(steps, portfolio._history(order["symbol"], placed.date()), placed.date()), gap)
        or found
    )


def _says_why(order: dict, price: float) -> str | None:
    """Which of the two a sale with a stop loss was sold by. `price` is in the shares of the day it was placed."""
    if order["stop_price"] is None:
        return None
    return "target" if order["limit_price"] is not None and price >= order["limit_price"] else "stop loss"


def _try(order: dict, now: datetime) -> dict | None:
    """What happened to a waiting order: filled, run out, or None if it still waits."""
    symbol, placed = order["symbol"], datetime.fromisoformat(order["placed"])
    if now < placed:  # a stop loss that a purchase of this very second has just set
        return None
    gap = _gap_of(symbol)
    if market.is_open(placed) and market.is_open(now) and (now - placed).total_seconds() < FRESH:
        quote = market.live(symbol)
        if now.timestamp() - quote["price_time"] < FRESH:
            price, limit = deal(quote["price"], order["side"], gap), order["limit_price"]
            stopped = order["stop_price"] is not None and quote["price"] <= order["stop_price"]
            free = limit is None and order["stop_price"] is None
            met = limit is not None and (price <= limit if order["side"] == "buy" else price >= limit)
            if free or stopped or met:
                done = {"status": "filled", "at": now.astimezone(market.NY), "price": price, "ratio": 1.0, "later": 1.0}
                return done | {"reason": _says_why(order, price)}
    ends = placed + GOOD_FOR
    if market.next_open(placed) <= now or market.is_open(placed):  # there has been trading since
        steps = steps_since(symbol, placed, now, ends)
        found = match(order, steps, gap)
        if found:
            at, price = _closer(order, found, float(steps["Open"].loc[found[0]]), now, gap)
            splits = portfolio._history(symbol, placed.date())["splits"]
            later = split_factor(splits, at.date())
            ratio = split_factor(splits, placed.date()) / later  # a split while it waited changes the order too
            done = {"status": "filled", "at": at, "price": price / ratio, "ratio": ratio, "later": later}
            return done | {"reason": _says_why(order, price)}
    if now > ends and order["stop_price"] is not None:
        what = "your stop loss" if order["limit_price"] is None else "your stop loss or your target"
        return {"status": "ended", "at": ends, "reason": f"The price did not reach {what} in 90 days."}
    if now > ends and order["limit_price"] is not None:
        return {"status": "ended", "at": ends, "reason": "The price never reached your limit in 90 days."}
    return None


def settle(now: datetime | None = None, rule: int | None = None) -> None:
    """Fill every waiting order that would have traded by now, in the order it would have happened."""
    now = now or _now()
    with LOCK:
        waiting, unknown = orders("waiting", rule), []

        def one(order: dict) -> dict | None:
            try:
                if now - datetime.fromisoformat(order["placed"]) > departed.STALE and departed.gone(order["symbol"]):
                    return {"status": "ended", "at": now, "reason": f"Nothing trades as {order['symbol']} any more."}
                return _try(order, now)
            except Exception:
                log.warning("Could not check practice order %s", order["id"], exc_info=True)
                unknown.append(order["id"])
                return None

        results = []
        if waiting:
            with ThreadPoolExecutor(4) as pool:
                results = [(r, o) for o, r in zip(waiting, pool.map(one, waiting), strict=True) if r]
        while results:
            results.sort(key=lambda x: (x[0]["at"], x[1]["id"]))
            result, order = results.pop(0)
            guard = _finish(order, result, rule)
            # The stop loss of this purchase may have been reached since, and before the next order in line.
            if guard and (then := one(guard)):
                results.append((then, guard))
        if not unknown:  # otherwise the cash of the past days is not known yet
            try:
                _pay_interest(now, rule)
            except Exception:
                log.warning("Interest could not be paid; trying again next time", exc_info=True)


def _finish(order: dict, result: dict, rule: int | None) -> dict | None:
    """Record what became of an order. A purchase the money no longer covers is refused, as a broker would.

    Returns the sale that a purchase with a stop loss or a target sets up.
    """
    moment, guard = result["at"].astimezone(market.NY), None
    at = moment.isoformat(timespec="seconds")
    if result["status"] == "filled":
        price = result["price"]
        shares = order["shares"] * result["ratio"] if order["shares"] else order["dollars"] / price
        found = portfolio.work_out(trades(rule), _quote, True)
        if order["side"] == "buy":
            cash = money_left(found, rule)
            if shares * price > cash + CENT:
                reason = f"It came to ${shares * price:,.2f}, and you had ${cash:,.2f}."
                result = {"status": "refused", "reason": reason}
        else:
            owned = _owned(found, order["symbol"]) / result["later"]  # in the shares of the day it trades
            if shares > owned + portfolio.DUST:
                result = {"status": "refused", "reason": f"You had {owned:g} shares left to sell."}
            shares = min(shares, owned) if owned - shares < portfolio.DUST else shares
    values = (result["status"], at, result.get("price"), result.get("reason"), order["id"])
    with closing(_connect()) as con, con:
        con.execute(f"UPDATE {_table(rule)} SET status=?, at=?, price=?, reason=? WHERE id=?", values)
        if result["status"] == "filled":
            con.execute(f"UPDATE {_table(rule)} SET filled=? WHERE id=?", (shares, order["id"]))
            if order["then_stop"] or order["then_target"]:
                # From the next second on, so that prices from before the purchase cannot set it off.
                placed = (moment + timedelta(seconds=1)).isoformat(timespec="seconds")
                stop, target = (v and v / result["ratio"] for v in (order["then_stop"], order["then_target"]))
                guard = {"symbol": order["symbol"], "side": "sell", "shares": shares, "limit_price": target}
                guard |= {"stop_price": stop, "placed": placed}
                guard = dict.fromkeys(FIELDS) | guard | {"id": _save(con, guard, rule), "status": "waiting"}
    return guard


def _save(con: sqlite3.Connection, order: dict, rule: int | None) -> int:
    values = order | ({} if rule is None else {"rule": rule})
    values["status"] = "waiting" if order.get("stop_price") is None else GUARDING
    marks = ", ".join(f":{k}" for k in values)
    return con.execute(f"INSERT INTO {_table(rule)} ({', '.join(values)}) VALUES ({marks})", values).lastrowid


# --- Interest -------------------------------------------------------------------------------------


def _credits(began: dict, rule: int | None) -> list[tuple[date, float]]:
    """The interest paid so far, after a first row of 0 that says since when it counts."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT day, amount FROM interest WHERE account=? ORDER BY day", (rule or 0,)).fetchall()
    first = began["started"].astimezone(market.NY).date()
    return [(d, a) for d, a in ((date.fromisoformat(d), a) for d, a in rows) if d >= first]


def _next_month(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def _rates(days: pd.DatetimeIndex) -> pd.Series | None:
    """What $1 earned from each day to the next. After a failure, the source is left alone for ten minutes."""
    global _no_rates
    if monotonic() < _no_rates:
        return None
    found = past.interest(days)
    if found is None:
        _no_rates = monotonic() + 600
    return found


def _earned(began: dict, flows: list[tuple[date, float]], since: date, until: date) -> float | None:
    """What the cash at the end of each day earned until the next. None if the rates could not be had."""
    if since >= until:
        return 0.0
    days = pd.date_range(since, until)
    rates = _rates(days)
    if rates is None:
        return None
    paid = [(at.astimezone(market.NY).date(), a) for at, a in began["paid"]]
    changes = pd.Series(0.0, index=days)
    for day, amount in [*paid, *flows]:
        if day < until:
            changes[pd.Timestamp(max(day, since))] += amount
    return float((changes.cumsum().clip(lower=0).to_numpy()[:-1] * rates.to_numpy()[1:]).sum())


def _pay_interest(now: datetime, rule: int | None) -> None:
    """Pay each month that has ended since the last time. An amount that was paid never changes again."""
    began, today = account(rule), now.astimezone(market.NY).date()
    if began is None:
        return
    credits = _credits(began, rule)
    if not credits:  # a new account, or one from before MMI paid interest, whose past stays as it was
        new = [(today, 0.0)]
    elif _next_month(credits[-1][0]) > today:
        return
    else:
        flows, since, new = _flows(portfolio.work_out(trades(rule), _quote, True), rule), credits[-1][0], []
        while (day := _next_month(since)) <= today:
            amount = _earned(began, [*flows, *new], since, day)
            if amount is None:
                break
            new.append((day, round(amount, 2)))
            since = day
    with closing(_connect()) as con, con:
        rows = [(rule or 0, d.isoformat(), a) for d, a in new]
        con.executemany("INSERT OR REPLACE INTO interest VALUES (?, ?, ?)", rows)


def _interest(began: dict, found: dict[str, dict | None], now: datetime, rule: int | None) -> dict:
    """What was paid, what the running month has earned so far, and the rate."""
    today, credits = now.astimezone(market.NY).date(), _credits(began, rule)
    out = {"paid": sum(a for _, a in credits), "coming": None, "on": _next_month(today).isoformat(), "rate": None}
    if credits:
        out["coming"] = _earned(began, _flows(found, rule), credits[-1][0], today)
        if out["coming"] is not None:
            out["rate"] = past.a_year(_rates(pd.date_range(today - timedelta(days=30), today)))
    return out


# --- Money ----------------------------------------------------------------------------------------


def _quote(symbol: str) -> dict:
    """The latest quote with the price of this minute, so a purchase is not shown as an instant gain or loss."""
    quote = watchlist.latest_quote(symbol)
    try:
        now = market.live(symbol)
    except market.DataUnavailable:
        return quote
    if now["price_time"] <= (quote["price_time"] or 0):
        return quote
    change = 100 * (now["price"] / now["previous"] - 1) if now["previous"] else quote["change_pct"]
    return {**quote, "price": now["price"], "price_time": now["price_time"], "change_pct": clean(change), "old": False}


def _flows(found: dict[str, dict | None], rule: int | None = None) -> list[tuple[date, float]]:
    """Money in and out of stocks, and interest. For a stock without a price, the trades alone, without dividends."""
    known = [x for f in found.values() if f for x in f["flows"]]
    if began := account(rule):
        known += [c for c in _credits(began, rule) if c[1]]
    lost = {s for s, f in found.items() if f is None}
    return known + [
        (date.fromisoformat(t["day"]), t["shares"] * t["price"] * (-1 if t["side"] == "buy" else 1))
        for t in trades(rule)
        if t["symbol"] in lost
    ]


def money_left(found: dict[str, dict | None], rule: int | None = None) -> float:
    return account(rule)["cash"] + sum(a for _, a in _flows(found, rule))


def _owned(found: dict[str, dict | None], symbol: str) -> float:
    return found[symbol]["row"]["shares"] if found.get(symbol) else 0.0


def _today(order: dict) -> dict:
    """A waiting order in today's shares. A split while it waits changes it, as it does at a broker."""
    placed = datetime.fromisoformat(order["placed"]).date()
    try:
        ratio = split_factor(portfolio._history(order["symbol"], placed)["splits"], placed)
    except Exception:
        log.warning("The splits of %s could not be checked", order["symbol"], exc_info=True)
        return order
    prices = {k: order[k] and order[k] / ratio for k in ("limit_price", *NEWER)}
    return order | prices | {"shares": order["shares"] and order["shares"] * ratio}


def _held_back(waiting: list[dict]) -> float:
    """Money that waiting purchases will need, at the limit or at the latest price."""
    total = 0.0
    for o in waiting:
        if o["side"] == "buy":
            total += o["dollars"] or o["shares"] * (o["limit_price"] or _quote(o["symbol"])["price"])
    return total


# --- Placing an order -----------------------------------------------------------------------------


def tradable(symbol: str) -> dict:
    """The live price of a stock or fund that can be traded here. Anything else is refused."""
    quote = market.live(symbol)
    if quote["kind"] not in ("EQUITY", "ETF") or quote["currency"] != "USD" or quote["place"] != str(market.NY):
        raise BadTrade(f"{symbol} is not a US-listed stock or fund, so it cannot be traded here.")
    return quote


def ticket(symbol: str, rule: int | None = None) -> dict:
    """Everything needed to decide on an order: the price to buy and sell at now, and what is owned and left."""
    quote = tradable(symbol)
    now = _now()
    gap = _gap_of(symbol)
    settle(now, rule)
    found = portfolio.work_out(trades(rule), _quote, True)
    waiting = [_today(o) for o in orders("waiting", rule)]
    selling = sum(o["shares"] for o in waiting if o["side"] == "sell" and o["symbol"] == symbol)
    return {
        "symbol": symbol,
        "name": watchlist.latest_quote(symbol)["name"],
        "price": quote["price"],
        "price_time": quote["price_time"],
        "change_pct": 100 * (quote["price"] / quote["previous"] - 1) if quote["previous"] else None,
        "buy": deal(quote["price"], "buy", gap),
        "sell": deal(quote["price"], "sell", gap),
        "owned": max(0.0, _owned(found, symbol) - selling),
        "kept": min(selling, _owned(found, symbol)),
        "free": max(0.0, money_left(found, rule) - _held_back(waiting)),
        "open": market.is_open(now),
        "opens": market.next_open(now).isoformat(),
    }


def place(
    symbol: str,
    side: str,
    shares: float | None,
    dollars: float | None,
    limit: float | None,
    rule: int | None = None,
    stop: float | None = None,
    then_stop: float | None = None,
    then_target: float | None = None,
    why: str | None = None,
) -> dict:
    """Place an order and return it. While the market is open it is usually filled at once.

    `stop` is for a sale, whose `limit` is then a target. `then_stop` and `then_target` are for a purchase.
    """
    if account(rule) is None:
        raise BadTrade("Start a practice portfolio first.")
    if not portfolio.SYMBOL.fullmatch(symbol):
        raise BadTrade(f"{symbol} is not a US ticker.")
    if (shares is None) == (dollars is None):
        raise BadTrade("Give a number of shares or an amount in dollars.")
    if side == "sell" and shares is None:
        raise BadTrade("Give the number of shares to sell.")
    if limit is not None and dollars is not None:
        raise BadTrade("With a limit, give a number of shares.")
    if not all(v is None or 0 < v < 1e9 for v in (shares, dollars, limit, stop, then_stop, then_target)):
        raise BadTrade("Amounts must be above zero.")
    if (side == "buy" and stop is not None) or (side == "sell" and (then_stop or then_target)):
        raise BadTrade("A stop loss sells shares. Set it with a sale, or for after a purchase.")
    with LOCK:
        now = ticket(symbol, rule)
        if side == "sell":
            if shares > now["owned"] + portfolio.DUST:
                have, kept = (f"{now[k]:.4f}".rstrip("0").rstrip(".") for k in ("owned", "kept"))
                if now["kept"]:
                    more = f"{kept} more are" if now["owned"] else f"{kept} are"
                    more += " kept for an order that waits. Cancel it first."
                    raise BadTrade(f"You have {have} {symbol} shares to sell. {more}")
                raise BadTrade(f"You have {have} {symbol} shares to sell." if now["owned"] else f"You own no {symbol}.")
            if stop is not None:
                _check_guard(stop, limit, now["price"], now["price"], "the price now")
        else:
            pays = limit or now["buy"]
            _check_guard(then_stop, then_target, min(pays, now["price"]), pays, "what you pay")
            cost = dollars or shares * (limit or now["buy"])
            if cost < 1:
                raise BadTrade("The smallest purchase is $1.")
            if cost > now["free"] + CENT:
                raise BadTrade(f"That costs about ${cost:,.2f}, and you have ${now['free']:,.2f} to spend.")
        if len(orders("waiting", rule)) >= WAITING:
            raise BadTrade(f"Up to {WAITING} orders can wait at once. Cancel one first.")
        placed = _now()
        order = {"symbol": symbol, "side": side, "shares": shares, "dollars": dollars, "limit_price": limit}
        order |= {"stop_price": stop, "then_stop": then_stop, "then_target": then_target}
        order["why"] = why if side == "buy" else None
        with closing(_connect()) as con, con:
            new = _save(con, order | {"placed": placed.isoformat(timespec="seconds")}, rule)
        settle(rule=rule)
        return next(o for o in orders(rule=rule) if o["id"] == new)


def _check_guard(stop: float | None, target: float | None, low: float, high: float, what: str) -> None:
    """A stop loss belongs below, and a target above. The other way round, they would sell at once."""
    if stop is not None and stop >= low:
        raise BadTrade(f"A stop loss must be below {what}, which is about ${low:,.2f}.")
    if target is not None and target <= high:
        raise BadTrade(f"A target must be above {what}, which is about ${high:,.2f}.")


def cancel(order_id: int, rule: int | None = None) -> bool:
    """False if it is no longer waiting, for example because it traded first."""
    settle(rule=rule)
    if order_id not in {o["id"] for o in orders("waiting", rule)}:
        return False
    at = _now().isoformat(timespec="seconds")
    with LOCK, closing(_connect()) as con, con:
        change = f"UPDATE {_table(rule)} SET status='cancelled', at=? WHERE id=? AND status IN ('waiting', ?)"
        done = con.execute(change, (at, order_id, GUARDING))
        return done.rowcount > 0


# --- Messages -------------------------------------------------------------------------------------


def messages(since: str) -> list[dict]:
    """What became of the user's orders that had to wait for a price, for the list of notifications."""
    global _seen
    if account() is None:
        return []
    now = _now()
    # The last minutes can arrive late. After that there is nothing new until the next opening.
    if market.is_open(now) or _seen is None or _seen < market.last_close_time(now) + timedelta(minutes=20):
        settle(now)
        _seen = now
    out = []
    for o in orders():
        paid = o["reason"] == LEFT
        waited = o["limit_price"] is not None or o["stop_price"] is not None or o["status"] == "refused" or paid
        if not waited or o["status"] not in ("filled", "refused", "ended") or o["at"][:10] < since:
            continue
        at, symbol = datetime.fromisoformat(o["at"]), o["symbol"]
        if o["status"] == "filled" and at - datetime.fromisoformat(o["placed"]) < timedelta(minutes=1) and not paid:
            continue  # the page has just said so
        when = f"{at:%b} {at.day} at {at:%I:%M %p} New York time".replace(" at 0", " at ")
        what = "bought" if o["side"] == "buy" else "sold"
        title, text = (
            f"Practice: {symbol} order not done",
            f"Your practice order to {o['side']} {symbol} ended. {o['reason']}",
        )
        if paid:
            title, text = f"Practice: {symbol} no longer trades", _news([o], at)[0]
        elif o["status"] == "filled":
            title = f"Practice: {what} {symbol}"
            size = f"{o['filled']:,.4f}".rstrip("0").rstrip(".")
            by = f"Your {o['reason'] or 'order'} {what} {size} {symbol}"
            text = f"{by} at ${o['price']:,.2f} on {when}, with pretend money."
        found = {"id": f"order {o['id']} {o['placed']}", "symbol": symbol, "kind": "order", "at": o["at"]}
        out.append(found | {"title": title, "text": text})
    return out


# --- The account ----------------------------------------------------------------------------------


def _pay_out(found: dict[str, dict | None], rule: int | None) -> bool:
    """Turns shares of companies that left the market into cash, as a takeover does. Otherwise they stay forever."""
    left = [f["row"] for f in found.values() if f and f["row"]["left"] and f["row"]["shares"]]
    if not left:
        return False
    at = _now().astimezone(market.NY).isoformat(timespec="seconds")
    with LOCK, closing(_connect()) as con, con:
        for row in left:
            if [o["reason"] for o in orders("filled", rule) if o["symbol"] == row["symbol"]][-1] == LEFT:
                continue  # another page did it at the same moment
            order = {"symbol": row["symbol"], "side": "sell", "shares": row["shares"], "placed": at}
            sold = _save(con, order, rule)
            con.execute(
                f"UPDATE {_table(rule)} SET status='filled', at=?, price=?, filled=?, reason=? WHERE id=?",
                (at, row["price"], row["shares"], LEFT, sold),
            )
    return True


def _moved_along() -> bool:
    """Whether what seems to have left the market only changed its ticker."""
    try:
        return bool(renamed.follow())
    except Exception:
        log.warning("Changed tickers could not be looked up", exc_info=True)
        return False


def _news(done: list[dict], now: datetime) -> list[str]:
    """What happened by itself lately."""
    since = (now - RECENT).isoformat()
    return [
        f"{o['symbol']} no longer trades. You were paid ${o['price']:,.2f} a share, the last price MMI knows."
        for o in done
        if o["reason"] == LEFT and o["at"] >= since
    ]


def same_money_in_fund(began: dict, now: datetime) -> pd.Series:
    """The same payments, put in an S&P 500 fund: the first as the account was opened, others at an opening."""
    fund = portfolio.MARKET[0]
    quote = _quote(fund)
    first = began["started"].astimezone(market.NY).date()
    bars = market.daily(fund, 5, True)
    adjusted = market.closes_to_now(bars["Close"], quote["price"], quote["price_time"])
    plain = market.closes_to_now(market.daily(fund, 5, False)["Close"], quote["price"], quote["price_time"])
    past = adjusted.index[adjusted.index <= pd.Timestamp(first)][-1]
    # The first day only counts from the price at the time. Later days follow the fund with its dividends.
    start_at = adjusted[past] * began["fund_price"] / plain[past]
    value = (began["paid"][0][1] * adjusted / start_at)[adjusted.index >= past]
    for at, amount in began["paid"][1:]:
        day = pd.Timestamp(at.astimezone(market.NY).date())
        opened = bars["Open"].get(day, quote["price"])  # the daily prices can lack today
        value += (amount * adjusted / opened).where(adjusted.index >= day, 0.0).reindex(value.index)
    return value


def view(rule: int | None = None) -> dict:
    began = account(rule)
    if began is None:
        return {"started": None}
    settle(rule=rule)
    now = _now()
    everything = orders(rule=rule)
    waiting = [_today(o) for o in everything if o["status"] == "waiting"]
    done = trades(rule)
    found = portfolio.work_out(done, _quote, True)
    if any(f and f["row"]["left"] and f["row"]["shares"] for f in found.values()) and _moved_along():
        everything, done = orders(rule=rule), trades(rule)
        waiting = [_today(o) for o in everything if o["status"] == "waiting"]
        found = portfolio.work_out(done, _quote, True)
    if _pay_out(found, rule):
        everything, done = orders(rule=rule), trades(rule)
        waiting = [_today(o) for o in everything if o["status"] == "waiting"]
        found = portfolio.work_out(done, _quote, True)
    cash = money_left(found, rule)
    out = portfolio.overview(found, max(0.0, cash))
    out["notes"] = renamed.told({t["symbol"] for t in done}) + _news(everything, now) + out["notes"]
    complete = out.pop("complete")
    try:
        free = max(0.0, cash - _held_back(waiting))
    except market.DataUnavailable:
        free = None
    out |= {
        "started": began["started"].isoformat(),
        "start": began["cash"],
        "cash": cash,
        "free": free,
        "interest": _interest(began, found, now, rule),
        "open": market.is_open(now),
        "opens": market.next_open(now).isoformat(),
        "waiting": waiting,
        "failed": [o for o in everything if o["status"] in ("refused", "ended")][-5:][::-1],
        "trades": sorted(done, key=lambda t: t["at"], reverse=True),
        "total": None,
        "market": None,
        "curve": [],
    }
    if not complete:
        return out
    paid = [(at.astimezone(market.NY).date(), amount) for at, amount in began["paid"]]
    first = paid[0][0]
    value = sum(r["value"] for r in out["holdings"]) + cash
    parts = [f for f in found.values() if f]
    out["total"] = {
        "value": value,
        "day_change": sum(f["day_change"] for f in parts),
        "gain": value - began["cash"],
        "dividends": sum(r["dividends"] for r in [*out["holdings"], *out["sold"]]),
        "yearly": portfolio.yearly_return([(d, -a) for d, a in paid], value, now.date()),
        "since": first.isoformat(),
    }
    try:
        fund = same_money_in_fund(began, now)
    except Exception:
        log.warning("No index to compare with", exc_info=True)
        return out
    out["market"] = {
        "name": portfolio.MARKET[1],
        "value": float(fund.iloc[-1]),
        "yearly": portfolio.yearly_return([(d, -a) for d, a in paid], float(fund.iloc[-1]), now.date()),
    }
    days = fund.index[fund.index >= pd.Timestamp(first)]
    flows = pd.Series(0.0, index=days)
    for day, amount in [*_flows(found, rule), *paid[1:]]:
        at = min(days.searchsorted(pd.Timestamp(day)), len(days) - 1)
        if at >= 0:
            flows.iloc[at] += amount
    mine = paid[0][1] + flows.cumsum()
    if found:
        mine += portfolio.daily_value(found).reindex(days).ffill().fillna(0)
    out["curve"] = [
        {"date": d.date().isoformat(), "value": round(float(v), 2), "market": round(float(fund[d]), 2)}
        for d, v in mine.items()
    ]
    return out
