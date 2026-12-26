import numpy as np
import pandas as pd
import pytest

from app import past, saving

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


def test_waiting_money_earns_interest_and_spent_money_does_not():
    price = np.full(900, 100.0)
    price[600:] = 90
    bars = flat(price)
    earned = pd.Series(0.0001, bars.index)
    out = saving.run(bars, bars, "fall", 0, 100, 10, earned)
    first = next(i for i in range(saving.YEAR, 900) if bars.index[i].month != bars.index[i - 1].month)
    cash = 0.0
    for i in range(first, 602):  # by hand, up to the first purchase
        cash *= 1.0001
        cash += 100 * (i == first or bars.index[i].month != bars.index[i - 1].month)
    assert out["buys"][0]["spent"] == pytest.approx(cash, abs=0.01)
    assert out["against"]["value"] == saving.run(bars, bars, "fall", 0, 100, 10)["against"]["value"]
    assert out["interest"] == pytest.approx((1.0001 ** (5 / 7 * 365.25) - 1) * 100, abs=0.02)


def test_interest_follows_the_months(monkeypatch):
    monkeypatch.setattr(past, "returns", lambda: {"2026-01": [9.0, 0.31], "2026-02": [9.0, 0.0], "2026-03": [9.0, 0.2]})
    days = pd.DatetimeIndex(["2026-01-15", "2026-01-31", "2026-02-10", "2026-03-31", "2026-05-31"])
    got = past.interest(days)
    assert list(got) == pytest.approx(
        [0, 1.0031 ** (16 / 31) - 1, 0, 0.002, 1.002**2 - 1]
    )  # later months: the latest rate
    assert past.a_year(got) == pytest.approx((np.prod(1 + got) ** (365.25 / 136) - 1) * 100, abs=0.01)

    def fails():
        raise OSError("no network")

    monkeypatch.setattr(past, "returns", fails)
    assert past.interest(days) is None and past.a_year(None) is None


def test_new_money_is_not_a_gain_in_the_years(bars):
    still = flat([50] * 900)
    out = saving.run(still, still, "fall", 0, 100, 10)
    assert all(y["rule"] == y["other"] == 0 for y in out["years"])
    out = saving.run(bars, bars, "monthly", 0, 100, 10)
    held = bars["Close"].groupby(bars.index.year).last().pct_change() * 100
    whole = [y for y in out["years"] if y["year"] > out["years"][0]["year"]]
    assert whole and all(y["other"] == pytest.approx(held[y["year"]], abs=0.01) for y in whole)
    assert all(y["rule"] == pytest.approx(y["other"], abs=2) for y in whole)  # the same shares, all year
