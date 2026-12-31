from datetime import datetime, timedelta

import pandas as pd
import pytest

from app import earnings, market


def at(day: str, hour: int, minute: int = 0) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=market.NY)


def filed(*times: datetime) -> list[dict]:
    return [{"at": t, "url": f"https://sec/{t:%m%d}"} for t in times]


def test_only_filings_beside_an_earnings_date_are_used():
    # Tesla files its deliveries under the same heading three weeks before its results.
    [got] = earnings.matched([at("2026-10-21", 16)], filed(at("2026-10-21", 16, 41), at("2026-10-02", 9, 4)))
    assert got == {"at": at("2026-10-21", 16, 41), "url": "https://sec/1021"}


def test_a_filing_sent_in_after_the_announcement_does_not_move_it_to_the_next_day():
    [got] = earnings.matched([at("2026-10-21", 6)], filed(at("2026-10-21", 16, 30)))
    assert got["at"] == at("2026-10-21", 6)
    [unknown_hour] = earnings.matched([at("2026-10-21", 0)], filed(at("2026-10-21", 16, 30)))
    assert unknown_hour["at"] == at("2026-10-21", 16, 30)
    assert earnings.matched([at("2026-10-21", 6)], []) == [{"at": at("2026-10-21", 6), "url": None}]


@pytest.fixture
def prices():
    days = pd.bdate_range("2026-06-01", periods=40)
    stock = pd.Series([100.0 + i for i in range(40)], index=days)
    return stock, pd.Series(200.0, index=days)


def test_news_after_the_close_is_measured_on_the_next_day(prices):
    stock, index = prices
    # Tuesday 2 June closed at 101 and Wednesday at 102.
    [evening] = earnings.reactions([{"at": at("2026-06-02", 16, 5), "url": None}], stock, index)
    [morning] = earnings.reactions([{"at": at("2026-06-03", 6), "url": None}], stock, index)
    assert evening["day"] == morning["day"] == pytest.approx(100 / 101)
    assert evening["month"] == pytest.approx(100 * 21 / 101)
    assert (evening["market_day"], evening["market_month"]) == (0, 0)


def test_a_month_that_is_not_over_and_a_day_without_a_close_are_left_open(prices):
    stock, index = prices
    [recent] = earnings.reactions([{"at": at(str(stock.index[-5].date()), 7), "url": None}], stock, index)
    assert recent["day"] is not None and recent["month"] is None and recent["market_month"] is None
    assert earnings.reactions([{"at": at("2026-12-01", 7), "url": None}], stock, index) == []


def test_older_results_need_a_filing_to_confirm_the_hour():
    dates = [datetime(2026 - i // 4, 12 - 3 * (i % 4), 5, 16, tzinfo=market.NY) for i in range(12)]
    filed = [{"at": dates[10].replace(hour=7), "url": "x"}]
    out = earnings.matched(dates, filed)
    assert len(out) == earnings.REPORTS + 1
    assert out[-1] == {"at": filed[0]["at"], "url": "x"}


def test_a_list_of_results_dates_is_kept_for_half_a_day(monkeypatch):
    now, asked = datetime.now(market.NY), []
    table = {now - timedelta(days=60): (1.0, 1.1), now + timedelta(days=30): (1.2, None)}
    monkeypatch.setattr(earnings, "_table", lambda s: asked.append(s) or table)
    assert earnings._kept_table("AAA") == earnings._kept_table("AAA") == table and asked == ["AAA"]
    # Results that are due, or just out, are never read from the saved list.
    table[now + timedelta(days=1)] = (1.15, None)
    for _ in range(2):
        assert earnings._kept_table("BBB") == table
    assert asked == ["AAA", "BBB", "BBB"]
