import numpy as np
import pandas as pd
import pytest

from app import falls

DAYS = pd.bdate_range("2019-06-03", periods=600)
START = DAYS[180]


def fall(depth: float, down: int = 20, up: int = 100) -> pd.Series:
    """Flat, then down over some days, then back up to 10% above the start."""
    path = np.r_[np.ones(181), np.linspace(1, 1 - depth, down + 1)[1:], np.linspace(1 - depth, 1.1, up + 1)[1:]]
    return pd.Series(100 * np.r_[path, np.full(600 - len(path), 1.1)], DAYS)


INDEX = fall(0.3)


def test_a_portfolio_falls_by_the_weighted_drop_of_what_it_holds():
    out = falls.replay({"BAD": 6000.0, "FLAT": 4000.0}, {"BAD": fall(0.5), "FLAT": INDEX * 0 + 50}, INDEX, START)
    assert out["low"]["pct"] == pytest.approx(-30)
    assert out["lost"] == pytest.approx(3000)
    assert out["low"]["day"] == DAYS[200].date().isoformat()
    assert [(h["symbol"], round(h["pct"]), round(h["lost"])) for h in out["holdings"]] == [
        ("BAD", -50, 3000),
        ("FLAT", 0, 0),
    ]
    assert out["market"]["pct"] == pytest.approx(-30)
    assert out["estimated"] == 0


def test_counts_the_months_until_nothing_is_lost_and_says_when_that_never_came():
    lost = INDEX.where(INDEX.index <= DAYS[200], 60)
    out = falls.replay({"X": 100.0}, {"X": lost}, INDEX, START)
    assert out["months"] is None and out["market"]["months"] in (4, 5)
    assert out["points"][-1]["date"] == DAYS[-1].date().isoformat()
    assert falls.replay({"X": 100.0}, {"X": INDEX}, INDEX, START)["months"] in (4, 5)


def test_a_later_drop_is_not_part_of_this_fall():
    later = INDEX.copy()
    later.iloc[500:] = 10
    out = falls.replay({"X": 100.0}, {"X": later}, INDEX, START)
    assert out["low"]["pct"] == pytest.approx(-30)


def test_a_share_not_listed_yet_follows_the_index_by_its_usual_part():
    rng = np.random.default_rng(3)
    index = INDEX * np.cumprod(1 + rng.normal(0, 0.01, 600))
    young = 20 * (1 + 2 * index.pct_change().fillna(0)).cumprod().iloc[230:]
    assert falls.usual_part(young, index) == pytest.approx(2, abs=0.15)
    grown, stood = falls.path(young, index, START)
    assert stood and grown.iloc[0] == 1
    assert grown.min() < (index[index.index >= START] / index[START]).min()
    out = falls.replay({"NEW": 25.0, "OLD": 75.0}, {"NEW": young, "OLD": index}, index, START)
    assert out["estimated"] == 25
    assert {h["symbol"]: h["stand_in"] for h in out["holdings"]} == {"NEW": True, "OLD": False}


def test_a_very_new_share_simply_follows_the_index():
    assert falls.usual_part(INDEX.iloc[-30:], INDEX) == 1


def test_an_empty_portfolio_has_nothing_to_replay():
    assert falls.of_portfolio([]) is None


def test_every_fall_since_2000_is_taken_through(monkeypatch):
    days = pd.bdate_range("1999-01-04", "2026-12-24")
    index = pd.Series(100 * np.cumprod(1 + np.random.default_rng(1).normal(0.0004, 0.01, len(days))), days)
    asked = []
    monkeypatch.setattr(
        falls.market, "daily", lambda s, years, _: asked.append(years) or pd.DataFrame({"Close": index})
    )
    out = falls.of_portfolio([{"symbol": "AAA", "value": 100.0}])
    assert set(out["falls"]) == {"2000", "2008", "2020", "2022"} and set(asked) == {falls.market.ALL_YEARS}
    assert out["falls"]["2000"]["from"] == "2000-03-24" and not out["falls"]["2000"]["holdings"][0]["stand_in"]
