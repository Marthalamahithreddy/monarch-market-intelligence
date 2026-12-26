from datetime import datetime

import pandas as pd
import pytest

from app import earnings, market, trend


def at(text: str) -> float:
    return datetime.fromisoformat(text).replace(tzinfo=market.NY).timestamp()


def bars(*times: str) -> pd.Series:
    return pd.Series(range(10, 10 + len(times)), index=[pd.Timestamp(t, tz=market.NY) for t in times], dtype=float)


def test_the_last_step_is_the_official_close():
    day = bars("2026-12-22 15:50", "2026-12-22 15:55")
    out = trend.steps(day, 5, {"price": 99.0, "price_time": at("2026-12-22T16:00:01")})
    assert out == [{"at": at("2026-12-22T15:55"), "price": 10.0}, {"at": at("2026-12-22T16:00:01"), "price": 99.0}]


def test_a_quote_from_another_day_or_an_earlier_hour_changes_nothing():
    day = bars("2026-12-22 15:50", "2026-12-22 15:55")
    for when in ("2026-12-21T16:00", "2026-12-22T11:00"):
        assert trend.steps(day, 5, {"price": 99.0, "price_time": at(when)})[-1]["price"] == 11.0


def test_a_day_starts_from_the_close_before_it():
    close = pd.Series([50.0, 60.0], index=pd.to_datetime(["2026-12-18", "2026-12-21"]))
    today = datetime(2026, 12, 22).date()
    quote = {"price": 110.0, "price_time": at("2026-12-22T16:00"), "change_pct": 10.0}
    assert trend.start(today, quote, close) == pytest.approx(100)  # the quote knows better than a late daily feed
    assert trend.start(datetime(2026, 12, 21).date(), quote, close) == 50.0
    assert trend.start(datetime(2026, 12, 18).date(), quote, close) is None


def test_returns_cover_the_same_days_and_skip_years_before_the_listing():
    days = pd.bdate_range("2023-06-01", "2026-12-22")
    stock = pd.Series(100.0, index=days)
    stock.loc["2026-01-01":] = 150.0
    index = pd.Series(100.0, index=days)
    index.iloc[-1] = 110.0
    rows = trend.returns(stock, index)
    assert [r["label"] for r in rows] == ["This year", "1 year", "3 years", "Since Jun 2023"]
    assert [r["stock"] for r in rows] == pytest.approx([50, 50, 50, 50])
    assert [r["market"] for r in rows] == pytest.approx([10, 10, 10, 10])
    assert trend.returns(stock.iloc[:-1], index)[0]["market"] == pytest.approx(0)  # the last day both have


def test_forecasts_end_with_the_next_one():
    def d(text: str) -> datetime:
        return datetime.fromisoformat(text).replace(tzinfo=market.NY)

    table = {
        d("2027-05-10T16:00"): (4.0, None),
        d("2027-02-17T08:00"): (3.66, None),
        d("2026-11-05T06:00"): (3.58, 3.58),
        d("2026-11-01T00:00"): (3.5, 3.5),  # the same quarter listed twice
        d("2026-08-05T06:00"): (None, 3.46),
        d("2026-05-06T06:00"): (2.81, 2.96),
    }
    out = earnings.forecasts(table, d("2026-12-23T12:00"))
    assert [(r["date"], r["reported"]) for r in out] == [
        ("2026-05-06", 2.96),
        ("2026-11-05", 3.58),
        ("2027-02-17", None),
    ]
    assert earnings.forecasts({d("2027-02-17T08:00"): (3.66, None)}, d("2026-12-23T12:00")) == []
