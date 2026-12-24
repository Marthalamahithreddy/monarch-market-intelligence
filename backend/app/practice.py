"""Practice trading: pretend money, real prices, and the same sums as the real portfolio.

Nothing here can reach a broker. An order gets the first real price after it was placed:
  - while the market is open, the latest price, or the next one if that is out of date;
  - while it is closed, the opening price of the next trading day, whatever the user saw the evening before;
  - with a limit, the first time the price goes past the limit.
Orders are filled whenever the account is opened, from the prices of the time, so the app need not be running.

Each rule being practised (see rules.py) has an account of its own, which works the same way. `rule` says which one is
meant, and None is the user's own practice account. The two are kept in separate tables.
"""

import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta

import pandas as pd

from . import market, portfolio, watchlist
from .config import DATA
from .financials import split_factor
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
FIELDS += ("reason",)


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


# --- What an order gets ---------------------------------------------------------------------------


def half_gap(cap: float | None, fund: bool) -> float:
    if fund:
        return GAPS[0][1]
    return next(gap for least, gap in GAPS if (cap or 0) >= least)


def _gap_of(symbol: str) -> float:
    try:
        quote = market.quotes().get(symbol)
        if quote and quote.get("marketCap"):
            return half_gap(quote["marketCap"], False)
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


def match(order: dict, steps: pd.DataFrame, gap: float) -> tuple[datetime, float] | None:
    """When an order trades, and at what price. None while it waits."""
    limit, buying = order["limit_price"], order["side"] == "buy"
    for at, step in steps.iterrows():
        first = deal(float(step["Open"]), order["side"], gap)
        if limit is None:
            return at.to_pydatetime(), first
        if first <= limit if buying else first >= limit:  # it opened past the limit, so the price is better
            return at.to_pydatetime(), first
        # Touching the limit is not enough: others may have been ahead in the queue.
        if step["Low"] < limit if buying else step["High"] > limit:
            return at.to_pydatetime(), limit
    return None


def _try(order: dict, now: datetime) -> dict | None:
    """What happened to a waiting order: filled, run out, or None if it still waits."""
    symbol, placed = order["symbol"], datetime.fromisoformat(order["placed"])
    gap = _gap_of(symbol)
    if market.is_open(placed) and market.is_open(now) and (now - placed).total_seconds() < FRESH:
        quote = market.live(symbol)
        if now.timestamp() - quote["price_time"] < FRESH:
            price, limit = deal(quote["price"], order["side"], gap), order["limit_price"]
            if limit is None or (price <= limit if order["side"] == "buy" else price >= limit):
                return {"status": "filled", "at": now.astimezone(market.NY), "price": price, "ratio": 1.0}
    ends = placed + GOOD_FOR
    if market.next_open(placed) <= now or market.is_open(placed):  # there has been trading since
        # Yahoo shows past prices in today's shares. The order, and its limit, are in the shares of its own day.
        splits = portfolio._history(symbol, placed.date())["splits"]
        since = split_factor(splits, placed.date())
        found = match(order, prices_after(symbol, placed, now, ends) * since, gap)
        if found:
            at, price = found
            ratio = since / split_factor(splits, at.date())  # a split while it waited changes the order too
            return {"status": "filled", "at": at, "price": price / ratio, "ratio": ratio}
    if order["limit_price"] is not None and now > ends:
        return {"status": "ended", "at": ends, "reason": "The price never reached your limit in 90 days."}
    return None


def settle(now: datetime | None = None, rule: int | None = None) -> None:
    """Fill every waiting order that would have traded by now, in the order it would have happened."""
    now = now or _now()
    with LOCK:
        waiting = orders("waiting", rule)
        if not waiting:
            return

        def one(order: dict) -> dict | None:
            try:
                return _try(order, now)
            except Exception:
                log.warning("Could not check practice order %s", order["id"], exc_info=True)
                return None

        with ThreadPoolExecutor(4) as pool:
            results = [(r, o) for o, r in zip(waiting, pool.map(one, waiting), strict=True) if r]
        for result, order in sorted(results, key=lambda x: (x[0]["at"], x[1]["id"])):
            _finish(order, result, rule)


def _finish(order: dict, result: dict, rule: int | None) -> None:
    """Record what became of an order. A purchase the money no longer covers is refused, as a broker would."""
    at = result["at"].astimezone(market.NY).isoformat(timespec="seconds")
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
            owned = _owned(found, order["symbol"])
            if shares > owned + portfolio.DUST:
                result = {"status": "refused", "reason": f"You had {owned:g} shares left to sell."}
            shares = min(shares, owned) if owned - shares < portfolio.DUST else shares
    values = (result["status"], at, result.get("price"), result.get("reason"), order["id"])
    with closing(_connect()) as con, con:
        con.execute(f"UPDATE {_table(rule)} SET status=?, at=?, price=?, reason=? WHERE id=?", values)
        if result["status"] == "filled":
            con.execute(f"UPDATE {_table(rule)} SET filled=? WHERE id=?", (shares, order["id"]))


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
    """Money in and out of stocks. For a stock without a price, the trades alone: its dividends are not known."""
    known = [x for f in found.values() if f for x in f["flows"]]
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
    waiting = orders("waiting", rule)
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
) -> dict:
    """Place an order and return it. While the market is open it is usually filled at once."""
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
    if not all(v is None or 0 < v < 1e9 for v in (shares, dollars, limit)):
        raise BadTrade("Amounts must be above zero.")
    with LOCK:
        now = ticket(symbol, rule)
        if side == "sell":
            if shares > now["owned"] + portfolio.DUST:
                have = f"{now['owned']:.4f}".rstrip("0").rstrip(".")
                raise BadTrade(f"You have {have} {symbol} shares to sell." if now["owned"] else f"You own no {symbol}.")
        else:
            cost = dollars or shares * (limit or now["buy"])
            if cost < 1:
                raise BadTrade("The smallest purchase is $1.")
            if cost > now["free"] + CENT:
                raise BadTrade(f"That costs about ${cost:,.2f}, and you have ${now['free']:,.2f} to spend.")
        if len(orders("waiting", rule)) >= WAITING:
            raise BadTrade(f"Up to {WAITING} orders can wait at once. Cancel one first.")
        placed = _now()
        with closing(_connect()) as con, con:
            values = (symbol, side, shares, dollars, limit, placed.isoformat(timespec="seconds"))
            names = "symbol, side, shares, dollars, limit_price, placed"
            if rule is not None:
                names, values = f"{names}, rule", (*values, rule)
            marks = ", ".join("?" * len(values))
            new = con.execute(f"INSERT INTO {_table(rule)} ({names}) VALUES ({marks})", values).lastrowid
        settle(rule=rule)
        return next(o for o in orders(rule=rule) if o["id"] == new)


def cancel(order_id: int, rule: int | None = None) -> bool:
    """False if it is no longer waiting, for example because it traded first."""
    settle(rule=rule)
    if order_id not in {o["id"] for o in orders("waiting", rule)}:
        return False
    at = _now().isoformat(timespec="seconds")
    with LOCK, closing(_connect()) as con, con:
        change = f"UPDATE {_table(rule)} SET status='cancelled', at=? WHERE id=? AND status='waiting'"
        done = con.execute(change, (at, order_id))
        return done.rowcount > 0


# --- The account ----------------------------------------------------------------------------------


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
    waiting = [o for o in everything if o["status"] == "waiting"]
    done = trades(rule)
    found = portfolio.work_out(done, _quote, True)
    cash = money_left(found, rule)
    out = portfolio.overview(found, max(0.0, cash))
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
