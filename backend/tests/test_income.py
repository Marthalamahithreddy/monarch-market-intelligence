from datetime import date, timedelta

import pandas as pd
import pytest

from app import income

TODAY = date(2026, 12, 23)


def paid(*pairs):
    return pd.Series([v for _, v in pairs], index=pd.DatetimeIndex([d for d, _ in pairs]), dtype=float)


QUARTERS = paid(
    ("2025-03-14", 0.50), ("2025-06-13", 0.50), ("2025-09-12", 0.50), ("2025-11-28", 0.50),
    ("2026-03-13", 0.53), ("2026-06-12", 0.53), ("2026-09-11", 0.53), ("2026-11-27", 0.53),
)  # fmt: skip


def test_the_past_year_comes_round_again_at_the_newest_amount():
    out = income.expected(QUARTERS, TODAY)
    assert [p["day"] for p in out] == [date(2027, 3, 12), date(2027, 6, 11), date(2027, 9, 10), date(2027, 11, 26)]
    assert {p["each"] for p in out} == {0.53} and not any(p["announced"] for p in out)


def test_an_announced_date_replaces_the_expected_one():
    out = income.expected(QUARTERS, TODAY, date(2027, 3, 5))
    assert len(out) == 4 and out[0] == {"day": date(2027, 3, 5), "each": 0.53, "announced": True}
    assert income.expected(QUARTERS, TODAY, date(2026, 11, 27)) == income.expected(QUARTERS, TODAY)  # already past


def test_a_payment_that_is_a_little_late_still_counts():
    late = paid(("2025-12-19", 0.4), ("2026-03-20", 0.4), ("2026-06-19", 0.4), ("2026-09-18", 0.4))
    out = income.expected(late, TODAY)
    assert [p["day"] for p in out][:2] == [TODAY + timedelta(days=1), date(2027, 3, 19)]
    assert len(out) == 4


def test_nothing_is_expected_from_a_company_that_stopped_paying():
    assert income.expected(QUARTERS[QUARTERS.index < "2026-05-01"], TODAY) == []
    assert income.expected(paid(), TODAY) == []


def test_extras_are_not_expected_again():
    extra = pd.concat([QUARTERS, paid(("2026-07-20", 15.0))]).sort_index()
    assert sum(p["each"] for p in income.expected(extra, TODAY)) == pytest.approx(4 * 0.53)


def test_a_fund_repeats_last_years_uneven_amounts():
    fund = paid(("2025-12-29", 1.9), ("2026-03-27", 1.5), ("2026-06-26", 1.7), ("2026-09-25", 1.6))
    assert [p["each"] for p in income.expected(fund, TODAY)] == [1.9, 1.5, 1.7, 1.6]


def test_the_calendar_has_twelve_months_or_thirteen_when_the_last_is_needed():
    one = [{"day": date(2027, 3, 1), "amount": 5.0}, {"day": date(2027, 3, 9), "amount": 2.0}]
    months = income.calendar(one, TODAY)
    assert (months[0]["month"], months[-1]["month"], len(months)) == ("2026-12", "2027-11", 12)
    assert months[3] == {"month": "2027-03", "amount": 7}
    assert len(income.calendar([{"day": date(2027, 12, 10), "amount": 1.0}], TODAY)) == 13


def test_adds_up_what_all_the_shares_bring(monkeypatch):
    history = {"KO": {"dividends": QUARTERS}, "NEW": {"dividends": paid()}}
    monkeypatch.setattr(income.portfolio, "history", lambda s, y: history[s])
    monkeypatch.setattr(income.market, "profile", lambda s: {})

    class Fixed(income.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 23, tzinfo=tz)

    monkeypatch.setattr(income, "datetime", Fixed)
    rows = [{"symbol": s, "shares": 100.0, "value": 5000.0} for s in ("KO", "NEW", "GONE")]
    out = income.of_portfolio(rows)
    assert out["total"] == pytest.approx(212) and out["yield"] == pytest.approx(212 / 150)
    assert (out["none"], out["failed"]) == (["NEW"], ["GONE"])
    assert income.of_portfolio([]) is None
