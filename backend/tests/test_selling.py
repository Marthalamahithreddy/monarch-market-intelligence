from datetime import date

import pytest

from app import selling

TODAY = date(2026, 12, 23)


def buy(day, shares, price, fee=0.0):
    return {"day": day, "side": "buy", "shares": shares, "price": price, "fee": fee}


def sell(day, shares):
    return {"day": day, "side": "sell", "shares": shares, "price": 1.0, "fee": 0.0}


@pytest.mark.parametrize(
    ("bought", "first"),
    [
        ("2025-03-10", "2026-03-11"),  # a sale on the anniversary itself is still short-term
        ("2023-12-31", "2025-01-01"),
        ("2024-02-28", "2025-03-01"),
        ("2024-02-29", "2025-03-01"),
    ],
)
def test_more_than_a_year_starts_the_day_after_the_anniversary(bought, first):
    assert selling.long_from(date.fromisoformat(bought)) == date.fromisoformat(first)


def test_earlier_sales_used_up_the_oldest_shares():
    left = selling.lots([buy("2020-01-02", 10, 10), buy("2021-01-04", 10, 20, fee=5), sell("2022-01-03", 14)])
    assert [(str(lot["day"]), lot["shares"], lot["each"]) for lot in left] == [("2021-01-04", 6, 20.5)]


def test_buying_again_after_selling_everything_starts_anew():
    left = selling.lots([buy("2020-01-02", 3, 10), sell("2021-01-04", 3.00001), buy("2026-01-05", 2, 30)])
    assert [(str(lot["day"]), lot["shares"]) for lot in left] == [("2026-01-05", 2)]


def test_splits_a_sale_by_how_long_the_shares_were_held():
    held = selling.lots([buy("2024-01-02", 10, 50), buy("2026-06-01", 10, 120)])
    out = selling.sale(held, 15, 100, TODAY)
    assert (out["long"]["shares"], out["long"]["gain"]) == (10, 500)
    assert (out["short"]["shares"], out["short"]["gain"]) == (5, -100)
    assert out["gain"] == 400 and out["value"] == 1500
    assert out["all_long_on"] == "2027-06-02"
    assert out["loss"] is True and out["bought_lately"] is None


def test_selling_only_old_shares_has_nothing_to_wait_for():
    held = selling.lots([buy("2024-01-02", 10, 50), buy("2026-12-01", 10, 120)])
    out = selling.sale(held, 10, 100, TODAY)
    assert out["short"] is None and out["all_long_on"] is None and out["loss"] is False
    assert out["bought_lately"] == "2026-12-01"


def test_a_check_uses_todays_shares_and_refuses_more_than_are_owned(monkeypatch):
    import pandas as pd

    trades = [{**buy("2024-01-02", 10, 400), "symbol": "ABC", "account": 1}]
    splits = pd.Series([4.0], index=[pd.Timestamp("2024-06-10")])
    none = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    monkeypatch.setattr(selling.portfolio, "saved", lambda: trades)
    monkeypatch.setattr(selling.portfolio, "_history", lambda s, d: {"splits": splits, "spun": none})
    quote = {"name": "Abc", "price": 150.0, "price_time": 1}
    monkeypatch.setattr(selling.watchlist, "latest_quote", lambda s: quote)
    monkeypatch.setattr(selling.journal, "view", lambda s: [])
    monkeypatch.setattr(selling, "_coming", lambda s, d: [])
    out = selling.check("ABC", None)
    assert (out["owned"], out["sale"]["gain"], out["reason"]) == (40, 2000, None)
    with pytest.raises(selling.portfolio.BadTrade, match="You own 40 shares"):
        selling.check("ABC", 41)
    with pytest.raises(selling.portfolio.BadTrade):
        selling.check("ABC", 0)
    with pytest.raises(selling.market.DataUnavailable):
        monkeypatch.setattr(selling.portfolio, "saved", lambda: [])
        selling.check("ABC", None)
