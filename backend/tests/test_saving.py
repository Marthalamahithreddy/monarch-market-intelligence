import numpy as np
import pandas as pd
import pytest

from app import saving

FEE = 0.001


def flat(price, start="2018-01-01"):
    price = np.asarray(price, dtype=float)
    return pd.DataFrame({"Open": price, "Close": price}, index=pd.bdate_range(start, periods=len(price)))


def test_monthly_matches_adding_up_every_purchase(bars):
    out = saving.run(bars, bars, "monthly", FEE, 100, 10)
    by_hand = sum(100 / (b["price"] * (1 + FEE)) for b in out["buys"]) * bars["Close"].iloc[-1]
    assert out["result"]["value"] == pytest.approx(by_hand, abs=0.01)
    months = [b["date"][:7] for b in out["buys"]]
    assert len(months) == len(set(months)) == out["result"]["buys"]
    assert out["paid"] == 100 * len(months)
    first = bars.loc[out["curve"][0]["date"]]
    assert out["against"]["value"] == pytest.approx(
        out["paid"] / first["Open"] / (1 + FEE) * bars["Close"].iloc[-1], abs=0.01
    )


def test_a_price_that_never_moves_only_costs_the_fee():
    still = flat([50] * 900)
    out = saving.run(still, still, "monthly", 0, 100, 10)
    assert out["result"]["value"] == out["against"]["value"] == out["paid"]
    assert out["result"]["lowest"] == 0
    dearer = saving.run(still, still, "monthly", 0.01, 100, 10)
    assert dearer["result"]["value"] == pytest.approx(out["paid"] / 1.01, abs=0.01)


def test_without_a_fall_the_money_waits():
    rising = flat(np.linspace(50, 100, 900))
    out = saving.run(rising, rising, "fall", 0, 100, 10)
    assert out["buys"] == []
    assert out["result"]["value"] == out["result"]["waiting"] == out["paid"]
    assert out["against"]["value"] > out["paid"]


def test_it_buys_the_day_after_the_fall_with_everything_saved():
    price = np.full(900, 100.0)
    price[600:] = 90
    bars = flat(price)
    out = saving.run(bars, bars, "fall", 0, 100, 10)
    assert out["buys"][0]["date"] == bars.index[601].date().isoformat()
    saved = next(p["paid"] for p in out["curve"] if p["date"] == out["buys"][0]["date"])
    assert out["buys"][0]["spent"] == saved > 100
    assert saving.run(bars, bars, "fall", 0, 100, 11)["buys"] == []


def test_falls_use_the_price_people_saw_and_not_the_one_with_dividends():
    seen = np.full(900, 100.0)
    seen[600:] = 90
    plain, adjusted = flat(seen), flat(np.full(900, 90.0))
    assert saving.run(adjusted, plain, "fall", 0, 100, 10)["buys"]
    assert not saving.run(plain, adjusted, "fall", 0, 100, 10)["buys"]


def test_future_prices_cannot_change_past_purchases(bars):
    cut = 1000
    changed = bars.copy()
    changed.iloc[cut:] *= 3
    until = bars.index[cut].date().isoformat()
    one, two = (
        [b for b in saving.run(df, df, "fall", FEE, 100, 10)["buys"] if b["date"] < until] for df in (bars, changed)
    )
    assert one and one == two


def test_every_dollar_is_spent_or_waiting(bars):
    out = saving.run(bars, bars, "fall", FEE, 250, 15)
    assert sum(b["spent"] for b in out["buys"]) + out["result"]["waiting"] == pytest.approx(out["paid"])
    chosen = next(s for s in out["sizes"] if s["fall"] == 15)
    assert chosen["value"] == out["result"]["value"]


def test_short_history_is_refused(bars):
    with pytest.raises(ValueError, match="3 years"):
        saving.run(bars.iloc[:500], bars.iloc[:500], "monthly", 0, 100, 10)
