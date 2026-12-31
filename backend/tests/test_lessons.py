"""What the practice trades teach."""

import json
from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import lessons, market, practice, watchlist
from app.main import app

client = TestClient(app)
DAYS = pd.bdate_range("2025-01-01", datetime.now(market.NY).date())


def bars(path):
    frame = pd.DataFrame({"Close": path, "High": path, "Low": path, "Open": path}, index=DAYS, dtype=float)
    return frame.assign(**{"Stock Splits": 0.0, "Dividends": 0.0})


@pytest.fixture
def world(monkeypatch):
    prices = {"SPY": bars(100.0), "UPP": bars(20.0), "DWN": bars(5.0)}

    def quote(symbol):
        if symbol not in prices:
            raise market.DataUnavailable("no price")
        at = pd.Timestamp(DAYS[-1]).tz_localize(market.NY).timestamp() + 16 * 3600
        return {"name": symbol, "price": float(prices[symbol]["Close"].iloc[-1]), "price_time": at, "change_pct": 0.0}

    def daily(symbol, *_):
        if symbol not in prices:
            raise market.DataUnavailable("no history")
        return prices[symbol]

    monkeypatch.setattr(market, "daily", daily)
    monkeypatch.setattr(watchlist, "latest_quote", quote)
    monkeypatch.setattr(practice, "_quote", quote)
    return prices


def order(symbol, side, day, shares, price, why=None):
    at = f"{day}T10:00:00-05:00"
    with practice._connect() as con:
        con.execute(
            "INSERT INTO orders (symbol, side, shares, placed, status, at, price, filled, why) "
            "VALUES (?, ?, ?, ?, 'filled', ?, ?, ?, ?)",
            (symbol, side, shares, at, at, price, shares, why),
        )


def test_too_few_purchases_say_nothing(world):
    order("UPP", "buy", "2025-01-02", 10, 10)
    order("DWN", "buy", "2025-01-02", 10, 10)
    out = lessons.view()
    assert out["purchases"] == [] and out["lessons"] == [] and out["few"]


def test_each_purchase_stands_next_to_the_fund(world):
    world["SPY"].loc["2025-06-02":, "Close"] = 110.0
    world["UPP"].loc["2025-03-03", "Dividends"] = 1.0
    order("UPP", "buy", "2025-01-02", 10, 10, "report")
    order("UPP", "buy", "2025-06-10", 10, 16, "report")  # after the dividend and the rise of the fund
    order("DWN", "buy", "2025-01-02", 10, 10, "tip")
    order("DWN", "buy", "2025-01-03", 10, 10)
    out = lessons.view()
    rows = {(p["symbol"], p["day"]): p for p in out["purchases"]}
    first = rows["UPP", "2025-01-02"]
    assert (first["paid"], first["gain"], first["held"]) == (100, 110, True) and first["fund_pct"] == pytest.approx(10)
    assert rows["UPP", "2025-06-10"]["gain_pct"] == pytest.approx(25)
    assert rows["UPP", "2025-06-10"]["fund_pct"] == pytest.approx(0)
    assert out["lessons"][:2] == [
        "2 of your 4 purchases did better than an S&P 500 fund on the same days. Together they gained $50. "
        "The same money in the fund would have gained $30.",
        "One purchase, UPP, gained $110. All the others together lost $60.",
    ]
    assert [(r["why"], r["count"]) for r in out["reasons"]] == [("report", 2), ("tip", 1), (None, 1)]
    assert out["reasons"][0]["gain_pct"] == pytest.approx(100 * 150 / 260)
    json.dumps(out)


def test_a_sale_takes_the_oldest_shares_and_a_split_changes_nothing(world):
    world["UPP"].loc["2025-05-01", "Stock Splits"] = 2.0
    order("UPP", "buy", "2025-01-02", 5, 20)  # 10 of today's shares at $10
    order("UPP", "buy", "2025-06-02", 10, 10)
    order("UPP", "sell", "2025-07-01", 15, 12)
    order("DWN", "buy", "2025-01-02", 10, 10)
    rows = {(p["symbol"], p["day"]): p for p in lessons.view()["purchases"]}
    assert (rows["UPP", "2025-01-02"]["gain"], rows["UPP", "2025-01-02"]["held"]) == (20, False)
    assert (rows["UPP", "2025-06-02"]["gain"], rows["UPP", "2025-06-02"]["held"]) == (5 * 2 + 5 * 10, True)


def test_selling_what_rose_and_keeping_what_fell_is_pointed_out(world):
    world["UPP"].loc[:"2025-03-31", ["Close", "High", "Low"]] = 12.0
    for day in ("2025-01-02", "2025-02-03", "2025-03-03"):
        order("UPP", "buy", day, 10, 10)
        order("DWN", "buy", day, 10, 10)
    assert not any("kept" in s for s in lessons.view()["lessons"])
    for day in ("2025-01-12", "2025-02-13", "2025-03-13"):
        order("UPP", "sell", day, 10, 12)
    out = lessons.view()["lessons"]
    assert out[1].startswith("You sold what had risen after 10 days on average, and kept what had fallen for ")
    assert out[2] == (
        "What you sold would be worth $240 more today than what you got for it. "
        "0 of 3 sales have saved you money so far."
    )


def test_a_stock_without_prices_is_named_and_the_rest_counts(world):
    order("LOST", "buy", "2025-01-02", 10, 10)
    for symbol in ("UPP", "DWN", "UPP"):
        order(symbol, "buy", "2025-01-02", 10, 10)
    out = lessons.view()
    assert out["missing"] == ["LOST"] and len(out["purchases"]) == 3


def test_the_reason_is_saved_with_the_order_and_an_unknown_one_is_refused(monkeypatch):
    seen = []
    monkeypatch.setattr(practice, "place", lambda *a, **k: seen.append(k["why"]) or {})
    body = {"symbol": "UPP", "side": "buy", "dollars": 100}
    assert client.post("/api/practice/orders", json=body | {"why": "tip"}).status_code == 201 and seen == ["tip"]
    assert client.post("/api/practice/orders", json=body | {"why": "a hunch"}).status_code == 422
