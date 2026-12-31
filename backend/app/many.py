"""One rule on many stocks, because a good result on a single one can be luck.

The stocks are chosen without looking at how they did: the S&P 500 is sorted by sector and ticker, and every
seventeenth or so is taken. All of them are still in the index, so companies that failed are missing.
"""

import pandas as pd

from . import feeds, market, past, portfolio, saving, strategy, watchlist
from .screener import clean

MOST = 30


def spread() -> list[str]:
    known = market.members().sort_values(["sector", "symbol"])["symbol"].tolist()
    return [known[int((i + 0.5) * len(known) / MOST)] for i in range(MOST)] if len(known) > MOST else known


def mine() -> list[str]:
    """What the user owns, then what is on the watchlist."""
    return list(dict.fromkeys(portfolio.held() + watchlist.saved()[0]))


def stocks(which: str) -> dict:
    found = mine() if which == "mine" else spread()
    return {"symbols": found[:MOST], "of": len(found)}


def prices(symbol: str, adjusted: bool) -> pd.DataFrame:
    """A day old is good enough here. They are read again each time, so that 30 stocks do not stay in memory."""
    path = market.daily_path(symbol, market.ALL_YEARS, adjusted)
    if market.is_recent(path, 24):
        return feeds.table(path)
    return market.daily.__wrapped__(symbol, market.ALL_YEARS, adjusted)


def one(symbol: str, rule: str, fee: float, amount: float, fall: float) -> dict:
    """How the rule did on one stock, next to holding it or to buying it every month."""
    if rule == "monthly":
        raise ValueError("Buying every month is what the other rules are compared with.")
    if rule in saving.RULES:
        adjusted, plain = prices(symbol, True), prices(symbol, False)
        out = saving.against_monthly(adjusted, plain, fee, amount, fall, past.interest(adjusted.index))
        return out | {"symbol": symbol, "since": out["since"].date().isoformat()}
    df = prices(symbol, True)
    prep = strategy.prepare(df, rule, past.interest(df.index))
    equity, hold, _, _ = strategy.against_holding(prep, fee)
    done, held = strategy.stats(equity, prep), strategy.stats(hold, prep)
    return {
        "symbol": symbol,
        "since": equity.index[1].date().isoformat(),
        "rule": clean(done["annual_return"]),
        "other": clean(held["annual_return"]),
        "rule_drop": done["max_drawdown"],
        "other_drop": held["max_drawdown"],
    }
