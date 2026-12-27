from datetime import date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_portfolio import DAYS, bars, trade, world  # noqa: F401

from app import accounts, afterwards, portfolio
from app.main import app

client = TestClient(app)
JUNE_30 = datetime(2026, 6, 30, 18)  # the last day with a price


@pytest.fixture
def now(world, monkeypatch):  # noqa: F811
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return JUNE_30.replace(tzinfo=tz)

    monkeypatch.setattr(afterwards, "datetime", Clock)
    return world


def step(before, after, day="2025-09-01", **events):
    """One price up to a day, and another from there."""
    frame = bars(1.0, **events)
    for name, by in (("Close", 1), ("High", 1.01), ("Low", 0.99)):
        frame[name] = [by * (before if d < pd.Timestamp(day) else after) for d in DAYS]
    return frame


def sell(**more):
    return trade(**{"day": "2025-06-02", "side": "sell", "shares": 4.0, "price": 100.0} | more)


def test_the_shares_and_the_money_are_followed_to_today(now):
    now["AAA"], now["SPY"] = step(100.0, 150.0), step(400.0, 440.0)
    portfolio.add([trade(), sell(fee=2.0)])
    out = afterwards.view()
    (sale,) = out["sales"]
    assert sale["got"] == pytest.approx(398) and sale["kept"] == pytest.approx(600)
    assert sale["fund"] == pytest.approx(398 * 1.1) and out["fund"] == "an S&P 500 fund"
    assert out["total"] == {"got": sale["got"], "kept": sale["kept"], "fund": sale["fund"], "rose": 1}


def test_nothing_changes_without_a_change_in_price(now):
    portfolio.add([trade(), sell()])
    (sale,) = afterwards.view()["sales"]
    assert sale["got"] == sale["kept"] == pytest.approx(sale["fund"]) == pytest.approx(400)


def test_dividends_after_the_sale_go_back_into_the_shares(now):
    # The one on the day of the sale still went to the seller.
    now["AAA"] = bars(dividends={"2025-06-02": 9.0, "2025-09-02": 1.0, "2026-03-02": 2.0})
    portfolio.add([trade(), sell()])
    assert afterwards.view()["sales"][0]["kept"] == pytest.approx(400 * 1.01 * 1.02)


def test_a_split_after_the_sale_changes_nothing(now):
    now["AAA"] = bars(25.0, splits={"2025-09-02": 4.0})
    portfolio.add([trade(), sell()])
    (sale,) = afterwards.view()["sales"]
    assert sale["shares"] == 4 and sale["kept"] == pytest.approx(400)


def test_a_part_split_off_after_the_sale_still_counts(now):
    # Yahoo shows a real $128.10 from before the spin-off as $100. The owner lost nothing that day.
    now["AAA"] = bars(100.0, splits={"2025-09-02": 1.281})
    portfolio.add([trade(price=128.1), sell(price=128.1)])
    (sale,) = afterwards.view()["sales"]
    assert sale["kept"] == pytest.approx(sale["got"]) == pytest.approx(512.4)


def test_one_order_filled_in_parts_is_one_sale(now):
    portfolio.add([trade(), sell(shares=1.0), sell(shares=2.0, price=101.0), sell(day="2025-06-03", shares=1.0)])
    out = afterwards.view()["sales"]
    assert [(s["day"], s["shares"]) for s in out] == [("2025-06-03", 1), ("2025-06-02", 3)]
    assert out[1]["got"] == pytest.approx(302)


def test_what_cannot_be_followed_is_named_and_left_out(now, monkeypatch):
    portfolio.add([trade(), sell(), sell(day="2025-07-01", price=10.0, shares=1.0)])
    portfolio.add([trade("BBB", price=50.0), sell(symbol="BBB", price=50.0)])
    quote = afterwards.watchlist.latest_quote
    old = datetime(2026, 5, 1, 16).timestamp()
    monkeypatch.setattr(
        afterwards.watchlist, "latest_quote", lambda s: quote(s) | ({"price_time": old} if s == "BBB" else {})
    )
    out = afterwards.view()
    assert out["no_price"] == ["BBB"] and out["odd_price"] == ["AAA"]
    assert [(s["symbol"], s["day"]) for s in out["sales"]] == [("AAA", "2025-06-02")]


def test_without_an_index_the_shares_are_still_followed(now):
    del now["SPY"]
    portfolio.add([trade(), sell()])
    out = afterwards.view()
    assert out["fund"] is None and out["total"]["fund"] is None and out["total"]["kept"] == pytest.approx(400)


def test_no_sales_and_only_the_chosen_account(now):
    assert afterwards.view() == {"sales": [], "total": None, "fund": None, "no_price": [], "odd_price": []}
    second = accounts.add("Second", "", False)
    portfolio.add([trade(), sell()])
    portfolio.add([trade()], second)
    assert len(client.get("/api/portfolio/sold?in=1").json()["sales"]) == 1
    assert client.get(f"/api/portfolio/sold?in={second}").json()["sales"] == []
    portfolio.add([sell(shares=10.0)], second)  # everything in it, so only the sale is left to look at
    (sale,) = client.get(f"/api/portfolio/sold?in={second}&against=sp500").json()["sales"]
    assert sale["shares"] == 10 and date.fromisoformat(sale["day"]) == date(2025, 6, 2)
