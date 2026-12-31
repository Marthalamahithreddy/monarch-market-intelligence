"""Shares the user received because a company they own split off a part of itself.

MMI finds the day in the prices, and the new company in its own list or in the SEC's files. Nothing is added until the
user agrees, because only their broker knows what really arrived. The shares are saved as a purchase, paid for with what
the old company lost in value that day, so that the two together show neither a gain nor a loss from it.
"""

import logging
import math
import threading
from datetime import date, timedelta

import pandas as pd

from . import accounts, backup, config, market, origins, portfolio, practice, spun
from .financials import split_factor
from .portfolio import BadTrade

log = logging.getLogger(__name__)
LATE = timedelta(days=15)  # within which a new company has a first price, or it has none at all
MONTH = timedelta(days=45)  # in which someone may have typed the shares in by hand
EARLY = timedelta(days=30)  # by which a new company can trade before it is handed out. The most among 60 was 21
_asking = threading.Lock()  # one at a time is enough for the SEC


def _worth_each(symbol: str, day: date) -> float | None:
    """The first price of a new company, for one share as it was then. None if there is none any more."""
    try:
        history = portfolio._history(symbol, day)
    except Exception:
        return None
    close = history["close"][history["close"].index >= pd.Timestamp(day)].dropna()
    if close.empty or close.index[0].date() - day > LATE or not close.iloc[0] > 0:
        return None
    return float(close.iloc[0]) * split_factor(history["splits"], day)


def _new_price(symbol: str, day: date) -> float | None:
    """The first price of something that began to trade around that day. Others have nothing to do with it."""
    try:
        close = portfolio._history(symbol, day - 2 * EARLY)["close"].dropna()
    except Exception:
        return None
    return _worth_each(symbol, day) if len(close) and close.index[0].date() >= day - EARLY else None


def learn(symbol: str, history: dict) -> bool:
    """Ask the SEC about each day that looks like a spin-off and is not known. Whether something was found.

    A part worth half or a third of the company gives a clean ratio, so what looks like a split of up to 2 to 1 is
    asked about too. SNX in 2020 was such a one.
    """
    if not config.sec_identity():
        return False
    news = False
    for kind_of in ("spun", "splits"):
        for at, ratio in history[kind_of].items():
            day, before = at.date(), history["close"][history["close"].index < at].dropna()
            if not 1 < ratio <= (2 if kind_of == "splits" else math.inf) or before.empty:
                continue
            with _asking:
                if spun.is_answered(symbol, day):
                    continue
                price = float(before.iloc[-1]) * split_factor(history["splits"], day - timedelta(days=1))
                try:
                    found = origins.find(symbol, day, price * (1 - 1 / ratio), _new_price)
                except Exception:
                    log.warning("The SEC could not be asked about %s on %s", symbol, day, exc_info=True)
                    continue
                spun.keep(symbol, day, found)
            news |= bool(found)
    return news


def learn_all() -> None:
    """Look ahead for everything the user owns or practises with, so that no page has to wait for it."""
    first: dict[str, str] = {}
    for t in [*portfolio.saved(), *practice.trades()]:
        if portfolio.kind(t["symbol"]) == "share":
            first[t["symbol"]] = min(t["day"], first.get(t["symbol"], t["day"]))
    for symbol, day in first.items():
        try:
            learn(symbol, portfolio._history(symbol, date.fromisoformat(day)))
        except market.DataUnavailable:
            continue  # it left the market


def _parts(symbol: str, day: date, whole: float, shares: float) -> list[dict]:
    """The new companies MMI knows of: how many shares, and how the lost value divides between them."""
    out = [
        {"symbol": s, "shares": round(shares * each, 6), "price": _worth_each(s, day)}
        for s, each in spun.parts(symbol, day).items()
    ]
    if all(p["price"] for p in out):
        total = sum(p["shares"] * p["price"] for p in out)
        return [{**p, "worth": whole * p["shares"] * p["price"] / total} for p in out]
    return [{**p, "worth": None} for p in out]


def _of(symbol: str, trades: list[dict]) -> list[dict]:
    """Every spin-off of one company while an account held it. `trades` are the account's own, of every stock."""
    mine = [t for t in trades if t["symbol"] == symbol]
    since = date.fromisoformat(mine[0]["day"])
    history = portfolio._history(symbol, since)
    if learn(symbol, history):
        history = portfolio._history(symbol, since)  # what looked like a split may be a spin-off
    out = []
    for at, ratio in history["spun"].items():
        day = at.date()
        before = [portfolio.in_todays_shares(t, history["splits"]) for t in mine if t["day"] < day.isoformat()]
        owned = portfolio.running(before)[-1] if before else 0.0
        earlier = history["close"][history["close"].index < at].dropna()
        if owned <= 0 or ratio <= 1 or earlier.empty:
            continue
        value = owned * float(earlier.iloc[-1])
        # As they were counted before the day, on which the company may also have merged its shares.
        held = owned / split_factor(history["splits"], day - timedelta(days=1))
        whole = value * (1 - 1 / ratio)
        out.append(
            {"day": day, "held": held, "value": value, "worth": whole, "parts": _parts(symbol, day, whole, held)}
        )
    return out


def _typed(part: dict, day: date, trades: list[dict]) -> dict | None:
    """A purchase that the user made up for these shares before MMI could add them."""
    for t in trades:
        near = -LATE <= date.fromisoformat(t["day"]) - day <= MONTH
        if t["symbol"] == part["symbol"] and t["side"] == "buy" and not t["source"] and near:
            if part["shares"] - 1 < t["shares"] <= part["shares"] * 1.001:
                return t
    return None


def waiting(scope: str = "all") -> list[dict]:
    """Shares the user may have received and has not added, the latest first."""
    every, ids, out = accounts._all_trades(), accounts.within(scope), []
    for account in (a for a in accounts.saved() if a["id"] in ids):
        trades = [t for t in every if t["account"] == account["id"]]
        for symbol in sorted({t["symbol"] for t in trades if portfolio.kind(t["symbol"]) == "share"}):
            try:
                found = _of(symbol, trades)
            except Exception:
                log.warning("Spin-offs of %s could not be checked", symbol, exc_info=True)
                continue
            for f in found:
                day = f["day"].isoformat()
                added = {t["symbol"] for t in portfolio.given_away(symbol, trades) if t["day"] == day}
                left = [p for p in f["parts"] if p["symbol"] not in added]
                if added and not left:
                    continue
                base = {"from": symbol, "day": day, "account": account["id"], "held": f["held"], "worth": f["worth"]}
                for p in left or [{"symbol": None, "shares": None, "price": None, "worth": None}]:
                    twin = _typed(p, f["day"], trades) if p["symbol"] else None
                    out.append(
                        base
                        | {
                            "symbol": p["symbol"],
                            "shares": p["shares"],
                            "worth": p["worth"] or f["worth"],
                            "gone": bool(p["symbol"]) and p["worth"] is None,  # no prices, so it cannot be valued
                            "typed": twin and {k: twin[k] for k in ("day", "shares", "price")},
                        }
                    )
    return sorted(out, key=lambda x: (x["day"], x["from"]), reverse=True)


def add(source: str, day: date, account: int, symbol: str, shares: float, cash: bool) -> None:
    """Save shares received. With `cash`, the broker sold the part of a share that was left over, as most do."""
    trades = [t for t in accounts._all_trades() if t["account"] == account]
    if not any(t["symbol"] == source for t in trades):
        raise BadTrade(f"You have no trades in {source} in that account.")
    found = next((f for f in _of(source, trades) if f["day"] == day), None)
    if found is None:
        raise BadTrade(f"MMI found no spin-off of {source} on that day while you held it.")
    if not (math.isfinite(shares) and shares > 0):
        raise BadTrade("Shares must be above zero.")
    saved = [t for t in portfolio.given_away(source, trades) if t["day"] == day.isoformat()]
    if symbol in {t["symbol"] for t in saved}:
        raise BadTrade(f"You already added {symbol} from {source}.")
    part = next((p for p in found["parts"] if p["symbol"] == symbol), None)
    if part and shares > part["shares"] * 1.001 + 0.001:
        raise BadTrade(
            f"For {found['held']:,.6g} shares of {source} you got at most {part['shares']:,.6g} of {symbol}."
        )
    price_then = _worth_each(symbol, day)
    if price_then is None:
        raise BadTrade(f"{symbol} has no prices from that day, so MMI cannot value it.")
    if part and part["worth"]:
        worth, all_of = part["worth"], part["shares"]
    else:
        worth, all_of = found["worth"] - sum(t["shares"] * t["price"] for t in saved), shares
        # A wrong ticker or a slip in the number would otherwise turn into a made-up gain.
        if not 0.5 <= shares * price_then / worth <= 2:
            raise BadTrade(
                f"{shares:,.6g} shares of {symbol} were worth about ${shares * price_then:,.0f} that day, but {source} "
                f"split off about ${worth:,.0f}. Check the ticker and the number of shares."
            )
    price = worth / all_of
    new = portfolio.tidy(
        {"symbol": symbol, "day": day, "side": "buy", "shares": shares, "price": price, "fee": 0}
        | {"source": source, "part": shares * price / found["value"]}
    )
    over = round(shares - math.floor(shares + 1e-6), 6)
    rows = [new]
    if cash and over > 0:
        rows.append({**new, "side": "sell", "shares": over, "source": None, "part": None})
    twin = _typed(part, day, trades) if part else None
    backup.before("adding shares from a spin-off")
    portfolio.add(rows, account, instead_of=twin and twin["id"])
