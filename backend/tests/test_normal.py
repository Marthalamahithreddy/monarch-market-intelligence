from datetime import date

import numpy as np
import pandas as pd
import pytest

from app import financials, market, normal, screener

USUAL = list(np.linspace(20, 30, 200))


def test_the_place_against_its_own_past():
    out = normal.against_past(30, USUAL, 200)
    assert out["place"] == "high" and out["above"] == pytest.approx(99.5)
    assert (round(out["low"], 1), round(out["high"], 1)) == (22.5, 27.5)
    assert normal.against_past(25, [*USUAL, 25], 201)["place"] == "usual"
    assert normal.against_past(20.5, [*USUAL, 20], 201)["place"] == "low"


def test_no_claim_from_a_short_or_doubtful_history():
    assert normal.against_past(25, [25.0] * 100, 100) is None
    # Yahoo and the filings can count profit differently, as with Global Payments. Then neither is trusted.
    assert normal.against_past(155, USUAL, 200) is None
    assert normal.against_past(30, [None] * 60 + USUAL, 260)["gaps"] is True


def row(symbol, pe, sector="Tech", industry="Chips", cap=1.0, on_map=True):
    return {"symbol": symbol, "pe": pe, "sector": sector, "industry": industry, "market_cap": cap, "on_map": on_map}


def test_similar_companies():
    rows = [row(f"C{i}", 10 + i) for i in range(9)] + [row("ME", 500, cap=5.0), row("X", 90, industry="Software")]
    assert normal.similar("ME", rows, None) == {"name": "Chips", "typical": 14, "count": 9}
    # Too few in the industry, so the whole sector is used.
    assert normal.similar("X", rows, None)["name"] == "Tech"
    assert normal.similar("NEW", rows, "Technology") is None  # none of these are in "Information Technology"
    assert normal.rank("ME", rows) == 1 and normal.rank("NEW", rows) is None


def test_a_second_share_class_is_not_counted_twice():
    rows = [row("A", 10, cap=9.0), row("A2", 10, cap=9.0, on_map=False), row("B", 10, cap=5.0)]
    assert normal.rank("B", rows) == 2


def test_a_usual_day():
    close = pd.Series(
        100 * np.cumprod(1 + 0.01 * np.tile([1, -1], 150)), index=pd.bdate_range("2025-01-01", periods=300)
    )
    assert normal.daily_move(close, 0.5) == {"typical": pytest.approx(1), "big": False}
    assert normal.daily_move(close, -4.0)["big"] is True
    assert normal.daily_move(close.iloc[:50], 1.0) is None


def test_every_part_can_fail_alone(monkeypatch):
    def broken(*_):
        raise RuntimeError

    monkeypatch.setattr(market, "profile", lambda s: {"pe": 20, "sector": "Tech", "price_time": 1.0, "change_pct": 1})
    for place, name in ((screener, "snapshot"), (market, "daily"), (normal, "financials")):
        monkeypatch.setattr(place, name, broken)
    normal.normal.clear()
    nothing = dict.fromkeys(("past", "similar", "day", "dip", "rank"))
    assert normal.normal("AAA") == nothing | {"loss": False}
    normal.normal.clear()


class Fact:
    dimensions = None
    accession = "0000000001-26-000001"

    def __init__(self, start, end, value, filed, form):
        self.concept, self.numeric_value, self.form_type = "us-gaap:EarningsPerShareDiluted", value, form
        self.period_start, self.period_end = date.fromisoformat(start), date.fromisoformat(end)
        self.filing_date = date.fromisoformat(filed)


FACTS = [
    Fact("2024-01-01", "2024-12-31", 4.0, "2025-02-10", "10-K"),
    Fact("2024-01-01", "2024-06-30", 1.8, "2024-08-01", "10-Q"),
    Fact("2025-01-01", "2025-06-30", 2.6, "2025-08-01", "10-Q"),
    Fact("2025-04-01", "2025-06-30", 1.4, "2025-08-01", "10-Q"),  # the quarter alone must not be used
    Fact("2024-04-01", "2024-06-30", 0.9, "2024-08-01", "10-Q"),
]


def test_profit_over_the_last_four_quarters():
    out = financials.trailing_eps(FACTS, pd.Series(dtype=float))
    assert [(r["period_end"], round(r["eps"], 6)) for r in out] == [("2024-12-31", 4.0), ("2025-06-30", 4.8)]
    split = pd.Series([2.0], index=pd.DatetimeIndex(["2025-09-01"]))
    assert financials.trailing_eps(FACTS, split)[-1]["eps"] == pytest.approx(2.4)


def test_the_history_uses_a_quarter_only_once_it_is_published():
    close = pd.Series(48.0, index=pd.bdate_range("2025-07-01", "2025-08-29"))
    years = [{"period_end": "2024-12-31", "filed": "2025-02-10", "eps": 4.0} | dict.fromkeys(("shares", "revenue"))]
    points = financials.valuation(years, close, financials.trailing_eps(FACTS, pd.Series(dtype=float)))
    assert {p["pe"] for p in points if p["date"] < "2025-08-01"} == {12}
    assert all(p["pe"] == pytest.approx(10) for p in points if p["date"] >= "2025-08-01")


@pytest.mark.parametrize(
    ("day", "hours"),
    [
        ("2026-12-23", (9.5, 16)),
        ("2026-12-24", (9.5, 13)),  # Christmas Eve
        ("2026-12-25", None),
        ("2026-11-27", (9.5, 13)),  # the day after Thanksgiving
        ("2026-07-03", None),  # July 4 is a Saturday
        ("2025-07-03", (9.5, 13)),
        ("2026-12-26", None),
    ],
)
def test_trading_hours(day, hours):
    found = market.session(date.fromisoformat(day))
    assert (found and tuple(t.hour + t.minute / 60 for t in found)) == hours


def test_the_next_opening():
    at = lambda text: pd.Timestamp(text, tz=market.NY).to_pydatetime()  # noqa: E731
    assert market.next_open(at("2026-12-24 15:00")) == at("2026-12-28 09:30")
    assert market.next_open(at("2026-12-23 08:00")) == at("2026-12-23 09:30")
    assert market.is_open(at("2026-12-23 09:30")) and not market.is_open(at("2026-12-23 16:00"))


def fall(*levels):
    return pd.Series(levels, pd.date_range("2024-01-01", periods=len(levels), freq="D"), dtype=float)


def test_a_dip_is_set_against_earlier_ones_as_deep():
    #           high      -12%          back       -20%, longer            back        now -10%
    prices = fall(100, 95, 88, 92, 100.5, 101, 90, 80, 85, 90, 95, 102, 100, 91.8)
    found = normal.dip(prices)
    assert found["below"] == pytest.approx(-10)
    assert found["times"] == 2
    assert found["days"] == 3.5  # 2 and 5 days


def test_near_its_high_there_is_no_dip():
    assert normal.dip(fall(90, 100, 97)) is None


def test_a_dip_deeper_than_any_before_has_nothing_to_go_by():
    found = normal.dip(fall(100, 95, 101, 60))
    assert (found["times"], found["days"]) == (0, None)
