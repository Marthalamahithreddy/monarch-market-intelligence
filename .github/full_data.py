"""Puts something into every table and every column that MMI keeps for a user, to rehearse an update with full data.

Run it inside `backend`, with the Python of the version to fill: python full_data.py
A version makes its own tables here, and gets only the columns it knows, so older versions can be filled too. A test
in backend/tests/test_full_data.py fails as soon as MMI keeps something new that is missing below.
"""

import importlib
import json
import pkgutil
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta


def ago(days: float) -> str:
    """A moment some days back. Messages are deleted after 90 days, so none of these can be a fixed date."""
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")


def day(days: float) -> str:
    return ago(days)[:10]


def rows() -> dict[str, list[dict]]:
    order = {"symbol": "KO", "side": "buy"}
    done = {"status": "filled", "at": ago(40), "price": 61.5, "filled": 8.125}
    cheap = {"scope": "all", "sectors": ["Energy"], "ranges": {"pe": {"min": None, "max": 15}}}
    long_name = "Mum’s “house” fund, 50% – für später 🏠"
    return {
        # portfolio.db
        "accounts": [
            {"id": 1, "name": "Everyday", "owner": "", "retirement": 0},
            {"id": 2, "name": "Roth IRA", "owner": "Zoë", "retirement": 1},
        ],
        "trades": [
            {"id": 1, "symbol": "AAPL", "day": "2020-01-06", "side": "buy", "shares": 10, "price": 299.8, "fee": 1.25,
             "account": 1, "source": None, "part": None},
            {"id": 2, "symbol": "AAPL", "day": "2024-05-07", "side": "sell", "shares": 4.5, "price": 182.4, "fee": 0,
             "account": 1, "source": None, "part": None},
            {"id": 3, "symbol": "GE", "day": "2019-03-01", "side": "buy", "shares": 80, "price": 10.39, "fee": 0,
             "account": 1, "source": None, "part": None},
            {"id": 4, "symbol": "GEV", "day": "2024-04-02", "side": "buy", "shares": 2.5, "price": 141.6, "fee": 0,
             "account": 1, "source": 3, "part": 0.2},
            {"id": 5, "symbol": "BND", "day": "2023-03-01", "side": "buy", "shares": 20.123456, "price": 71.5, "fee": 0,
             "account": 2, "source": None, "part": None},
            {"id": 6, "symbol": "BTC-USD", "day": "2024-02-01", "side": "buy", "shares": 0.05, "price": 43000, "fee": 3,
             "account": 1, "source": None, "part": None},
        ],
        "moves": [{"id": 1, "symbol": "AAPL", "day": "2023-06-01", "shares": 2, "source": 1, "target": 2}],
        "own": [
            {"id": 1, "account": 1, "kind": "cash", "name": "Savings", "value": 4200.5, "day": day(20)},
            {"id": 2, "account": 2, "kind": "property", "name": long_name, "value": 250000, "day": day(400)},
        ],
        "mix": [{"kind": "fund", "percent": 60}, {"kind": "stock", "percent": 40}],
        "goals": [
            {"id": 1, "name": long_name, "amount": 150000, "until": "2040-06", "monthly": 400, "stocks": 60,
             "counts": "all", "saved": 0, "noted": day(30), "began": day(200), "first": 12000.5, "fee": 0.1, "tax": 15,
             "bonds": 40, "rise": 2.5,
             "sums": '[{"month": "2039-05", "amount": -9000, "name": "A car"}]'},
            {"id": 2, "name": "A car", "amount": 20000, "until": "2030-01", "monthly": 0, "stocks": 0,
             "counts": "typed", "saved": 5000, "noted": day(10), "began": day(10), "first": 5000, "fee": 0, "tax": 0,
             "bonds": 0, "rise": 0, "sums": "[]"},
        ],
        "regular": [
            {"id": 1, "symbol": "SPY", "account": 2, "amount": 250, "every": "month", "since": "2024-01-10",
             "done": day(35)},
        ],
        "notes": [
            {"symbol": "AAPL", "text": "Why I own it:\n“loyal” customers – 顧客 🍏, it's 100% me", "written": day(90)},
        ],
        "conditions": [
            {"id": 1, "symbol": "AAPL", "kind": "debt", "value": 50, "met_since": None, "known": 0},
            {"id": 2, "symbol": "AAPL", "kind": "price_below", "value": 120.5, "met_since": day(3), "known": 1},
        ],
        # practice.db
        "account": [{"id": 1, "cash": 10000, "started": ago(60), "fund_price": 640.25}],
        "orders": [
            {"id": 1, **order, "dollars": 500, "placed": ago(40), "why": "report", **done},
            {"id": 2, **order, "shares": 3, "limit_price": 55.5, "placed": ago(2), "status": "waiting"},
            {"id": 3, **order, "shares": 900, "placed": ago(30), "status": "refused", "at": ago(29),
             "reason": "There was not enough cash."},
            {"id": 4, "symbol": "KO", "side": "sell", "shares": 2, "limit_price": 5000, "stop_price": 1,
             "placed": ago(3), "status": "guarding"},
            {"id": 5, **order, "dollars": 100, "limit_price": None, "then_stop": 1, "then_target": 5000,
             "placed": ago(20), "status": "cancelled", "at": ago(19)},
        ],
        "interest": [{"account": 0, "day": day(60), "amount": 0}, {"account": 0, "day": day(25), "amount": 3.21}],
        "replays": [
            {"id": 1, "symbol": "KO", "start": "2011-03-04", "choices": json.dumps([0, 50, *[100] * 50]),
             "ended": ago(3), "yours": 8.25, "held": 11.5, "fund": -1.75},
            {"id": 2, "symbol": "MSFT", "start": "2015-06-05", "choices": json.dumps([100, 100, 0])},
        ],
        "rules": [
            {"id": 1, "symbol": "SPY", "strategy": "fall", "amount": 100, "monthly": 1, "fall": 10, "started": ago(50),
             "fund_price": 650.5, "skipped": f"buy {day(20)}"},
            {"id": 2, "symbol": "KO", "strategy": "trend", "amount": 1000, "monthly": 0, "setting": 50, "stop": 2.5,
             "target": 6, "started": ago(45), "fund_price": 648},
        ],
        "rule_orders": [
            {"id": 1, "rule": 1, **order, "dollars": 100, "placed": ago(40), "why": "years", **done},
            {"id": 2, "rule": 2, **order, "shares": 2, "limit_price": 50, "placed": ago(30),
             "status": "refused", "at": ago(29), "reason": "There was not enough cash."},
            {"id": 3, "rule": 2, **order, "shares": 1, "limit_price": 5, "stop_price": 1, "then_stop": 1,
             "then_target": 5000, "placed": ago(30), "status": "cancelled", "at": ago(29)},
        ],
        # watchlist.db
        "stocks": [{"symbol": "KO"}, {"symbol": "MSFT"}],
        "settings": [{"id": 1, "threshold": 3}],
        "sent": [{"channel": "MMI", "id": "list", "at": ago(50)}, {"channel": "telegram", "id": "KO 1", "at": ago(5)}],
        "coming": [
            {"symbol": "KO", "name": "The Coca-Cola Company", "fund": 0, "date": day(-20), "confirmed": 1,
             "time": "before", "checked": ago(0.5), "tried": ago(0.5)},
        ],
        "reminders": [{"id": 1, "remind": 1, "reason": 1}],
        "fed_reminder": [{"id": 1, "remind": 1}],
        "monthly": [{"id": 1, "tell": 1, "send": 0, "since": day(50)}],
        "report_rules": [{"id": 1, "tell": 1, "debt": 10, "figures": 50, "claims": 0, "own": 1}],
        "page_order": [
            {"id": 1, "sections": json.dumps(["debt", "price", "outlook"]), "away": json.dumps(["outlook"])},
        ],
        "rivals": [{"id": 1, "name": "Coke or Pepsi", "symbols": json.dumps(["KO", "PEP"])}],
        "price_alerts": [
            {"id": 1, "symbol": "KO", "price": 1.5, "rises": 0, "made": ago(9), "checked": ago(1)},
            {"id": 3, "symbol": "AAPL", "price": 1.25, "rises": 0, "made": ago(8), "checked": ago(1),
             "percent": -99, "start": "now", "base": 125},
            {"id": 2, "symbol": "MSFT", "price": 300, "rises": 1, "made": ago(9), "checked": ago(4), "hit_at": ago(4),
             "hit_price": 300.25},
        ],
        "groups": [{"id": 1, "name": long_name}, {"id": 2, "name": "Empty"}],
        "members": [{"list": 1, "symbol": "KO"}],
        "notices": [
            {"id": "price 2", "at": ago(4), "kind": "price", "symbol": "MSFT", "title": "MSFT rose to $300.00",
             "text": "You asked to be told at $300.00.", "seen": 1},
        ],
        # screens.db
        "screens": [
            {"id": 1, "name": long_name, "filters": json.dumps(cheap), "matches": json.dumps(["CVX", "XOM"]),
             "entered": json.dumps(["CVX"]), "departed": json.dumps(["COP"]), "changed_at": ago(6)},
        ],
    }  # fmt: skip


def make_tables() -> None:
    """Each part of MMI makes its own tables when it first opens its file."""
    import app

    for part in pkgutil.iter_modules(app.__path__):
        module = importlib.import_module(f"app.{part.name}")
        for name in ("connect", "_connect"):
            if callable(connect := getattr(module, name, None)):
                connect().close()


def fill() -> None:
    from app import backup

    make_tables()
    new = rows()
    for path in backup._files().values():
        with closing(sqlite3.connect(path, timeout=10)) as con, con:
            for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                known = {c[1] for c in con.execute(f"PRAGMA table_info({table})")}
                for row in new.get(table, []):
                    row = {k: v for k, v in row.items() if k in known}
                    marks = ", ".join(f":{k}" for k in row)
                    con.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(row)}) VALUES ({marks})", row)


if __name__ == "__main__":
    sys.path.insert(0, ".")
    fill()
    from app import config

    print(config.DATA)
