from datetime import date

import pandas as pd
import pytest

from app import dividends as d

NONE = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
TODAY = date(2026, 12, 23)


def quarterly(*yearly: float, start=2017, months=(2, 5, 8, 11)) -> pd.Series:
    """The same payment each quarter, one amount for each year."""
    days = {pd.Timestamp(start + i, m, 10): v for i, v in enumerate(yearly) for m in months}
    return pd.Series(days)


def told(paid, spun=NONE, price=100.0, **more):
    return d.describe(paid.sort_index(), spun, price, TODAY, **more)


def test_a_steady_payer():
    out = told(quarterly(0.5, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9))
    assert out["steady"] and not out["stopped"]
    assert out["times"] == 4
    assert out["yield"] == pytest.approx(3.6)
    assert (out["raised"], out["raised_more"]) == (8, False)
    assert out["cuts"] == [] and out["paused"] is None
    assert out["years"][-1] == {"year": 2026, "regular": pytest.approx(3.6), "extra": 0}


def test_a_raise_still_to_come_does_not_end_the_run():
    assert told(quarterly(0.5, 0.6, 0.7, 0.7, start=2023))["raised"] == 2


def test_a_run_as_long_as_the_records_is_at_least_that_long():
    since_1977 = told(quarterly(*[0.01 * i for i in range(1, 51)], start=1977))
    assert (since_1977["raised"], since_1977["raised_more"]) == (49, True)
    # This one only started to pay in 2024, so there is nothing more to count.
    young = told(quarterly(0.5, 0.6, 0.7, start=2024))
    assert (young["raised"], young["raised_more"]) == (2, False)


def test_an_extra_payment_is_kept_apart():
    paid = quarterly(0.5, 0.5, 0.5, start=2024)
    paid[pd.Timestamp("2026-06-20")] = 15.0
    out = told(paid)
    assert out["yield"] == pytest.approx(2)  # nobody should expect the extra again
    assert (out["last12"], out["last12_extra"]) == (17, 15)
    assert out["cuts"] == []


def test_a_doubled_yearly_payment_is_not_an_extra():
    # McDonald's before 2008: once a year, and rising fast.
    paid = pd.Series({pd.Timestamp(y, 11, 10): v for y, v in ((2023, 0.55), (2024, 0.67), (2025, 1.0), (2026, 1.5))})
    assert told(paid)["last12_extra"] == 0


def test_a_cut_is_dated_once_and_linked_to_a_spin_off():
    paid = quarterly(0.52, 0.52, 0.28, 0.28, start=2023)
    (cut,) = told(paid)["cuts"]
    assert cut == {"day": "2025-02-10", "before": pytest.approx(2.08), "after": pytest.approx(1.12), "spun": False}
    assert told(paid, pd.Series([1.324], index=[pd.Timestamp("2025-02-08")]))["cuts"][0]["spun"] is True


def test_two_cuts_in_a_row_are_both_shown():
    paid = quarterly(0.24, 0.12, 0.01, 0.01, start=2023)
    assert [c["day"] for c in told(paid)["cuts"]] == ["2024-02-10", "2025-02-10"]


def test_a_small_and_a_large_payment_each_year_are_not_cuts():
    paid = pd.Series({pd.Timestamp(y, m, 10): v for y in range(2020, 2027) for m, v in ((3, 2.0), (8, 1.0))})
    assert told(paid)["cuts"] == []


def test_paying_four_times_instead_of_twice_is_not_a_cut():
    twice = pd.Series({pd.Timestamp(y, m, 10): 1.0 for y in (2022, 2023, 2024) for m in (5, 11)})
    out = told(pd.concat([twice, quarterly(0.5, 0.5, start=2025)]))
    assert out["cuts"] == [] and out["steady"]


def test_a_break_and_a_stop():
    paid = pd.concat([quarterly(0.5, 0.5, start=2018), quarterly(0.2, 0.3, start=2025)])
    assert told(paid)["paused"] == {"after": "2019-11-10", "until": "2025-02-10"}
    out = told(quarterly(0.5, 0.5, start=2023))
    assert out["stopped"] and out["raised"] == 0 and out["yield"] == 0


def test_payments_that_follow_results_make_no_claims():
    # ConocoPhillips in 2022: a second payment that changes every quarter.
    paid = quarterly(*[0.5] * 6, start=2021)
    extra = {"2022-03-30": 0.3, "2022-06-27": 0.7, "2022-09-28": 1.4, "2022-12-23": 0.7, "2023-03-28": 0.6}
    out = told(pd.concat([paid, pd.Series({pd.Timestamp(k): v for k, v in extra.items()})]))
    assert not out["steady"] and out["cuts"] == [] and out["raised"] == 0


def test_funds_make_no_claims():
    out = told(quarterly(0.5, 0.3, 0.6, start=2024), steady=False)
    assert out["cuts"] == [] and out["raised"] == 0


def year(end, paid, spare=None, profit=None, operating=None):
    lines = {"dividends_paid": paid, "free_cash_flow": spare, "net_income": profit, "operating_cash_flow": operating}
    return {"period_end": end, "sources": {"dividends_paid": "https://sec"}, **lines}


def test_cover_uses_three_years_and_what_suits_the_business():
    rows = [year(f"{y}-12-31", 10, 20, 40, 25) for y in (2022, 2023, 2024, 2025)]
    rows[-1]["free_cash_flow"] = 5.0
    out = d.cover(rows, "Technology")
    assert (out["kind"], out["years"], out["share"]) == ("spare", 3, pytest.approx(100 * 30 / 45))
    assert d.cover(rows, "Financial Services")["share"] == pytest.approx(25)
    assert d.cover(rows, "Real Estate")["share"] == pytest.approx(40)


def test_cover_without_spare_cash_or_a_recent_figure():
    assert d.cover([year("2025-12-31", 10, -5)], None)["share"] is None
    assert d.cover([year("2024-12-31", 10, 5), year("2025-12-31", None, 5)], None) is None
    assert d.cover([], None) is None


def test_an_old_cut_is_only_told_if_less_was_paid():
    """Exxon split its shares in 2001. The old payments look larger, but the year brought more."""
    days = pd.date_range("1998-02-10", "2026-11-10", freq="91D")
    paid = pd.Series(1.0, index=days)
    paid[days >= "2009-01-01"] = 0.5  # a real cut
    odd = paid.index[paid.index.year == 2004]
    paid[odd[1]] = 0.8  # one low payment, made good later
    paid[odd[2]] = 1.4
    found = d.describe(paid, pd.Series(dtype=float), 100.0, date(2026, 12, 22))
    assert [c["day"][:4] for c in found["cuts"]] == ["2009"]
    assert found["steady"] and found["years"][0]["year"] == 1998
