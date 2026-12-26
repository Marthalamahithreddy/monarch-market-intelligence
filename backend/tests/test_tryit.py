import numpy as np
import pandas as pd
import pytest

from app import market, tryit


def series(values, end="2026-12-22"):
    return pd.Series(np.asarray(values, dtype=float), index=pd.bdate_range(end=end, periods=len(values)))


def test_gains_are_from_each_day_to_the_first_trading_day_after_the_wait():
    close = pd.Series(
        [100, 110, 121, 60.5], index=pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-24"])
    )
    day = tryit.gains(close, tryit.HELD["1 day"])
    assert day.tolist() == pytest.approx([10, 10, -50])  # Friday to Monday is one step
    week = tryit.gains(close, tryit.HELD["1 week"])
    assert week.tolist() == pytest.approx([-39.5])  # only the first day has a full week after it


def test_waiting_for_a_steady_riser_and_a_faller():
    rising = tryit.waits(series(1.0005 ** np.arange(2700)), series(0.9995 ** np.arange(2700)))
    assert [w["label"] for w in rising] == list(tryit.HELD)
    year = next(w for w in rising if w["label"] == "1 year")
    assert (year["stock"]["up"], year["market"]["up"]) == (100, 0)
    assert len(year["stock"]["dots"]) == 100 and year["stock"]["dots"] == sorted(year["stock"]["dots"])
    assert year["stock"]["worst"] <= year["stock"]["usual"] <= year["stock"]["best"]


def test_long_waits_need_twice_the_history():
    known = {w["label"] for w in tryit.waits(series(np.arange(1, 800)), None) if w["stock"]}
    assert "1 year" in known and "2 years" not in known  # about three years of prices


def test_past_uses_the_days_both_have(monkeypatch):
    closes = {"AAA": series([1, 2, 3]), "SPY": series([10, 20, 30, 40])}
    monkeypatch.setattr(tryit, "_closes", closes.__getitem__)
    tryit.past.clear()
    out = tryit.past("AAA")
    assert (out["stock"], out["market"]) == ([1, 2, 3], [20, 30, 40]) and len(out["dates"]) == 3
    assert tryit.past("SPY")["market"] is None
    closes["NEW"] = series([1])
    with pytest.raises(market.DataUnavailable):
        tryit.past("NEW")


def year(sales, gross, operating, net):
    return {
        "period_end": "2025-12-31",
        "revenue": sales,
        "gross_profit": gross,
        "operating_income": operating,
        "net_income": net,
    }


def parts(row):
    out = tryit.cents(row)
    return {c["name"]: c["cents"] for c in out["costs"]}, out["left"], out["other"]


def test_a_stock_older_than_the_fund_stands_alone_at_first(monkeypatch):
    days = pd.bdate_range("1990-01-01", "1996-01-01")
    stock = pd.Series(np.arange(1.0, len(days) + 1), days)
    closes = {"KO": stock, "SPY": stock["1993-01-29":]}
    monkeypatch.setattr(tryit, "_closes", closes.__getitem__)
    tryit.past.clear()
    out = tryit.past("KO")
    tryit.past.clear()
    began = out["dates"].index("1993-01-29")
    assert out["dates"][0] == "1990-01-01" and out["market"][began - 1] is None and out["market"][began] is not None
    assert out["waits_since"] == "1993-01-29"  # the waits compare the same days
    assert next(w for w in out["waits"] if w["label"] == "3 years")["stock"] is None


def test_a_dollar_of_sales_always_adds_up():
    assert parts(year(200, 90, 60, 50)) == ({"make": 55, "run": 15, "rest": 5}, 25, 0)
    assert parts(year(100, None, 30, 20)) == ({"work": 70, "rest": 10}, 20, 0)
    assert parts(year(100, None, None, 4)) == ({"all": 96}, 4, 0)
    for gross in (33.4, 47.7, 61.2):
        costs, left, _ = parts(year(100, gross, gross / 3, gross / 7))
        assert sum(costs.values()) + left == 100 and left == round(gross / 7)


def test_losses_and_income_from_elsewhere():
    assert parts(year(100, 40, -20, -25)) == ({"make": 60, "run": 60, "rest": 5}, -25, 0)
    assert parts(year(100, 40, 10, 15)) == ({"make": 60, "run": 30}, 10, 5)  # 5 did not come from sales
    assert parts(year(100, 10, 30, 20))[0] == {"work": 70, "rest": 10}  # figures that contradict each other
    assert tryit.cents(year(0, 1, 1, 1)) is None and tryit.cents(year(10, 1, 1, None)) is None


def test_banks_are_not_split(monkeypatch):
    rows = [year(100, None, None, 20)]
    monkeypatch.setattr(tryit, "financials", lambda _: {"annual": rows, "earlier": [year(100, 80, 60, 40)]})
    monkeypatch.setattr(market, "profile", lambda _: {"sector": "Financial Services"})
    assert tryit.dollar("JPM") == {"years": [], "why": "bank"}
    rows[0] = year(100, 80, 60, 50)  # a card network, for example
    assert [y["left"] for y in tryit.dollar("V")["years"]] == [40, 50]
