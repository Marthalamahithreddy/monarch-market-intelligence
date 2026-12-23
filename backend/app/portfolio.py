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
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime
from fractions import Fraction

import pandas as pd

from . import market, watchlist
from .config import DATA
from .financials import split_factor
from .screener import clean

log = logging.getLogger(__name__)
DB = DATA / "portfolio.db"
MARKET = ("SPY", "an S&P 500 fund")
LIMIT = 5000
DUST = 1e-4  # shares. Brokers round fractional shares, so a sale can exceed the total by a hair
SYMBOL = re.compile(r"[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,3})?")
FIELDS = ("symbol", "day", "side", "shares", "price", "fee")


class BadTrade(Exception):
    """A trade that cannot be right. The message says why."""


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
    return con


def saved() -> list[dict]:
    with closing(connect()) as con:
        rows = con.execute(f"SELECT id, {', '.join(FIELDS)} FROM trades ORDER BY day, side, id").fetchall()
    return [dict(zip(("id", *FIELDS), r, strict=True)) for r in rows]


def symbols() -> list[str]:
    return sorted({t["symbol"] for t in saved()})


def tidy(trade: dict) -> dict:
    """The trade in a standard form, or BadTrade."""
    symbol = str(trade["symbol"]).strip().upper().replace(".", "-")
    if not SYMBOL.fullmatch(symbol):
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


def add(new: list[dict]) -> None:
    """Save trades, unless together with the saved ones they would sell shares that were never bought."""
    before = saved()
    if len(before) + len(new) > LIMIT:
        raise BadTrade(f"A portfolio holds up to {LIMIT} trades.")
    for symbol in {t["symbol"] for t in new}:
        check_sales(symbol, [t for t in [*before, *new] if t["symbol"] == symbol])
    with closing(connect()) as con, con:
        con.executemany(f"INSERT INTO trades ({', '.join(FIELDS)}) VALUES (:{', :'.join(FIELDS)})", new)


def delete(trade_id: int) -> bool:
    trades = saved()
    gone = next((t for t in trades if t["id"] == trade_id), None)
    if gone is None:
        return False
    check_sales(gone["symbol"], [t for t in trades if t["symbol"] == gone["symbol"] and t["id"] != trade_id])
    with closing(connect()) as con, con:
        con.execute("DELETE FROM trades WHERE id=?", (trade_id,))
    return True


def delete_all() -> None:
    with closing(connect()) as con, con:
        con.execute("DELETE FROM trades")


# --- Reading a broker's file ----------------------------------------------------------------------

COLUMNS = {
    "day": {"date", "trade date", "activity date", "run date", "transaction date", "date/time"},
    "symbol": {"symbol", "ticker", "instrument", "stock"},
    "side": {"side", "type", "action", "trans code", "transaction type", "buy/sell", "activity type", "transaction"},
    "shares": {"shares", "quantity", "qty", "units", "filled qty"},
    "price": {"price", "price per share", "trade price", "avg price", "average price", "fill price"},
    "fee": {"fee", "fees", "commission", "fees & comm", "commission/fees", "commissions"},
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


def read_csv(text: str) -> tuple[list[dict], list[str]]:
    """Trades in a broker's CSV file, and a message for each line left out."""
    lines = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    where: dict[str, list[int]] = {}
    # Brokers often put a title above the column names.
    for start, row in enumerate(lines[:40], 1):  # noqa: B007
        names = [re.sub(r"\s*\(.*\)|[.*]$", "", c.strip().lower()).strip() for c in row]
        where = {field: [i for i, n in enumerate(names) if n in known] for field, known in COLUMNS.items()}
        if all(where[f] for f in ("day", "symbol", "shares", "price")):
            break
    else:
        raise BadTrade("The first row must name the columns: date, symbol, side, shares and price.")

    def cell(row: list[str], field: str) -> str:
        return next((row[i].strip() for i in where[field] if i < len(row) and row[i].strip()), "")

    body = [(n, row) for n, row in enumerate(lines[start:], start + 1) if cell(row, "day") and cell(row, "symbol")]
    day_first = _day_first([cell(row, "day") for _, row in body])
    trades, problems, other = [], [], 0
    for n, row in body:
        try:
            shares = _amount(cell(row, "shares"))
            side = _side(" ".join(row[i] for i in where["side"] if i < len(row)), shares)
            if side is None or not shares or not cell(row, "price"):
                other += 1
                continue
            fee = sum(abs(_amount(row[i])) for i in where["fee"] if i < len(row))
            trade = {"symbol": cell(row, "symbol"), "side": side, "shares": abs(shares), "fee": fee}
            trades.append(
                tidy(trade | {"day": _day(cell(row, "day"), day_first), "price": _amount(cell(row, "price"))})
            )
        except ValueError:
            problems.append(f"Line {n}: a date or number could not be read.")
        except BadTrade as exc:
            problems.append(f"Line {n}: {exc}")
    if other:
        lines_are = "1 line is" if other == 1 else f"{other} lines are"
        problems.append(f"{lines_are} not a purchase or sale of shares, such as a dividend, a transfer or an option.")
    return trades, problems


def preview(text: str) -> dict:
    """What importing a file would do. A trade already saved is left out, so a file can be imported again."""
    trades, problems = read_csv(text)
    key = lambda t: tuple(round(t[f], 6) if isinstance(t[f], float) else t[f] for f in FIELDS[:-1])  # noqa: E731
    have = Counter(key(t) for t in saved())
    new = []
    for t in trades:
        if have[key(t)]:
            have[key(t)] -= 1
        else:
            new.append(t)
    unknown = set()

    def known(symbol: str) -> None:
        try:
            _history(symbol, min(date.fromisoformat(t["day"]) for t in new if t["symbol"] == symbol))
        except market.DataUnavailable:
            unknown.add(symbol)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(known, sorted({t["symbol"] for t in new})))
    problems += [f"{s}: no prices were found, so its trades are left out." for s in sorted(unknown)]
    new = [t for t in new if t["symbol"] not in unknown]
    return {"trades": new, "already": len(trades) - len(new) - sum(t["symbol"] in unknown for t in trades)} | {
        "problems": problems
    }


# --- Prices, splits and dividends -----------------------------------------------------------------


def is_split(ratio: float) -> bool:
    """Whether a ratio is a real split, such as 4:1 or 3:2.

    Yahoo also records a spin-off as a "split" with an odd ratio, such as 1281:1000. That moves the
    price but does not change how many shares anyone owns.
    """
    ratio = max(ratio, 1 / ratio)
    return abs(float(Fraction(ratio).limit_denominator(20)) - ratio) < 1e-4


def _history(symbol: str, since: date) -> dict:
    """Daily prices and dividends in today's shares."""
    age = (date.today() - since).days / 365
    frame = market.daily(symbol, next(y for y in (5, 10, 20, 50) if y > age + 0.1), False)
    none = pd.Series(0.0, index=frame.index)
    splits = frame.get("Stock Splits", none)
    splits = splits[splits > 0]
    real = splits[[is_split(r) for r in splits]]
    spun = splits.drop(real.index)
    after = pd.Series(1.0, index=frame.index)  # undoes Yahoo's price adjustment for spin-offs
    for day, ratio in spun.items():
        after[after.index < day] *= ratio
    return {
        "close": frame["Close"] * after,
        "low": frame["Low"] * after,
        "high": frame["High"] * after,
        "dividends": (frame.get("Dividends", none) * after).loc[lambda d: d > 0],
        "splits": real,
        "spun": [d.date() for d in spun.index],
    }


def in_todays_shares(trade: dict, splits: pd.Series) -> dict:
    factor = split_factor(splits, date.fromisoformat(trade["day"]))
    return {**trade, "shares": trade["shares"] * factor, "price": trade["price"] / factor}


def running(trades: list[dict]) -> list[float]:
    """Shares held after each trade. Purchases count first within a day."""
    held, out = 0.0, []
    for t in trades:
        held += t["shares"] if t["side"] == "buy" else -t["shares"]
        out.append(0.0 if abs(held) < DUST else held)
    return out


def _in_order(trades: list[dict]) -> list[dict]:
    return sorted(trades, key=lambda t: (t["day"], t["side"]))  # "buy" sorts before "sell"


def check_sales(symbol: str, trades: list[dict]) -> None:
    if not trades:
        return
    trades = _in_order(trades)
    splits = _history(symbol, date.fromisoformat(trades[0]["day"]))["splits"]
    trades = [in_todays_shares(t, splits) for t in trades]
    for t, held in zip(trades, running(trades), strict=True):
        if held < 0:
            raise BadTrade(
                f"By {_plain(t['day'])}, more {symbol} shares would be sold than were bought. "
                "Add the earlier purchases first."
            )


def held() -> list[str]:
    """Stocks the user still owns. symbols() also has the ones they sold."""
    grouped: dict[str, list[dict]] = {}
    for t in _in_order(saved()):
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


def _one(symbol: str, trades: list[dict]) -> dict:
    """Everything about one stock: its cash flows, its daily value and where it stands now."""
    history = _history(symbol, date.fromisoformat(trades[0]["day"]))
    trades = [in_todays_shares(t, history["splits"]) for t in trades]
    quote = watchlist.latest_quote(symbol)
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
                    f"Check your {symbol} trade on {_plain(t['day'])}: its price is far from the market price that day."
                )
    before = held.shift(1, fill_value=0.0)  # a dividend goes to whoever held the day before
    paid = history["dividends"] * before.reindex(history["dividends"].index).fillna(0)
    flows += [(d.date(), float(a)) for d, a in paid.items() if a > 0]
    first = date.fromisoformat(trades[0]["day"])
    for day in history["spun"]:
        if day > first and before.get(pd.Timestamp(day), 0) > 0:
            notes.append(
                f"{symbol} spun off part of its business on {_plain(day)}. Shares you received in the new "
                "company are not counted unless you add them."
            )
    spent = -sum(a for _, a in flows if a < 0)
    value = shares * quote["price"]
    gain = value + sum(a for _, a in flows)
    change = quote["change_pct"]
    return {
        "row": {
            "symbol": symbol,
            "name": quote["name"],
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
        "day_change": value * change / (100 + change) if change is not None else 0.0,
        "flows": flows,
        "daily": held * close,
        "notes": notes,
    }


def _sector(symbol: str) -> str:
    try:
        return market.profile(symbol)["sector"] or "Funds and other"
    except Exception:
        log.warning("No sector for %s", symbol, exc_info=True)
        return "Unknown"


def _against_market(flows: list[tuple[date, float]], today: date) -> tuple[pd.Series | None, float | None]:
    first = min(d for d, _ in flows)
    age = (date.today() - first).days / 365
    close = market.daily(MARKET[0], next(y for y in (5, 10, 20, 50) if y > age + 0.1), True)["Close"]
    quote = watchlist.latest_quote(MARKET[0])
    close = market.closes_to_now(close, quote["price"], quote["price_time"])
    series = same_money_in(close, flows)
    if series is None:
        return None, None
    return series, yearly_return(flows, float(series.iloc[-1]), today)


def view() -> dict:
    trades = saved()
    out = {"trades": trades[::-1], "holdings": [], "sold": [], "sectors": [], "curve": [], "notes": []}
    out |= {"total": None, "market": None}
    if not trades:
        return out
    grouped: dict[str, list[dict]] = {}
    for t in _in_order(trades):
        grouped.setdefault(t["symbol"], []).append(t)

    def one(symbol: str) -> dict | None:
        try:
            return _one(symbol, grouped[symbol])
        except Exception:
            log.warning("Could not value %s", symbol, exc_info=True)
            return None

    with ThreadPoolExecutor(6) as pool:
        found = dict(zip(grouped, pool.map(one, grouped), strict=True))
        missing = [s for s, f in found.items() if f is None]
        parts = [f for f in found.values() if f]
        held = [f["row"] for f in parts if f["row"]["shares"] > 0]
        sectors = dict(zip([r["symbol"] for r in held], pool.map(_sector, [r["symbol"] for r in held]), strict=True))
    value = sum(r["value"] for r in held)
    by_sector: Counter = Counter()
    for r in held:
        # Without every price the weights are unknown, not just the total.
        r["weight"] = 100 * r["value"] / value if value and not missing else None
        r["sector"] = sectors[r["symbol"]]
        by_sector[r["sector"]] += r["weight"] or 0
    out["holdings"] = sorted(held, key=lambda r: r["value"], reverse=True)
    out["sold"] = [f["row"] for f in parts if not f["row"]["shares"]]
    out["notes"] = [n for f in parts for n in f["notes"]]
    if missing:
        out["notes"].insert(0, f"No price is available for {', '.join(missing)}, so the totals cannot be worked out.")
        return out
    out["sectors"] = [{"name": n, "weight": w} for n, w in by_sector.most_common()]
    flows = [x for f in parts for x in f["flows"]]
    today = datetime.now(market.NY).date()
    out["total"] = {
        "value": value,
        "day_change": sum(f["day_change"] for f in parts),
        "gain": value + sum(a for _, a in flows),
        "dividends": sum(r["dividends"] for r in [*held, *out["sold"]]),
        "yearly": yearly_return(flows, value, today),
        "since": trades[0]["day"],
    }
    mine = pd.concat([f["daily"] for f in parts], axis=1).sort_index().ffill().fillna(0).sum(axis=1)
    mine = mine[mine.index >= pd.Timestamp(trades[0]["day"])]
    fund = None
    try:
        fund, yearly = _against_market(flows, today)
        out["market"] = {"name": MARKET[1], "value": None if fund is None else float(fund.iloc[-1]), "yearly": yearly}
    except Exception:
        log.warning("No index to compare with", exc_info=True)
    fund = fund.reindex(mine.index).ffill() if fund is not None else None
    out["curve"] = [
        {"date": d.date().isoformat(), "value": round(float(v), 2)}
        | {"market": None if fund is None else clean(round(float(fund[d]), 2))}
        for d, v in mine.items()
    ]
    return out
