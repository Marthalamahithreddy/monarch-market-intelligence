"""Whether MMI has as many shares as the user's broker shows, and what could explain a difference.

The user types what the broker shows. Each cause that MMI can test is tried: if it accounts for the difference to the
last digit, or nearly so for reinvested dividends, it `fits`. Otherwise MMI names what may play a part and says that a
trade is missing. Nothing is saved, and nothing is corrected before the user agrees.
"""

import logging
from collections.abc import Callable
from datetime import date, timedelta
from functools import cached_property

import pandas as pd

from . import accounts, backup, portfolio, regular, spinoffs
from .financials import split_factor
from .portfolio import BadTrade

log = logging.getLogger(__name__)
NEARLY = 0.02  # part by which reinvested dividends since some later day may miss the difference
LITTLE = 0.001  # part of a holding that its reinvested dividends may be off by, since MMI estimates their prices


def _exactness(symbol: str, typed: str) -> float:
    """How far apart two equal numbers can be, because brokers show fewer digits: 12.34 can be 12.3499."""
    digits = len(typed.partition(".")[2])
    least = portfolio.dust(symbol)
    return max(least, 1.01 * 10**-digits) if digits >= 2 else 10 * least


def _n(shares: float) -> str:
    return f"{round(shares, 4 if shares >= 1 else 8):,.10g}"


def _of(symbol: str, shares: float) -> str:
    if portfolio.kind(symbol) != "share":
        return f"{_n(shares)} {portfolio.called(symbol)}"
    return f"{_n(shares)} {'share' if _n(shares) == '1' else 'shares'}"


class _Account:
    """What MMI knows about one account. The slow parts are only worked out if a difference asks for them."""

    def __init__(self, account: int):
        self.id, self.names = account, portfolio.names()
        if account not in self.names:
            raise BadTrade("That account no longer exists.")
        self.every = accounts._all_trades()

    def trades(self, symbol: str, account: int | None = None) -> list[dict]:
        account = self.id if account is None else account
        return [t for t in self.every if (t["account"], t["symbol"]) == (account, symbol)]

    @cached_property
    def spun(self) -> list[dict]:
        return [s for s in spinoffs.waiting(str(self.id)) if s["symbol"] and not s["gone"]]

    @cached_property
    def plans(self) -> list[dict]:
        return regular.view(str(self.id))


def _held(trades: list[dict], splits: pd.Series) -> float:
    return portfolio.running([portfolio.in_todays_shares(t, splits) for t in trades])[-1] if trades else 0.0


# --- Causes that can be tested ----------------------------------------------------------------------
# Each gets the difference: above zero if the broker shows more.


def _before_split(symbol: str, trades: list[dict], splits: pd.Series, off: float, exact: float) -> dict | None:
    """Old trades typed in with today's number of shares. MMI then multiplies them once too often."""
    entered = {t["id"]: t for t in portfolio.saved()}
    old = []
    for t in trades:
        factor = split_factor(splits, date.fromisoformat(t["day"]))
        if factor != 1 and entered.get(t["id"], {}).get("shares") == t["shares"]:
            old.append((t, t["shares"] * (1 - factor) * (1 if t["side"] == "buy" else -1)))
    for some in ([old] if len(old) > 1 else []) + [[o] for o in old]:
        if abs(sum(change for _, change in some) - off) <= exact:
            days = [date.fromisoformat(t["day"]) for t, _ in some]
            split = min(d.date() for d in splits.index if d.date() > min(days))
            which = f"your trade on {portfolio._plain(days[0])}" if len(some) == 1 else f"your {len(some)} older trades"
            say = (
                f"{symbol} split its shares on {portfolio._plain(split)}. It fits if you typed {which} with the "
                "number of shares after the split, not the number at the time."
            )
            return {"kind": "split", "fits": True, "say": say, "trades": [t["id"] for t, _ in some]}
    return None


def _twice(symbol: str, trades: list[dict], splits: pd.Series, off: float, exact: float) -> dict | None:
    """The same trade saved two times, such as once by hand and once from a file."""
    side = "sell" if off > 0 else "buy"
    entered = {t["id"]: t["shares"] for t in portfolio.saved()}
    mine = [t for t in trades if t["side"] == side and not t["source"] and entered.get(t["id"]) == t["shares"]]
    for i, a in enumerate(mine):
        for b in mine[i + 1 :]:
            size = portfolio.in_todays_shares(b, splits)["shares"]
            if portfolio._alike(a, b) and abs(size - abs(off)) <= exact:
                what = "sale" if side == "sell" else "purchase"
                days = " and ".join(dict.fromkeys(portfolio._plain(t["day"]) for t in (a, b)))
                say = f"You may have saved one {what} twice: {_of(symbol, b['shares'])} on {days}."
                return {"kind": "twice", "fits": True, "say": say, "trades": [b["id"]]}
    return None


def _spun_off(of: _Account, symbol: str, off: float) -> dict | None:
    found = next((s for s in of.spun if s["symbol"] == symbol), None)
    if not found:
        return None
    # Most brokers pay cash for the part of a share that is left over.
    fits = -0.001 <= found["shares"] - off < 1
    say = f"{found['from']} split off {symbol} on {portfolio._plain(found['day'])}, and those shares are not added yet."
    return {"kind": "spin-off", "fits": fits, "say": say}


def _due(of: _Account, symbol: str, splits: pd.Series, off: float) -> dict | None:
    due = [t for p in of.plans if p["symbol"] == symbol for t in p["due"]]
    if not due:
        return None
    total = sum(portfolio.in_todays_shares(t, splits)["shares"] for t in due)
    one = len(due) == 1
    say = f"MMI still waits for your answer about {'one purchase' if one else f'{len(due)} purchases'}"
    return {"kind": "due", "fits": abs(total - off) <= regular.FITS * off, "say": f"{say} of {_of(symbol, total)}."}


def _reinvested(of: _Account, symbol: str, off: float, exact: float) -> dict | None:
    """Shares bought with dividends: with all of them, or with those since the day the user turned it on."""
    if portfolio.kind(symbol) != "share" or any(p["symbol"] == symbol and p["every"] == "dividend" for p in of.plans):
        return None
    try:
        bought = regular.Reinvested(symbol, of.id)
    except BadTrade:
        return None
    rows = bought.rows("")
    total, fresh = bought.total(rows), [t for t in rows if t["add"]]
    if not fresh:
        return None
    base = {"kind": "reinvested", "since": fresh[0]["planned"], "shares": off}
    if abs(total - off) <= regular.FITS * off:
        return base | {"fits": True, "say": "It fits if your broker buys more shares with every dividend."}
    if off > total:
        say = f"Dividends would have bought {_of(symbol, total)} at most, so something else is missing too."
        return base | {"fits": False, "say": say, "shares": None}
    if abs(off - round(off)) <= exact:
        return None  # dividends hardly ever buy whole shares
    low, high = 0, len(fresh) - 1  # the later it began, the fewer shares it bought
    since = lambda i: bought.total(bought.rows(fresh[i]["planned"]))  # noqa: E731
    while low < high:
        middle = (low + high) // 2
        low, high = (middle + 1, high) if since(middle) > off else (low, middle)
    best = min({max(low - 1, 0), low}, key=lambda i: abs(since(i) - off))
    if abs(since(best) - off) > max(NEARLY * off, exact):
        say = f"Reinvested dividends may be a part of it. All of them together would have bought {_of(symbol, total)}."
        return base | {"fits": False, "say": say, "shares": None}
    day = fresh[best]["planned"]
    say = f"It fits if your broker has bought more shares with each dividend since about {portfolio._plain(day)}."
    return base | {"fits": True, "say": say, "since": day}


def _elsewhere(of: _Account, symbol: str, splits: pd.Series, off: float, exact: float) -> dict | None:
    for account, name in of.names.items():
        if account == of.id:
            continue
        there = _held(of.trades(symbol, account), splits)
        if there > portfolio.dust(symbol) and there >= off - exact:
            say = f"MMI has {_of(symbol, there)} of {portfolio.called(symbol)} in {name}."
            fits = abs(there - off) <= exact
            say += " If your broker moved them, use Move shares to another account below." if fits else ""
            return {"kind": "account", "fits": fits, "say": say}
    return None


def _rounded_off(symbol: str, shown: float, ours: float) -> dict | None:
    """A merger or split leaves a part of a share, which most brokers pay out."""
    if portfolio.kind(symbol) == "share" and shown and shown == int(ours) and ours - shown < 1:
        say = f"Your broker may have paid you cash for {_n(ours - shown)} of a share. Write it down as a sale."
        return {"kind": "sale", "fits": True, "say": say}
    return None


def _missing(symbol: str, off: float, shown: float) -> dict:
    """What is left when nothing fits."""
    if off > 0:
        say = f"A purchase of {_of(symbol, off)} is missing. Your broker's history shows its day and price."
        return {"kind": "purchase", "fits": False, "say": say}
    went, them = ("it went", "it") if _n(-off) == "1" else ("they went", "them")
    gone = f"A sale of {_of(symbol, -off)} is missing." if shown else "Your broker shows none, so a sale is missing."
    return {"kind": "sale", "fits": False, "say": f"{gone} If {went} to another account, move {them} instead."}


def _reasons(of: _Account, symbol: str, trades: list[dict], splits: pd.Series, shown: float, off: float, exact: float):
    size = abs(off)
    tests: list[Callable[[], dict | None]] = [
        lambda: _before_split(symbol, trades, splits, off, exact),
        lambda: _twice(symbol, trades, splits, off, exact),
    ]
    if off > 0:
        tests += [
            lambda: _spun_off(of, symbol, size),
            lambda: _due(of, symbol, splits, size),
            lambda: _reinvested(of, symbol, size, exact),
            lambda: _elsewhere(of, symbol, splits, size, exact),
        ]
    else:
        tests.append(lambda: _rounded_off(symbol, shown, shown - off))
    found = []
    for test in tests:
        try:
            found.append(test())
        except Exception:
            log.warning("One cause could not be checked for %s", symbol, exc_info=True)
    found = [f for f in found if f]
    return [f for f in found if f["fits"]] or [*found, _missing(symbol, off, shown)]


# --- The check --------------------------------------------------------------------------------------


def _one(of: _Account, symbol: str, typed: str) -> dict:
    trades, shown = of.trades(symbol), float(typed)
    out = {"symbol": symbol, "shown": shown, "ours": None, "state": "unknown", "why": []}
    first = date.fromisoformat(trades[0]["day"]) if trades else date.today() - timedelta(days=30)
    try:
        splits = portfolio.own_history(symbol, first)["splits"]
    except Exception:
        log.warning("%s could not be compared", symbol, exc_info=True)
        say = f"MMI finds no prices for {portfolio.called(symbol)}, so it cannot compare it. Check the ticker."
        return out | {"why": [{"kind": "unknown", "fits": False, "say": say}]}
    ours, exact = _held(trades, splits), _exactness(symbol, typed)
    off = shown - ours
    out |= {"ours": ours}
    if abs(off) <= exact:
        return out | {"state": "same"}
    if abs(off) <= LITTLE * shown and any(p["symbol"] == symbol and p["every"] == "dividend" for p in of.plans):
        return out | {"state": "close"}
    why = _reasons(of, symbol, trades, splits, shown, off, exact)
    return out | {"state": "more" if off > 0 else "less", "why": why}


def holds(account: int) -> list[dict]:
    """What MMI has in one account, to type the broker's numbers next to."""
    of, out = _Account(account), []
    for symbol in dict.fromkeys(t["symbol"] for t in of.every if t["account"] == account):
        trades = of.trades(symbol)
        try:
            shares = _held(trades, portfolio.own_history(symbol, date.fromisoformat(trades[0]["day"]))["splits"])
        except Exception:
            log.warning("The shares of %s could not be counted", symbol, exc_info=True)
            shares = None
        if shares != 0:
            out.append({"symbol": symbol, "shares": shares})
    return sorted(out, key=lambda h: h["symbol"])


def check(account: int, shown: list[dict]) -> list[dict]:
    """Each thing the user typed, in the same order, next to what MMI has."""
    of, typed = _Account(account), {}
    for s in shown:
        if s["shares"].strip(".") == "":
            continue
        symbol = s["symbol"].strip().upper().replace(".", "-")
        portfolio.tidy({"symbol": symbol, "day": date.today() - timedelta(days=7), "side": "buy"} | _SOME)
        if symbol in typed:
            raise BadTrade(f"{portfolio.called(symbol)} is there twice. Add the two numbers up.")
        typed[symbol] = s["shares"]
    if not typed:
        raise BadTrade("Type at least one number of shares.")
    return [_one(of, symbol, shares) for symbol, shares in typed.items()]


_SOME = {"shares": 1, "price": 1, "fee": 0}  # only the ticker matters


def as_they_were(ids: list[int]) -> None:
    """Turn trades typed in with today's number of shares into the shares and price of their day."""
    trades = [t for t in portfolio.saved() if t["id"] in set(ids)]
    if len(trades) != len(set(ids)) or len({t["symbol"] for t in trades}) != 1:
        raise BadTrade("These trades have changed. Check again.")
    history = portfolio.own_history(trades[0]["symbol"], min(date.fromisoformat(t["day"]) for t in trades))
    new = {}
    for t in trades:
        day = pd.Timestamp(t["day"])
        factor = split_factor(history["splits"], day.date())
        if factor == 1:
            raise BadTrade(f"No split came after {portfolio._plain(t['day'])}.")
        # The price is either today's too, or already the one of that day.
        close = history["close"][history["close"].index <= day]
        near = float(close.iloc[-1]) if len(close) else t["price"]
        in_todays = abs(t["price"] / near - 1) < abs(t["price"] / (near * factor) - 1)
        new[t["id"]] = {
            "shares": round(t["shares"] / factor, 8),
            "price": round(t["price"] * factor, 8) if in_todays else t["price"],
        }
    backup.before("correcting trades from before a split")
    portfolio.change(new)
