"""The user's own trades: what they are worth, and how they did against an index fund.

Trades are kept in a file on this computer. Only tickers are sent out, to look up prices.
"""

import csv
import io
import logging
import math
import re
import sqlite3
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta

import pandas as pd

from . import departed, inflation, market, renamed, tables, watchlist
from .cache import ttl_cache
from .config import DATA
from .financials import split_factor, undo_spin_offs
from .screener import clean
from .spun import divide

log = logging.getLogger(__name__)
DB = DATA / "portfolio.db"
MARKET = ("SPY", "an S&P 500 fund")
# Funds that follow an index, because an index itself pays no dividends.
AGAINST = {"sp500": MARKET, "nasdaq": ("QQQ", "a NASDAQ-100 fund"), "dow": ("DIA", "a Dow Jones fund")}
LIMIT = 5000
DUST = 1e-4  # shares. Brokers round fractional shares, so a sale can exceed the total by a hair
SYMBOL = re.compile(r"[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,3})?")
# Not shares, but Yahoo has a daily price for them. BTC and ETH alone are the tickers of two funds.
OTHERS = {"BTC-USD": ("Bitcoin", "crypto"), "ETH-USD": ("Ether", "crypto"), "GC=F": ("Gold", "gold")}
COINS = {"BTC": "BTC-USD", "ETH": "ETH-USD"}
# The tickers of US money-market funds end in XX. A share is always $1, and Yahoo has no long history.
MONEY_MARKET = re.compile(r"[A-Z]{3}XX")
FIELDS = ("symbol", "day", "side", "shares", "price", "fee")
# For shares received in a spin-off: the company they came from, and the part of its cost that went with them.
RECEIVED = ("source", "part")


class BadTrade(Exception):
    """A trade that cannot be right. The message says why."""


def kind(symbol: str) -> str:
    """ "share" for a stock or fund, "crypto" or "gold"."""
    return OTHERS[symbol][1] if symbol in OTHERS else "share"


def called(symbol: str) -> str:
    return OTHERS[symbol][0] if symbol in OTHERS else symbol


def dust(symbol: str) -> float:
    """An amount too small to count. A ten-thousandth of a bitcoin is worth several dollars."""
    return 1e-8 if kind(symbol) == "crypto" else DUST


# --- Saved trades ---------------------------------------------------------------------------------


def _plain(day: str | date) -> str:
    day = date.fromisoformat(str(day))
    return f"{day:%b} {day.day}, {day.year}"


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS trades (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, day TEXT NOT NULL,
           side TEXT NOT NULL, shares REAL NOT NULL, price REAL NOT NULL, fee REAL NOT NULL)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, name TEXT NOT NULL, owner TEXT NOT NULL,
           retirement INTEGER NOT NULL)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS moves (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, day TEXT NOT NULL,
           shares REAL NOT NULL, source INTEGER NOT NULL, target INTEGER NOT NULL)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS own (id INTEGER PRIMARY KEY, account INTEGER NOT NULL, kind TEXT NOT NULL,
           name TEXT NOT NULL, value REAL NOT NULL, day TEXT NOT NULL)"""
    )
    con.execute("CREATE TABLE IF NOT EXISTS mix (kind TEXT PRIMARY KEY, percent REAL NOT NULL)")
    con.execute(
        """CREATE TABLE IF NOT EXISTS goals (id INTEGER PRIMARY KEY, name TEXT NOT NULL, amount REAL NOT NULL,
           until TEXT NOT NULL, monthly REAL NOT NULL, stocks REAL NOT NULL, counts TEXT NOT NULL,
           saved REAL NOT NULL, noted TEXT, began TEXT, first REAL)"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS regular (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, account INTEGER NOT NULL,
           amount REAL NOT NULL, every TEXT NOT NULL, since TEXT NOT NULL, done TEXT NOT NULL)"""
    )
    _bring_up_to_date(con)
    return con


def _bring_up_to_date(con: sqlite3.Connection) -> None:
    """Trades from before there were accounts all go into the first one. The first goals had no starting point."""
    newer = {"trades": {"account": "INTEGER NOT NULL DEFAULT 1", "source": "TEXT", "part": "REAL"}}
    newer["goals"] = {"noted": "TEXT", "began": "TEXT", "first": "REAL"}
    newer["goals"] |= dict.fromkeys(("fee", "tax", "bonds", "rise"), "REAL NOT NULL DEFAULT 0")
    newer["goals"]["sums"] = "TEXT NOT NULL DEFAULT '[]'"
    for table, columns in newer.items():
        there = {c[1] for c in con.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name in there:
                continue
            try:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc):  # the background alert check did it at the same moment
                    raise
    if not con.execute("SELECT 1 FROM accounts").fetchone():
        with con:
            con.execute("INSERT OR IGNORE INTO accounts VALUES (1, 'My account', '', 0)")


def saved() -> list[dict]:
    names = ("id", *FIELDS, *RECEIVED, "account")
    with closing(connect()) as con:
        rows = con.execute(f"SELECT {', '.join(names)} FROM trades ORDER BY day, side, id").fetchall()
    return [dict(zip(names, r, strict=True)) for r in rows]


def moves() -> list[dict]:
    """Shares that went from one account to another. They are neither bought nor sold."""
    names = ("id", "symbol", "day", "shares", "source", "target")
    with closing(connect()) as con:
        rows = con.execute(f"SELECT {', '.join(names)} FROM moves ORDER BY day, id").fetchall()
    return [dict(zip(names, r, strict=True)) for r in rows]


def names() -> dict[int, str]:
    with closing(connect()) as con:
        return dict(con.execute("SELECT id, name FROM accounts ORDER BY id").fetchall())


def symbols() -> list[str]:
    """Stocks and funds ever traded."""
    return sorted({t["symbol"] for t in saved() if kind(t["symbol"]) == "share"})


def tidy(trade: dict) -> dict:
    """The trade in a standard form, or BadTrade."""
    symbol = str(trade["symbol"]).strip().upper().replace(".", "-")
    if MONEY_MARKET.fullmatch(symbol):
        raise BadTrade(f"{symbol} is a money-market fund, which counts as cash. Add it under Cash and other things.")
    if symbol not in OTHERS and symbol.endswith("-USD"):
        raise BadTrade("Of the coins, MMI has prices for Bitcoin and Ether. Add others under Cash and other things.")
    if symbol not in OTHERS and not SYMBOL.fullmatch(symbol):
        raise BadTrade(f"{symbol or 'A blank name'} is not a US ticker.")
    day = trade["day"]
    if not date(1980, 1, 1) <= day <= datetime.now(market.NY).date():
        raise BadTrade(f"{_plain(day)} is not a possible trade date.")
    shares, price, fee = (float(trade[k] or 0) for k in ("shares", "price", "fee"))
    if not (math.isfinite(shares + price + fee) and shares > 0 and price > 0 and fee >= 0):
        raise BadTrade("Shares and price must be above zero.")
    source, part = (
        str(trade.get("source") or "").strip().upper().replace(".", "-") or None,
        float(trade.get("part") or 0),
    )
    if source and not (SYMBOL.fullmatch(source) and source != symbol and trade["side"] == "buy" and 0 < part < 1):
        raise BadTrade("What these shares were split off from cannot be right.")
    return {"symbol": symbol, "day": day.isoformat(), "side": trade["side"], "shares": shares, "price": price} | {
        "fee": fee,
        "source": source,
        "part": part if source else None,
    }


def add(new: list[dict], account: int | None = None, instead_of: int | None = None) -> None:
    """Save trades, unless together with the saved ones they would sell shares that the account never had."""
    known = names()
    account = next(iter(known)) if account is None else account
    if account not in known:
        raise BadTrade("That account no longer exists.")
    before = [t for t in saved() if t["id"] != instead_of]
    new = [{"source": None, "part": None, **t, "account": account} for t in new]
    if len(before) + len(new) > LIMIT:
        raise BadTrade(f"A portfolio holds up to {LIMIT} trades.")
    for symbol in {t["symbol"] for t in new}:
        check_sales(symbol, [t for t in [*before, *new] if t["symbol"] == symbol])
    fields = (*FIELDS, *RECEIVED, "account")
    with closing(connect()) as con, con:
        con.execute("DELETE FROM trades WHERE id=?", (instead_of,))
        con.executemany(f"INSERT INTO trades ({', '.join(fields)}) VALUES (:{', :'.join(fields)})", new)


def change(new: dict[int, dict]) -> None:
    """Other shares and prices for some saved trades, unless a sale would no longer fit."""
    trades = [{**t, **new.get(t["id"], {})} for t in saved()]
    for symbol in {t["symbol"] for t in trades if t["id"] in new}:
        check_sales(symbol, [t for t in trades if t["symbol"] == symbol])
    with closing(connect()) as con, con:
        rows = [(t["shares"], t["price"], t["id"]) for t in trades if t["id"] in new]
        con.executemany("UPDATE trades SET shares=?, price=? WHERE id=?", rows)


def delete(trade_id: int) -> bool:
    trades = saved()
    gone = next((t for t in trades if t["id"] == trade_id), None)
    if gone is None:
        return False
    check_sales(gone["symbol"], [t for t in trades if t["symbol"] == gone["symbol"] and t["id"] != trade_id])
    with closing(connect()) as con, con:
        con.execute("DELETE FROM trades WHERE id=?", (trade_id,))
    return True


def delete_all(accounts: set[int] | None = None) -> None:
    """Every trade, or those of some accounts, unless shares from them were moved to an account that stays."""
    going = set(names()) if accounts is None else accounts
    stay = [t for t in saved() if t["account"] not in going]
    left = [m for m in moves() if not {m["source"], m["target"]} <= going]
    for symbol in {m["symbol"] for m in left}:
        check_sales(symbol, [t for t in stay if t["symbol"] == symbol], [m for m in left if m["symbol"] == symbol])
    with closing(connect()) as con, con:
        con.executemany("DELETE FROM trades WHERE account=?", [(a,) for a in going])
        con.executemany("DELETE FROM moves WHERE source=? AND target=?", [(a, b) for a in going for b in going])
        con.executemany("DELETE FROM regular WHERE account=?", [(a,) for a in going])


def delete_stock(symbol: str, accounts: set[int]) -> bool:
    """Every trade in one stock, as if it had never been there, and the shares received for holding it."""
    trades = saved()
    moved = [m for m in moves() if m["symbol"] == symbol]
    if any((m["source"] in accounts) != (m["target"] in accounts) for m in moved):
        raise BadTrade(
            f"Some {called(symbol)} was moved between accounts. Under Show, choose Everything together, then remove it."
        )
    gone = {t["id"] for t in trades if t["symbol"] == symbol and t["account"] in accounts}
    if not gone:
        return False
    alone, news = {symbol}, True  # what these accounts no longer have at all
    while news:
        received = [t for t in trades if t.get("source") in alone and t["account"] in accounts and t["id"] not in gone]
        gone |= {t["id"] for t in received}
        left = {t["symbol"] for t in trades if t["id"] not in gone and t["account"] in accounts}
        news = {t["symbol"] for t in received} - left - alone
        alone |= news
    stay = [t for t in trades if t["id"] not in gone]
    for other in {t["symbol"] for t in trades if t["id"] in gone} - {symbol}:
        try:
            check_sales(other, [t for t in stay if t["symbol"] == other])
        except BadTrade:
            raise BadTrade(
                f"You sold or moved {called(other)} that came from {called(symbol)}. Remove {called(other)} first."
            ) from None
    with closing(connect()) as con, con:
        con.executemany("DELETE FROM trades WHERE id=?", [(i,) for i in gone])
        con.executemany("DELETE FROM moves WHERE id=?", [(m["id"],) for m in moved if m["source"] in accounts])
        con.executemany("DELETE FROM regular WHERE symbol=? AND account=?", [(symbol, a) for a in accounts])
    return True


# --- Reading a broker's file ----------------------------------------------------------------------

COLUMNS = {
    "day": {"date", "trade date", "activity date", "run date", "transaction date", "date/time", "transactiondate"},
    "symbol": {"symbol", "ticker", "instrument", "stock"},
    "side": {"side", "type", "action", "trans code", "transaction type", "buy/sell", "activity type", "transaction"}
    | {"transactiontype"},
    "shares": {"shares", "quantity", "qty", "units", "filled qty"},
    "price": {"price", "price per share", "trade price", "avg price", "average price", "fill price"}
    | {"share price", "t. price"},
    "fee": {"fee", "fees", "commission", "fees & comm", "commission/fees", "commissions"}
    | {"commission fees", "commissions and fees", "comm/fee"},
    "currency": {"currency", "currencyprimary"},
    # Only in a copy that MMI made.
    "source": {"split off from"},
    "part": {"part of cost"},
}


def _amount(text: str) -> float:
    """$1,234.50 or (1,234.50), as a number."""
    text = text.strip()
    value = float(re.sub(r"[$,()\s]", "", text) or 0)
    return -abs(value) if text.startswith("(") else value


def _day_first(texts: list[str]) -> bool:
    """Whether 03/04/2025 in this file means 3 April. Only a day above 12 can tell; otherwise assume the US order."""
    parts = [m for t in texts if (m := re.match(r"(\d{1,2})[/-](\d{1,2})[/-]\d", t))]
    first, second = any(int(m[1]) > 12 for m in parts), any(int(m[2]) > 12 for m in parts)
    if first and second:
        raise BadTrade("The file mixes two date orders. Use dates like 2025-04-03.")
    return first


def _day(text: str, day_first: bool) -> date:
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text):
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})\b", text)
    if not m:
        raise ValueError
    a, b, year = int(m[1]), int(m[2]), int(m[3])
    return date(year + 2000 if year < 100 else year, *((b, a) if day_first else (a, b)))


def _side(text: str, shares: float) -> str | None:
    text = text.lower()
    if re.search(r"\b(short|open|close|bto|stc|sto|btc|assigned|expired)\b", text):
        return None  # short sales and options
    if re.search(r"\b(sell|sold|sale)\b", text):
        return "sell"
    if re.search(r"\b(buy|bought|purchased?|reinvest shares|reinvestment)\b", text):
        return "buy"
    return None if text.strip() else ("sell" if shares < 0 else "buy")


def _columns(lines: list[list[str]]) -> tuple[int, dict[str, list[int]]] | None:
    """The line with the column names, and where each column is. Brokers often put a title above it."""
    for start, row in enumerate(lines[:40], 1):
        names = [re.sub(r"\s*\(.*\)|[.*]$", "", c.strip().lower()).strip() for c in row]
        where = {field: [i for i, n in enumerate(names) if n in known] for field, known in COLUMNS.items()}
        if all(where[f] for f in ("day", "symbol", "shares", "price")):
            return start, where
    return None


def read_rows(lines: list[list[str]]) -> tuple[list[dict], list[str]]:
    """Trades in a broker's table, each with its line, and a message for the lines left out."""
    found = _columns(lines)
    if found is None:
        raise BadTrade("One row must name the columns: date, symbol, side, shares and price.")
    start, where = found

    def cell(row: list[str], field: str) -> str:
        return next((row[i].strip() for i in where[field] if i < len(row) and row[i].strip()), "")

    body = [(n, row) for n, row in enumerate(lines[start:], start + 1) if cell(row, "day") and cell(row, "symbol")]
    days = [cell(row, "day") for _, row in body]
    day_first = _day_first(days)
    if day_first and any(re.match(r"\d{4}-", d) for d in days):
        # Excel turns 03/04 into a date in its own order, and leaves 25/04 as text.
        raise BadTrade("The file mixes two kinds of dates, so some may be wrong. Use dates like 2025-04-03.")
    trades, problems, other, foreign, cash = [], [], 0, 0, set()
    for n, row in body:
        try:
            shares = _amount(cell(row, "shares"))
            said = " ".join(row[i] for i in where["side"] if i < len(row))
            side = _side(said, shares)
            if side is None or not shares or (not cell(row, "price") and not said.strip()):
                other += 1
                continue
            if cell(row, "currency").upper() not in ("", "USD"):
                foreign += 1
                continue
            if MONEY_MARKET.fullmatch(cell(row, "symbol").upper()):
                cash.add(cell(row, "symbol").upper())
                continue
            if not cell(row, "price"):
                raise BadTrade("it has no price.")
            fee = sum(abs(_amount(row[i])) for i in where["fee"] if i < len(row))
            trade = {"symbol": cell(row, "symbol"), "side": side, "shares": abs(shares), "fee": fee}
            trade |= {"source": cell(row, "source") or None, "part": _amount(cell(row, "part"))}
            trade |= {"day": _day(cell(row, "day"), day_first), "price": _amount(cell(row, "price"))}
            trades.append(tidy(trade) | {"line": n})
        except ValueError:
            problems.append(f"Line {n}: a date or number could not be read.")
        except BadTrade as exc:
            problems.append(f"Line {n}: {exc}")
    if other:
        lines_are = "1 line is" if other == 1 else f"{other} lines are"
        problems.append(f"{lines_are} not a purchase or sale of shares, such as a dividend, a transfer or an option.")
    if foreign:
        problems.append(f"{foreign} {'trade is' if foreign == 1 else 'trades are'} not in US dollars.")
    if cash:
        problems.append(
            f"{', '.join(sorted(cash))}: a money-market fund counts as cash. Add what you have "
            "in it under Cash and other things."
        )
    return trades, problems


def as_csv(trades: list[dict]) -> str:
    """Trades in a form that look() takes back."""
    out = io.StringIO()
    write = csv.writer(out, lineterminator="\n")
    names, more = ["date", "symbol", "side", "shares", "price", "fee"], ()
    if any(t["source"] for t in trades):
        names, more = [*names, "split off from", "part of cost"], RECEIVED
    write.writerow(names)
    write.writerows([t[k] for k in (*("day", *(f for f in FIELDS if f != "day")), *more)] for t in trades)
    return out.getvalue()


def _exact(t: dict) -> tuple:
    return tuple(round(t[f], 8) if isinstance(t[f], float) else t[f] for f in FIELDS[:-1])


def _alike(a: dict, b: dict) -> bool:
    """Whether one of these may be the other with rounded figures, or with the day the money moved."""
    days = abs((date.fromisoformat(a["day"]) - date.fromisoformat(b["day"])).days)
    near = lambda f: abs(a[f] - b[f]) <= 0.01 * max(a[f], b[f])  # noqa: E731
    return (a["symbol"], a["side"]) == (b["symbol"], b["side"]) and days <= 4 and near("shares") and near("price")


def _odd(t: dict, history: dict) -> str | None:
    """What makes the date or price of a trade look wrong."""
    day, index = pd.Timestamp(t["day"]), history["close"].index
    if not len(index) or not index[0] <= day <= index[-1]:
        return None
    if day not in index:
        return "The market was closed that day."
    now = in_todays_shares(t, history["splits"])
    back = now["price"] and t["price"] / now["price"]  # to the shares of that day
    low, high = float(history["low"][day]), float(history["high"][day])
    if 0.8 * low <= now["price"] <= 1.2 * high:
        return None
    return f"The market price was ${low * back:,.2f} to ${high * back:,.2f} that day."


def on_day(trade: dict) -> dict:
    """What the market paid that day, in the shares of that day, and `why` a trade looks wrong. Nothing is saved."""
    history = own_history(trade["symbol"], date.fromisoformat(trade["day"]))
    if history.get("left"):
        new = renamed.today_as(trade["symbol"], [trade])
        if not new:
            return {"day": None, "why": f"{_no_prices(trade['symbol'], history)} Check the ticker and the date."}
        why = f"{trade['symbol']} trades as {new} now, so MMI saves it under {new}."
        return on_day({**trade, "symbol": new}) | {"why": why}
    day, index = pd.Timestamp(trade["day"]), history["close"].index
    if not len(index) or not index[0] <= day <= index[-1]:
        return {"day": None, "why": None}
    factor = split_factor(history["splits"], day.date())
    at = index[index <= day][-1]
    prices = {k: float(history[k][at]) * factor for k in ("low", "high", "close")}
    why = _odd(trade, history)
    if at != day and (far := _odd({**trade, "day": at.date().isoformat()}, history)):
        why = f"{why} {far.replace('that day', f'on {_plain(at.date())}')}"
    return {"day": at.date().isoformat(), "closed": at != day, "why": why, **prices}


def _coins(trades: list[dict]) -> None:
    """Some files call Bitcoin BTC, like the fund of that name. The price of the day tells which it is."""
    for t in (t for t in trades if t["symbol"] in COINS):
        try:
            close = _history(COINS[t["symbol"]], date.fromisoformat(t["day"]))["close"]
        except market.DataUnavailable:
            continue
        there = close[close.index <= pd.Timestamp(t["day"])]
        if len(there) and 0.7 * there.iloc[-1] <= t["price"] <= 1.3 * there.iloc[-1]:
            t["symbol"] = COINS[t["symbol"]]


def look(data: bytes, account: int | None = None, sheet: str | None = None) -> dict:
    """The trades in a file, and which of them to add to an account. Nothing is saved.

    Each trade says `add`, a suggestion the user can change, and `why` if it needs a look. `kind` is "same" for one
    already saved, "near" for one much like a saved one, "short" for a sale of more shares than there were, else "new".
    """
    book = tables.read(data)
    sheets = [name for name, lines in book.items() if _columns(lines)]
    sheet = sheet if sheet in sheets else next(iter(sheets), next(iter(book), None))
    trades, problems = read_rows(book.get(sheet, []))
    _coins(trades)
    before = saved()
    account = next(iter(names())) if account is None else account
    mine = [t for t in before if t["account"] == account]
    others = Counter(_exact(t) for t in before if t["account"] != account)

    histories: dict[str, dict | None] = {}

    def known(symbol: str) -> None:
        try:
            histories[symbol] = own_history(
                symbol, min(date.fromisoformat(t["day"]) for t in trades if t["symbol"] == symbol)
            )
        except market.DataUnavailable:
            histories[symbol] = None

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(known, sorted({t["symbol"] for t in trades})))
    problems += [
        f"{called(s)}: no prices were found, so its trades are left out." for s, h in sorted(histories.items()) if not h
    ]
    trades = [t for t in trades if histories[t["symbol"]]]
    for symbol in [s for s, h in histories.items() if h and h.get("left")]:
        begins = histories[symbol].get("begins")
        old = [t for t in trades if t["symbol"] == symbol and (not begins or t["day"] < begins.isoformat())]
        if new := renamed.today_as(symbol, old):
            histories[new] = own_history(new, min(date.fromisoformat(t["day"]) for t in old))
            for t in old:
                t["symbol"] = new
            problems.append(f"{symbol} trades as {new} now, so its trades are listed under {new}.")

    # Exact matches first, so that a near one is only looked for among the trades that are left.
    left: dict[tuple, list[dict]] = {}
    for t in mine:
        left.setdefault(_exact(t), []).append(t)
    seen: Counter = Counter()
    for t in trades:
        key = _exact(t)
        history = histories[t["symbol"]]
        why = _no_prices(t["symbol"], history) if history.get("left") else _odd(t, history)
        t |= {"kind": "new", "add": True, "why": why}
        if left.get(key):
            left[key].pop()
            t |= {"kind": "same", "add": False, "why": None}
            continue
        seen[key] += 1
        if seen[key] > 1 and not t["why"]:
            t["why"] = "The same as another line. Brokers list an order filled in parts like this."
    rest: dict[str, list[dict]] = {}
    for t in (t for same in left.values() for t in same):
        rest.setdefault(t["symbol"], []).append(t)
    for t in (t for t in trades if t["kind"] == "new"):
        twin = next((x for x in rest.get(t["symbol"], []) if _alike(t, x)), None)
        if twin:
            rest[t["symbol"]].remove(twin)
            why = f"Much like one you saved: {_plain(twin['day'])}, {twin['shares']:,.10g} at ${twin['price']:,.2f}."
            t |= {"kind": "near", "add": False, "why": why}

    # A file that starts after the first purchase would otherwise stop all its other trades from being saved.
    for symbol in sorted({t["symbol"] for t in trades if t["add"]}):
        new = [t for t in trades if t["symbol"] == symbol and t["add"]]
        try:
            check_sales(symbol, [t for t in before if t["symbol"] == symbol] + [{**t, "account": account} for t in new])
        except BadTrade as exc:
            problems.append(str(exc))
            for t in new:
                t |= {"kind": "short", "add": False, "why": f"Some {called(symbol)} purchases are missing."}
        except market.DataUnavailable:
            log.warning("The sales of %s could not be checked", symbol)
    elsewhere = sum((Counter(_exact(t) for t in trades if t["add"]) & others).values())
    return {"trades": trades, "problems": problems, "sheets": sheets, "sheet": sheet, "elsewhere": elsewhere}


# --- Prices, splits and dividends -----------------------------------------------------------------


def _as_paid(dividends: pd.Series, real: pd.Series, after: pd.Series) -> pd.Series:
    """Dividends as the company paid them, in today's shares.

    Yahoo lowers the ones before a spin-off by its ratio, but not for every company: AT&T's keep the
    true amount. A true amount is a round number of cents, and a lowered one is not.
    """
    dividends = dividends[dividends > 0]
    raised = dividends * after.reindex(dividends.index)
    changed = dividends[raised != dividends]
    if changed.empty:
        return raised
    then = pd.Series([split_factor(real, d.date()) for d in changed.index], index=changed.index)
    off = lambda paid: float((paid * 1000 - (paid * 1000).round()).abs().median())  # noqa: E731
    return dividends if off(changed * then) < off(raised[changed.index] * then) else raised


def _history(symbol: str, since: date) -> dict:
    """Daily prices and dividends in today's shares."""
    age = (date.today() - since).days / 365
    return history(symbol, next(y for y in (5, 10, 20, 50) if y > age + 0.1))


@ttl_cache(3600, maxsize=512)
def _has_no_prices(symbol: str) -> bool:
    """Asked after Yahoo had none. Kept, because Yahoo takes seconds to say so, for every page that needs them."""
    return departed.gone(symbol)


def own_history(symbol: str, since: date) -> dict:
    """The history behind the user's own trades, the first of which was on this day.

    `left` is "gone" for something that no longer trades and has no prices any more, and "other" if the ticker belongs
    to another company now. Neither has any prices then.
    """
    if _has_no_prices.known(symbol):
        return departed.nothing() | {"left": "gone"}
    try:
        found = _history(symbol, since)
    except market.DataUnavailable:
        if kind(symbol) != "share" or not _has_no_prices(symbol):
            raise
        return departed.nothing() | {"left": "gone"}
    close = found.get("close")
    if kind(symbol) == "share" and close is not None and departed.begins_late(close, since):
        return departed.nothing() | {"left": "other", "begins": close.index[0].date() if len(close) else None}
    return found


def history(symbol: str, years: int) -> dict:
    frame = market.daily(symbol, years, False)
    none = pd.Series(0.0, index=frame.index)
    splits = frame.get("Stock Splits", none)
    real, spun = divide(symbol, splits)
    after = undo_spin_offs(spun, frame.index)
    return {
        "close": frame["Close"] * after,
        "low": frame["Low"] * after,
        "high": frame["High"] * after,
        "dividends": _as_paid(frame.get("Dividends", none), real, after),
        "splits": real,
        "spun": spun,
    }


def in_todays_shares(trade: dict, splits: pd.Series) -> dict:
    factor = split_factor(splits, date.fromisoformat(trade["day"]))
    return {**trade, "shares": trade["shares"] * factor, "price": trade["price"] / factor}


def running(trades: list[dict]) -> list[float]:
    """Shares held after each trade. Purchases count first within a day."""
    held, out = 0.0, []
    for t in trades:
        held += t["shares"] if t["side"] == "buy" else -t["shares"]
        out.append(0.0 if abs(held) < dust(t["symbol"]) else held)
    return out


def _in_order(trades: list[dict]) -> list[dict]:
    """By day, then by time where it is known. Without one, purchases go first: "buy" sorts before "sell"."""
    return sorted(trades, key=lambda t: (t["day"], t.get("at") or t["side"]))


def check_sales(symbol: str, trades: list[dict], moved: list[dict] | None = None) -> None:
    """Refuse trades and moves that would take out more shares than an account held at the time."""
    moved = [m for m in moves() if m["symbol"] == symbol] if moved is None else moved
    if trades or moved:
        first = min(x["day"] for x in [*trades, *moved])
        by_account(symbol, trades, moved, own_history(symbol, date.fromisoformat(first))["splits"])


def by_account(symbol: str, trades: list[dict], moved: list[dict], splits: pd.Series) -> list[dict]:
    """The trades of one stock, each in the account where its shares ended up.

    Shares that move keep their history: their purchase, with its day, price and part of the fee, counts for the
    account they went to. The oldest shares go first, as for a sale. So the accounts always add up to the whole.
    """
    factor = lambda x: split_factor(splits, date.fromisoformat(x["day"]))  # noqa: E731
    order = [(t["day"], 0 if t["side"] == "buy" else 2, t) for t in trades] + [(m["day"], 1, m) for m in moved]
    lots: list[dict] = []  # parts of purchases: where they are, and how many shares are not sold yet

    def take(account: int, shares: float, day: str, moving: bool) -> list[tuple[dict, float]]:
        out = []
        for lot in [x for x in lots if x["account"] == account and x["left"] > 0]:
            used = min(shares, lot["left"])
            if used <= 0:
                break
            shares -= used
            out.append((lot, used))
        if shares > dust(symbol):
            all_names = names()
            where = f" in {all_names.get(account, 'an account')}" if len(all_names) > 1 else ""
            what = "moved" if moving else "sold"
            of = f"{symbol} shares" if symbol not in OTHERS else called(symbol)
            raise BadTrade(
                f"By {_plain(day)}, more {of} would be {what} than {'were' if of != called(symbol) else 'was'} "
                f"bought{where}. "
                "Add the earlier purchases first."
            )
        return out

    for day, kind, x in sorted(order, key=lambda o: o[:2]):
        shares = x["shares"] * factor(x)
        if kind == 0:
            lots.append({"trade": x, "account": x["account"], "all": shares, "left": shares})
            continue
        for lot, used in take(x["account"] if kind == 2 else x["source"], shares, day, kind == 1):
            lot["left"] -= used
            if kind == 1:
                lot["all"] -= used
                at = lots.index(lot) + 1
                lots.insert(at, {"trade": lot["trade"], "account": x["target"], "all": used, "left": used})
    out = [t for t in trades if t["side"] == "sell"]
    for t in (t for t in trades if t["side"] == "buy"):
        parts: Counter = Counter()
        for lot in lots:
            if lot["trade"] is t:
                parts[lot["account"]] += lot["all"]
        whole = sum(parts.values())
        parts = {a: n for a, n in parts.items() if n > dust(symbol) or len(parts) == 1}
        if set(parts) == {t["account"]}:
            out.append(t)
            continue
        for account, n in parts.items():
            part = n / whole
            out.append(
                {**t, "account": account, "shares": t["shares"] * part, "fee": t["fee"] * part}
                | ({"part": t["part"] * part} if t.get("source") else {})
            )
    return _in_order(out)


def held() -> list[str]:
    """Stocks and funds the user still owns. symbols() also has the ones they sold."""
    grouped: dict[str, list[dict]] = {}
    for t in _in_order([t for t in saved() if kind(t["symbol"]) == "share"]):
        grouped.setdefault(t["symbol"], []).append(t)

    def owns(symbol: str) -> bool:
        trades = grouped[symbol]
        if all(t["side"] == "buy" for t in trades):
            return True
        try:
            splits = own_history(symbol, date.fromisoformat(trades[0]["day"]))["splits"]
        except Exception:
            log.warning("Splits of %s could not be checked, so it counts as owned", symbol, exc_info=True)
            return True
        return running([in_todays_shares(t, splits) for t in trades])[-1] > 0

    return sorted(filter(owns, grouped))


# --- Returns --------------------------------------------------------------------------------------


def yearly_return(flows: list[tuple[date, float]], value: float, today: date) -> float | None:
    """The steady yearly rate, in percent, that turns the money put in into the money taken out (XIRR).

    `flows` are negative when money goes in. Under a year there is no answer: stretching a few
    weeks to a year gives wild figures.
    """
    if not flows or (today - min(d for d, _ in flows)).days < 365:
        return None
    flows = [*flows, (today, value)]
    first = min(d for d, _ in flows)

    def total(rate: float) -> float:
        return sum(amount / (1 + rate) ** ((d - first).days / 365) for d, amount in flows)

    low, high = -0.9999, 10.0
    if total(low) * total(high) > 0:
        return None
    for _ in range(100):
        middle = (low + high) / 2
        if total(low) * total(middle) <= 0:
            high = middle
        else:
            low = middle
    return 100 * (low + high) / 2


def same_money_in(close: pd.Series, flows: list[tuple[date, float]]) -> pd.Series | None:
    """What a fund would be worth each day if every payment in or out had gone through it instead.

    None if more was taken out than the fund would have held, when the comparison stops making sense.
    """
    units = pd.Series(0.0, index=close.index)
    for day, amount in flows:
        at = min(close.index.searchsorted(pd.Timestamp(day)), len(close) - 1)
        units.iloc[at] -= amount / close.iloc[at]
    units = units.cumsum()
    return None if (units < -1e-6).any() else units * close


def given_away(symbol: str, trades: list[dict]) -> list[dict]:
    """The shares of other companies that were received for holding this one."""
    return [t for t in trades if t.get("source") == symbol]


def _share(received: dict, before: list[dict], splits: pd.Series) -> float:
    """The part of a company's cost that went to shares received. Each account gives from its own shares."""
    held: Counter = Counter()
    for t in (in_todays_shares(t, splits) for t in before):
        held[t.get("account")] += t["shares"] if t["side"] == "buy" else -t["shares"]
    whole = sum(held.values())
    return received["part"] * max(0.0, held[received.get("account")]) / whole if whole > 0 else 0.0


def cost_left(symbol: str, grouped: dict[str, list[dict]], until: str = "9999") -> float:
    """What the shares held before a day cost, as a plain average. A spin-off takes a part of it along."""
    trades = [t for t in grouped.get(symbol, []) if t["day"] < until]
    if not trades:
        return 0.0
    splits = _history(symbol, date.fromisoformat(trades[0]["day"]))["splits"]
    gave = given_away(symbol, [t for ts in grouped.values() for t in ts if t["day"] < until])
    cost = shares = start = 0.0
    last = ""
    for day, own, t in sorted(
        [(t["day"], 0, t) for t in gave] + [(t["day"], 1, t) for t in trades], key=lambda s: s[:2]
    ):
        if day != last:
            last, start = day, cost  # two companies split off on one day each take their part of the same cost
        if not own:
            cost -= start * _share(t, [x for x in trades if x["day"] < day], splits)
            continue
        n = in_todays_shares(t, splits)["shares"]
        if t["side"] == "sell":
            cost *= max(0.0, 1 - n / shares) if shares else 0.0
            shares = max(0.0, shares - n)
            continue
        shares += n
        paid = t["shares"] * t["price"] + t["fee"]
        if t.get("source") in grouped:
            old = [x for x in grouped[t["source"]] if x["day"] < day]
            theirs = own_history(t["source"], date.fromisoformat(old[0]["day"]))["splits"] if old else None
            paid = cost_left(t["source"], grouped, day) * _share(t, old, theirs) if old else paid
        cost += paid
    return cost


def average_cost(symbol: str) -> float | None:
    """What one of today's shares cost on average, over every account. None for a stock the user does not own."""
    grouped: dict[str, list[dict]] = {}
    for t in _in_order(saved()):
        grouped.setdefault(t["symbol"], []).append(t)
    trades = grouped.get(symbol)
    if not trades:
        return None
    splits = own_history(symbol, date.fromisoformat(trades[0]["day"]))["splits"]
    shares = running([in_todays_shares(t, splits) for t in trades])[-1]
    return float(cost_left(symbol, grouped) / shares) if shares > 0 else None


def _one(
    symbol: str,
    trades: list[dict],
    quote_of: Callable[[str], dict],
    spun_in_cash: bool,
    grouped: dict[str, list[dict]] | None = None,
) -> dict:
    """Everything about one stock: its cash flows, its daily value and where it stands now."""
    history = own_history(symbol, date.fromisoformat(trades[0]["day"]))
    trades = [in_todays_shares(t, history["splits"]) for t in trades]
    history, quote, left = _priced(symbol, trades, history, quote_of)
    close = market.closes_to_now(history["close"], quote["price"], quote["price_time"])
    grouped = grouped or {symbol: trades}
    gave = given_away(symbol, [t for ts in grouped.values() for t in ts])
    if trades[0].get("source") and close.index[0] > pd.Timestamp(trades[0]["day"]):
        # Yahoo can lack the first days of a new company.
        close = pd.concat([pd.Series([trades[0]["price"]], index=[pd.Timestamp(trades[0]["day"])]), close])
    held = pd.Series(0.0, index=close.index)
    flows, notes = [], []
    shares = cost = 0.0  # the average cost of the shares still held
    for t, after in zip(trades, running(trades), strict=True):
        at = close.index.searchsorted(pd.Timestamp(t["day"]))
        held.iloc[min(at, len(held) - 1) :] = after  # a trade made today can come before today's first price
        amount = t["shares"] * t["price"]
        if t["side"] == "buy":
            cost += amount + t["fee"]
            # Shares received are paid for with what the old company lost in value. Where that one is not
            # among these trades, because it was moved to another account, they simply arrived.
            if not t.get("source") or t["source"] in grouped:
                flows.append((date.fromisoformat(t["day"]), -amount - t["fee"]))
        else:
            cost *= after / shares if shares else 0
            flows.append((date.fromisoformat(t["day"]), amount - t["fee"]))
        shares = after
        if pd.Timestamp(t["day"]) in history["low"].index and not t.get("source"):
            low, high = (history[k][pd.Timestamp(t["day"])] for k in ("low", "high"))
            if not 0.8 * low <= t["price"] <= 1.2 * high:
                notes.append(
                    f"Check your {called(symbol)} trade on {_plain(t['day'])}: "
                    "its price is far from the market price that day."
                )
    flows += [(date.fromisoformat(t["day"]), t["shares"] * t["price"]) for t in gave]
    if gave or any(t.get("source") for t in trades):
        cost = cost_left(symbol, grouped)
    before = held.shift(1, fill_value=0.0)  # a dividend goes to whoever held the day before
    paid = history["dividends"] * before.reindex(history["dividends"].index).fillna(0)
    payments = [(d.date(), float(a)) for d, a in paid.items() if a > 0]
    flows += payments
    first = date.fromisoformat(trades[0]["day"])
    for at, ratio in history["spun"].items():
        day, owned = at.date(), before.get(at, 0)
        if day <= first or owned <= 0 or day.isoformat() in {t["day"] for t in gave}:
            continue
        if spun_in_cash:
            worth = float(owned * close[close.index < at].iloc[-1] * (1 - 1 / ratio))
            flows.append((day, worth))
            if day < close.index[-1].date() - timedelta(days=30):
                continue  # told long enough
            notes.append(
                f"{symbol} spun off part of its business on {_plain(day)}. You were paid ${worth:,.2f} in cash "
                "for the shares you would have received."
            )
        elif ratio <= 1:  # a real one takes value away, so something else happened on the same day
            notes.append(
                f"{symbol} changed its shares on {_plain(day)} in a way MMI does not know. Check your number of shares "
                "with your broker."
            )
    if left and shares:
        price = f"${quote['price']:,.2f}"
        notes.append(
            f"{_no_prices(symbol, history)} Your shares count at {price}, "
            f"{'the price of your last trade' if left == 'other' or history.get('left') else 'their last price'}. "
            "If you were paid for them, add that as a sale. If they have a new ticker, enter them under that one."
        )
    spent = -sum(a for _, a in flows if a < 0)
    value = shares * quote["price"]
    gain = value + sum(a for _, a in flows)
    change = quote["change_pct"]
    day_change, day_base = 0.0, None
    today = market.price_day(quote["price_time"]).date()
    if change is not None:
        # Shares bought today only moved from the price paid for them.
        earlier = held[held.index < pd.Timestamp(today)]
        start = (float(earlier.iloc[-1]) if len(earlier) else 0.0) * quote["price"] / (1 + change / 100)
        day_change = value - start + sum(a for d, a in flows if d >= today)
        day_base = start - sum(a for d, a in flows if d >= today and a < 0)
    return {
        "row": {
            "symbol": symbol,
            "name": called(symbol) if symbol in OTHERS else quote["name"],
            "kind": kind(symbol),
            "shares": shares,
            "average_cost": cost / shares if shares else None,
            "price": clean(quote["price"]),
            "price_time": quote["price_time"],
            "price_source": quote["price_source"],
            "old": quote["old"],
            "left": left,
            "change_pct": clean(change),
            "value": value,
            "dividends": float(paid.sum()),
            "gain": gain,
            "gain_pct": 100 * gain / spent if spent else None,
        },
        "day": today,  # of the price
        "day_change": day_change,
        "day_base": day_base,  # the money that change was made on. None when the change is not known
        "flows": flows,
        "paid": payments,
        "daily": held * close,
        "notes": notes,
    }


def _no_prices(symbol: str, history: dict) -> str:
    if history.get("left") == "other" and history.get("begins"):
        return f"{symbol} has prices only since {_plain(history['begins'])}, so yours was another company."
    return f"Nothing trades as {symbol} now."


def _priced(
    symbol: str, trades: list[dict], history: dict, quote_of: Callable[[str], dict]
) -> tuple[dict, dict, str | None]:
    """The prices to value a stock with. One that left the market counts at the last price there is."""
    left = history.get("left")
    if not left:
        try:
            quote = quote_of(symbol)
        except market.DataUnavailable:
            quote = None
        if kind(symbol) != "share" or not departed.is_stale(quote and quote["price_time"]):
            if quote is None:
                raise market.DataUnavailable(f"No price is available for {symbol} right now.")
            return history, quote, None
        if not departed.gone(symbol):
            if quote is None:
                raise market.DataUnavailable(f"No price is available for {symbol} right now.")
            return history, quote, None
        left, close, name = "gone", history["close"].dropna(), quote["name"] if quote else symbol
    else:
        close, name = departed.from_trades(trades), symbol
        history = {**history, "close": close}
    last = close.index[-1] if not history.get("left") else pd.Timestamp(trades[-1]["day"])
    at = datetime(last.year, last.month, last.day, 16, tzinfo=market.NY).timestamp()
    quote = {"name": name, "price": float(close.iloc[-1]), "price_time": at, "price_source": None}
    return history, quote | {"change_pct": None, "old": True}, left


def _sector(symbol: str) -> tuple[str, str]:
    """The kind of business, and the group: stock, fund, crypto, gold or unknown."""
    if symbol in OTHERS:
        return kind(symbol).capitalize(), kind(symbol)
    try:
        found = market.sort_of(symbol)
    except Exception:
        log.warning("No sector for %s", symbol, exc_info=True)
        return "Unknown", "unknown"
    group = "fund" if found["fund"] else "stock" if found["sector"] or found["fund"] is False else "unknown"
    return found["sector"] or "Funds and other", group


def _against_market(
    flows: list[tuple[date, float]], today: date, against: str, worth: inflation.Price | None = None
) -> dict:
    """The same payments through a fund. Without a value, `why` says what stops the comparison."""
    fund, name = AGAINST[against]
    out = {"name": name, "value": None, "yearly": None, "why": None, "daily": None}
    first = min(d for d, _ in flows)
    age = (date.today() - first).days / 365
    close = market.daily(fund, next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
    if first < close.index[0].date() - timedelta(days=7):
        return out | {"why": "late"}
    quote = watchlist.latest_quote(fund)
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    series = same_money_in(close, flows)
    if series is None:
        return out | {"why": "taken"}
    value = float(series.iloc[-1])
    if worth:
        flows, series = restate(flows, worth), series * [worth(d.date()) for d in series.index]
    return out | {"value": value, "yearly": yearly_return(flows, value, today), "daily": series}


def of_another(symbol: str, trades: list[dict]) -> list[dict]:
    """The trades that are not of the company with this ticker today. Theirs left the market, or gave the ticker up."""
    history = own_history(symbol, min(date.fromisoformat(t["day"]) for t in trades))
    begins = history.get("begins")
    return [t for t in trades if not begins or t["day"] < begins.isoformat()] if history.get("left") else []


def _by_owner(symbol: str, trades: list[dict]) -> list[list[dict]]:
    """The trades in one stock, apart for the company that had the ticker before, if all of its shares were sold."""
    if kind(symbol) != "share" or len(trades) < 3:
        return [trades]
    try:
        begins = own_history(symbol, date.fromisoformat(trades[0]["day"])).get("begins")
    except market.DataUnavailable:
        return [trades]
    old = [t for t in trades if begins and t["day"] < begins.isoformat()]
    if not old or len(old) == len(trades) or running(old)[-1] > dust(symbol):
        return [trades]
    return [old, trades[len(old) :]]


def _together(old: dict, new: dict) -> dict:
    """Two companies that had the same ticker one after the other, in one row. The first was sold completely."""
    flows = old["flows"] + new["flows"]
    spent = -sum(a for _, a in flows if a < 0)
    gain = old["row"]["gain"] + new["row"]["gain"]
    more = {"gain": gain, "gain_pct": 100 * gain / spent if spent else None}
    more["dividends"] = old["row"]["dividends"] + new["row"]["dividends"]
    daily = old["daily"].add(new["daily"], fill_value=0.0)
    return new | {"row": new["row"] | more, "flows": flows, "paid": old["paid"] + new["paid"], "daily": daily}


def work_out(
    trades: list[dict], quote_of: Callable[[str], dict] | None = None, spun_in_cash: bool = False
) -> dict[str, dict | None]:
    """Each stock ever traded. None for one without a price."""
    grouped: dict[str, list[dict]] = {}
    for t in _in_order(trades):
        grouped.setdefault(t["symbol"], []).append(t)

    def one(symbol: str) -> dict | None:
        try:
            parts = [
                _one(symbol, trades, quote_of or watchlist.latest_quote, spun_in_cash, grouped)
                for trades in _by_owner(symbol, grouped[symbol])
            ]
            return parts[0] if len(parts) == 1 else _together(*parts)
        except Exception:
            log.warning("Could not value %s", symbol, exc_info=True)
            return None

    market.ask_ahead([*grouped, *(fund for fund, _ in AGAINST.values())])
    with ThreadPoolExecutor(6) as pool:
        return dict(zip(grouped, pool.map(one, grouped), strict=True))


def overview(found: dict[str, dict | None], cash: float = 0.0) -> dict:
    """What is held, and how it is spread. `cash` counts as part of the whole."""
    missing = [s for s, f in found.items() if f is None]
    parts = [f for f in found.values() if f]
    held = [f["row"] for f in parts if f["row"]["shares"] > 0]
    with ThreadPoolExecutor(6) as pool:
        known = [r["symbol"] for r in held if not r.get("left")]  # the ticker may stand for another company now
        sectors = dict(zip(known, pool.map(_sector, known), strict=True))
    value = sum(r["value"] for r in held) + cash
    by_sector: Counter = Counter()
    for r in held:
        # Without every price the weights are unknown, not just the total.
        r["weight"] = 100 * r["value"] / value if value and not missing else None
        r["sector"], r["group"] = sectors.get(r["symbol"], ("Unknown", "unknown"))
        by_sector[r["sector"]] += r["weight"] or 0
    if cash > 0 and value:
        by_sector["Cash"] = 100 * cash / value
    notes = [n for f in parts for n in f["notes"]]
    if missing:
        notes.insert(
            0, f"No price is available for {', '.join(map(called, missing))}, so the totals cannot be worked out."
        )
    return {
        "holdings": sorted(held, key=lambda r: r["value"], reverse=True),
        "sold": [f["row"] for f in parts if not f["row"]["shares"]],
        "sectors": [] if missing else [{"name": n, "weight": w} for n, w in by_sector.most_common()],
        "notes": notes,
        "complete": not missing,
    }


# --- The last trading day --------------------------------------------------------------------------


def last_day(*several: dict[str, dict | None]) -> date:
    """The newest day with prices of shares. Crypto also trades at weekends, so it only decides without shares."""
    held = [(kind(s), f["day"]) for x in several for s, f in x.items() if f and (f["row"]["shares"] or f["day_base"])]
    return max([day for sort, day in held if sort == "share"] or [day for _, day in held] or [date.min])


def moved(one: dict, day: date) -> bool:
    """Whether its change is from that day. The price of a mutual fund only comes in the evening."""
    return one["day_base"] is not None and one["day"] >= day


def day_change(found: dict[str, dict | None], day: date) -> float:
    return sum(f["day_change"] for f in found.values() if f and moved(f, day))


def _fund_that_day(against: str, day: date) -> dict | None:
    fund, name = AGAINST[against]
    try:
        quote = watchlist.latest_quote(fund)
        if quote["change_pct"] is None or market.price_day(quote["price_time"]).date() != day:
            return None
        paid = market.daily(fund, 5, False)["Dividends"].get(pd.Timestamp(day), 0.0)
        return {"name": name, "pct": quote["change_pct"] + paid * (100 + quote["change_pct"]) / quote["price"]}
    except Exception:
        log.warning("No index to compare the day with", exc_info=True)
        return None


def last_move(found: dict[str, dict | None], against: str) -> dict | None:
    """What each holding gained or lost on the last trading day, the largest first, next to the index."""
    day = last_day(found)
    owned = [f for f in found.values() if f and (f["row"]["shares"] or f["day_base"])]
    counted = [f for f in owned if moved(f, day) and f["day_base"]]
    if not counted:
        return None
    base, change = sum(f["day_base"] for f in counted), day_change(found, day)
    rows = [
        {
            "symbol": f["row"]["symbol"],
            "name": f["row"]["name"],
            "change": f["day_change"],
            "pct": 100 * f["day_change"] / f["day_base"],
            "day": f["day"].isoformat(),
        }
        for f in sorted(counted, key=lambda f: -abs(f["day_change"]))
    ]
    return {
        "day": day.isoformat(),
        "now": day == datetime.now(market.NY).date(),
        "change": change,
        "pct": 100 * change / base,
        "market": _fund_that_day(against, day),
        "rows": rows,
        "late": [called(f["row"]["symbol"]) for f in owned if not moved(f, day) and not f["row"].get("left")],
    }


def restate(flows: list[tuple[date, float]], worth: inflation.Price) -> list[tuple[date, float]]:
    return [(day, amount * worth(day)) for day, amount in flows]


def after_inflation(one: dict, worth: inflation.Price) -> dict:
    """What `_one` found, with every payment in the money that `worth` turns into. What it is worth now stays."""
    flows, paid = restate(one["flows"], worth), restate(one["paid"], worth)
    gain = one["row"]["value"] + sum(a for _, a in flows)
    spent = -sum(a for _, a in flows if a < 0)
    row = {"dividends": sum(a for _, a in paid), "gain": gain, "gain_pct": 100 * gain / spent if spent else None}
    daily = one["daily"] * [worth(d.date()) for d in one["daily"].index]
    return {**one, "row": one["row"] | row, "flows": flows, "paid": paid, "daily": daily}


def daily_value(found: dict[str, dict | None]) -> pd.Series:
    return pd.concat([f["daily"] for f in found.values()], axis=1).sort_index().ffill().fillna(0).sum(axis=1)


def view(trades: list[dict] | None = None, against: str = "sp500", real: bool = False) -> dict:
    """`real` gives every gain in today's money. `inflation` then says what was taken off, and is null otherwise."""
    trades = _in_order(saved()) if trades is None else trades
    out = {"trades": trades[::-1], "holdings": [], "sold": [], "sectors": [], "curve": [], "notes": []}
    out |= {"total": None, "market": None, "today": None, "inflation": None}
    if not trades:
        return out
    today = datetime.now(market.NY).date()
    with ThreadPoolExecutor(1) as pool:
        pool.submit(watchlist.latest_quote, AGAINST[against][0])  # needed below, and kept once it has arrived
        found = work_out(trades)
        plain = [x for f in found.values() if f for x in f["flows"]]
        prices = inflation.try_money_of(today) if real else None
        worth = prices and prices[0]
        if worth:
            found = {s: f and after_inflation(f, worth) for s, f in found.items()}
        out |= overview(found)
    out["notes"] = renamed.told({t["symbol"] for t in trades}) + out["notes"]
    if real and not prices:
        out["notes"].insert(0, inflation.MISSING)
    if not out.pop("complete"):
        return out
    flows = [x for f in found.values() for x in f["flows"]]
    value = sum(r["value"] for r in out["holdings"])
    out["total"] = {
        "value": value,
        "day_change": day_change(found, last_day(found)),
        "gain": value + sum(a for _, a in flows),
        "dividends": sum(r["dividends"] for r in [*out["holdings"], *out["sold"]]),
        "yearly": yearly_return(flows, value, today),
        "since": trades[0]["day"],
    }
    out["today"] = last_move(found, against)
    if worth:
        out["inflation"] = {
            "rose": 100 * (worth(date.fromisoformat(trades[0]["day"])) - 1),
            "cost": sum(a for _, a in plain) - sum(a for _, a in flows),
            "until": prices[1],
        }
    mine = daily_value(found)
    mine = mine[mine.index >= pd.Timestamp(trades[0]["day"])]
    fund = None
    try:
        out["market"] = _against_market(plain, today, against, worth)
        fund = out["market"].pop("daily")
    except Exception:
        log.warning("No index to compare with", exc_info=True)
    fund = fund.reindex(mine.index).ffill() if fund is not None else None
    out["curve"] = [
        {"date": d.date().isoformat(), "value": round(float(v), 2)}
        | {"market": None if fund is None else clean(round(float(fund[d]), 2))}
        for d, v in mine.items()
    ]
    return out
