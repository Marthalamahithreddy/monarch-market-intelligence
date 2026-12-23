import numpy as np
import pandas as pd
import pytest

from app import drivers, market

FRIDAYS = pd.date_range("2016-01-01", periods=520, freq="W-FRI")
RNG = np.random.default_rng(7)
INDEX = pd.Series(RNG.normal(0.2, 2.2, 520), FRIDAYS)
MOVES = {
    "oil": pd.Series(RNG.normal(0, 5, 520), FRIDAYS),
    "rates": pd.Series(RNG.normal(0, 0.12, 520), FRIDAYS),
    "dollar": pd.Series(RNG.normal(0, 0.9, 520), FRIDAYS),
}
NOISE = pd.Series(RNG.normal(0, 2, 520), FRIDAYS)


def test_finds_the_link_that_is_there_and_no_other():
    found = drivers.links(1.2 * INDEX + 0.4 * MOVES["oil"] + NOISE, INDEX, MOVES)
    oil = found["links"]["oil"]
    assert oil["with"] is True
    assert oil["rose"]["typical"] > 0 > oil["fell"]["typical"]
    assert found["links"]["rates"] is None and found["links"]["dollar"] is None
    assert found["market"]["times"] == pytest.approx(1.2, abs=0.1)
    assert found["years"] == 10


def test_a_link_the_other_way_counts_falls_when_the_driver_rises():
    oil = drivers.links(INDEX - 0.4 * MOVES["oil"] + NOISE, INDEX, MOVES)["links"]["oil"]
    assert oil["with"] is False
    assert oil["rose"]["typical"] < 0 < oil["fell"]["typical"]
    assert oil["rose"]["usual"] > oil["rose"]["weeks"] / 2


def test_the_market_is_taken_out_first():
    """A stock that only follows the market has no link with oil, even in years when oil does too."""
    oil = 2 * INDEX + MOVES["oil"] / 3
    assert drivers.links(1.5 * INDEX + NOISE, INDEX, {**MOVES, "oil": oil})["links"]["oil"] is None


def test_a_link_in_only_half_of_the_time_is_not_clear():
    late = MOVES["oil"].where(FRIDAYS > FRIDAYS[260], 0)
    assert drivers.links(INDEX + 0.5 * late + NOISE, INDEX, MOVES)["links"]["oil"] is None


def test_one_wild_week_does_not_make_a_link():
    stock, oil = INDEX + NOISE, MOVES["oil"].copy()
    stock.iloc[100], oil.iloc[100] = 60, 60
    assert drivers.links(stock, INDEX, {**MOVES, "oil": oil})["links"]["oil"] is None


def test_links_found_by_chance_are_rare():
    made_up = [INDEX * RNG.uniform(0.5, 1.8) + pd.Series(RNG.standard_t(3, 520) * 2, FRIDAYS) for _ in range(200)]
    found = [v for stock in made_up for v in drivers.links(stock, INDEX, MOVES)["links"].values()]
    assert sum(v is not None for v in found) <= 4  # of 600


def test_a_young_company_has_nothing_to_show():
    assert drivers.links(NOISE.iloc[-100:], INDEX, MOVES)["years"] is None


def test_weeks_use_the_day_before_a_holiday_and_rates_move_in_points():
    days = pd.bdate_range("2024-01-01", "2024-01-19").drop(pd.Timestamp("2024-01-12"))
    close = pd.Series(range(100, 100 + len(days)), days, dtype=float)
    fridays = pd.date_range("2024-01-05", "2024-01-19", freq="W-FRI")
    assert drivers.weekly(close, fridays, points=True).dropna().tolist() == [4, 5]
    assert drivers.weekly(close, fridays).iloc[1] == pytest.approx(100 * 4 / 104)


@pytest.mark.parametrize(
    ("driver", "up", "sector", "industry", "said"),
    [
        ("oil", True, "Energy", "Oil & Gas Integrated", True),
        ("oil", True, "Technology", "Semiconductors", False),
        ("oil", False, "Energy", "Oil & Gas Integrated", False),
        ("rates", True, "Financial Services", "Banks - Diversified", True),
        ("rates", False, "Utilities", None, True),
        ("dollar", False, None, "Gold", True),
        ("dollar", True, None, None, False),
    ],
)
def test_a_reason_is_given_only_where_it_plainly_applies(driver, up, sector, industry, said):
    assert (drivers.reason(driver, up, sector, industry) is not None) == said


def test_the_market_fund_has_no_links_with_itself(monkeypatch):
    monkeypatch.setattr(market, "profile", lambda s: {"sector": None, "industry": None})
    drivers.drivers.clear()
    assert drivers.drivers("SPY")["market"] is None
