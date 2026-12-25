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

from . import market, tables, watchlist
from .config import DATA
from .financials import is_split, split_factor, undo_spin_offs
from .screener import clean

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
    _bring_up_to_date(con)
    return con


def _bring_up_to_date(con: sqlite3.Connection) -> None:
    """Trades from before there were accounts all go into the first one."""
    if "account" not in {c[1] for c in con.execute("PRAGMA table_info(trades)")}:
        try:
            con.execute("ALTER TABLE trades ADD COLUMN account INTEGER NOT NULL DEFAULT 1")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc):  # the background alert check did it at the same moment
                raise
    if not con.execute("SELECT 1 FROM accounts").fetchone():
        with con:
            con.execute("INSERT OR IGNORE INTO accounts VALUES (1, 'My account', '', 0)")


def saved() -> list[dict]:
    with closing(connect()) as con:
        rows = con.execute(f"SELECT id, {', '.join(FIELDS)}, account FROM trades ORDER BY day, side, id").fetchall()
    return [dict(zip(("id", *FIELDS, "account"), r, strict=True)) for r in rows]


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
    return {"symbol": symbol, "day": day.isoformat(), "side": trade["side"], "shares": shares, "price": price} | {
        "fee": fee
    }


def add(new: list[dict], account: int | None = None) -> None:
    """Save trades, unless together with the saved ones they would sell shares that the account never had."""
    known = names()
    account = next(iter(known)) if account is None else account
    if account not in known:
        raise BadTrade("That account no longer exists.")
    before, new = saved(), [{**t, "account": account} for t in new]
    if len(before) + len(new) > LIMIT:
        raise BadTrade(f"A portfolio holds up to {LIMIT} trades.")
    for symbol in {t["symbol"] for t in new}:
        check_sales(symbol, [t for t in [*before, *new] if t["symbol"] == symbol])
    fields = (*FIELDS, "account")
    with closing(connect()) as con, con:
        con.executemany(f"INSERT INTO trades ({', '.join(fields)}) VALUES (:{', :'.join(fields)})", new)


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
    write.writerow(["date", "symbol", "side", "shares", "price", "fee"])
    write.writerows([t["day"], t["symbol"], t["side"], t["shares"], t["price"], t["fee"]] for t in trades)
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
            histories[symbol] = _history(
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

    # Exact matches first, so that a near one is only looked for among the trades that are left.
    left: dict[tuple, list[dict]] = {}
    for t in mine:
        left.setdefault(_exact(t), []).append(t)
    seen: Counter = Counter()
    for t in trades:
        key = _exact(t)
        t |= {"kind": "new", "add": True, "why": _odd(t, histories[t["symbol"]])}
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


def history(symbol: str, years: int) -> dict:
    frame = market.daily(symbol, years, False)
    none = pd.Series(0.0, index=frame.index)
    splits = frame.get("Stock Splits", none)
    splits = splits[splits > 0]
    real = splits[[is_split(r) for r in splits]]
    spun = splits.drop(real.index)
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
        by_account(symbol, trades, moved, _history(symbol, date.fromisoformat(first))["splits"])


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
            out.append({**t, "account": account, "shares": t["shares"] * part, "fee": t["fee"] * part})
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
            splits = _history(symbol, date.fromisoformat(trades[0]["day"]))["splits"]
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


def _one(symbol: str, trades: list[dict], quote_of: Callable[[str], dict], spun_in_cash: bool) -> dict:
    """Everything about one stock: its cash flows, its daily value and where it stands now."""
    history = _history(symbol, date.fromisoformat(trades[0]["day"]))
    trades = [in_todays_shares(t, history["splits"]) for t in trades]
    quote = quote_of(symbol)
    close = market.closes_to_now(history["close"], quote["price"], quote["price_time"])
    held = pd.Series(0.0, index=close.index)
    flows, notes = [], []
    shares = cost = 0.0  # the average cost of the shares still held
    for t, after in zip(trades, running(trades), strict=True):
        at = close.index.searchsorted(pd.Timestamp(t["day"]))
        held.iloc[min(at, len(held) - 1) :] = after  # a trade made today can come before today's first price
        amount = t["shares"] * t["price"]
        if t["side"] == "buy":
            cost += amount + t["fee"]
            flows.append((date.fromisoformat(t["day"]), -amount - t["fee"]))
        else:
            cost *= after / shares if shares else 0
            flows.append((date.fromisoformat(t["day"]), amount - t["fee"]))
        shares = after
        if at < len(history["low"]) and close.index[at].date().isoformat() == t["day"]:
            low, high = history["low"].iloc[at], history["high"].iloc[at]
            if not 0.8 * low <= t["price"] <= 1.2 * high:
                notes.append(
                    f"Check your {called(symbol)} trade on {_plain(t['day'])}: "
                    "its price is far from the market price that day."
                )
    before = held.shift(1, fill_value=0.0)  # a dividend goes to whoever held the day before
    paid = history["dividends"] * before.reindex(history["dividends"].index).fillna(0)
    payments = [(d.date(), float(a)) for d, a in paid.items() if a > 0]
    flows += payments
    first = date.fromisoformat(trades[0]["day"])
    for at, ratio in history["spun"].items():
        day, owned = at.date(), before.get(at, 0)
        if day <= first or owned <= 0:
            continue
        if spun_in_cash:
            worth = float(owned * close[close.index < at].iloc[-1] * (1 - 1 / ratio))
            flows.append((day, worth))
            notes.append(
                f"{symbol} spun off part of its business on {_plain(day)}. You were paid ${worth:,.2f} in cash "
                "for the shares you would have received."
            )
        else:
            notes.append(
                f"{symbol} spun off part of its business on {_plain(day)}. Shares you received in the new "
                "company are not counted unless you add them."
            )
    spent = -sum(a for _, a in flows if a < 0)
    value = shares * quote["price"]
    gain = value + sum(a for _, a in flows)
    change = quote["change_pct"]
    day_change = 0.0
    if change is not None:
        # Shares bought today only moved from the price paid for them.
        today = market.price_day(quote["price_time"]).date()
        earlier = held[held.index < pd.Timestamp(today)]
        start = (float(earlier.iloc[-1]) if len(earlier) else 0.0) * quote["price"] / (1 + change / 100)
        day_change = value - start + sum(a for d, a in flows if d >= today)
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
            "change_pct": clean(change),
            "value": value,
            "dividends": float(paid.sum()),
            "gain": gain,
            "gain_pct": 100 * gain / spent,
        },
        "day_change": day_change,
        "flows": flows,
        "paid": payments,
        "daily": held * close,
        "notes": notes,
    }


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


def _against_market(flows: list[tuple[date, float]], today: date, against: str) -> dict:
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
    return out | {"value": value, "yearly": yearly_return(flows, value, today), "daily": series}


def work_out(
    trades: list[dict], quote_of: Callable[[str], dict] | None = None, spun_in_cash: bool = False
) -> dict[str, dict | None]:
    """Each stock ever traded. None for one without a price."""
    grouped: dict[str, list[dict]] = {}
    for t in _in_order(trades):
        grouped.setdefault(t["symbol"], []).append(t)

    def one(symbol: str) -> dict | None:
        try:
            return _one(symbol, grouped[symbol], quote_of or watchlist.latest_quote, spun_in_cash)
        except Exception:
            log.warning("Could not value %s", symbol, exc_info=True)
            return None

    with ThreadPoolExecutor(6) as pool:
        return dict(zip(grouped, pool.map(one, grouped), strict=True))


def overview(found: dict[str, dict | None], cash: float = 0.0) -> dict:
    """What is held, and how it is spread. `cash` counts as part of the whole."""
    missing = [s for s, f in found.items() if f is None]
    parts = [f for f in found.values() if f]
    held = [f["row"] for f in parts if f["row"]["shares"] > 0]
    with ThreadPoolExecutor(6) as pool:
        sectors = dict(zip([r["symbol"] for r in held], pool.map(_sector, [r["symbol"] for r in held]), strict=True))
    value = sum(r["value"] for r in held) + cash
    by_sector: Counter = Counter()
    for r in held:
        # Without every price the weights are unknown, not just the total.
        r["weight"] = 100 * r["value"] / value if value and not missing else None
        r["sector"], r["group"] = sectors[r["symbol"]]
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


def daily_value(found: dict[str, dict | None]) -> pd.Series:
    return pd.concat([f["daily"] for f in found.values()], axis=1).sort_index().ffill().fillna(0).sum(axis=1)


def view(trades: list[dict] | None = None, against: str = "sp500") -> dict:
    trades = _in_order(saved()) if trades is None else trades
    out = {"trades": trades[::-1], "holdings": [], "sold": [], "sectors": [], "curve": [], "notes": []}
    out |= {"total": None, "market": None}
    if not trades:
        return out
    with ThreadPoolExecutor(1) as pool:
        pool.submit(watchlist.latest_quote, AGAINST[against][0])  # needed below, and kept once it has arrived
        found = work_out(trades)
        out |= overview(found)
    if not out.pop("complete"):
        return out
    flows = [x for f in found.values() for x in f["flows"]]
    today = datetime.now(market.NY).date()
    value = sum(r["value"] for r in out["holdings"])
    out["total"] = {
        "value": value,
        "day_change": sum(f["day_change"] for f in found.values()),
        "gain": value + sum(a for _, a in flows),
        "dividends": sum(r["dividends"] for r in [*out["holdings"], *out["sold"]]),
        "yearly": yearly_return(flows, value, today),
        "since": trades[0]["day"],
    }
    mine = daily_value(found)
    mine = mine[mine.index >= pd.Timestamp(trades[0]["day"])]
    fund = None
    try:
        out["market"] = _against_market(flows, today, against)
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
