"""Compare: every line covers the same days, and the numbers match a plain calculation."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import dividends, financials, main, screener, together, trend

client = TestClient(main.app)


def made(seed, start="2010-01-04", end="2026-12-24"):
    days = pd.bdate_range(start, end)
    return pd.Series(50 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0004, 0.012, len(days)))), days)


@pytest.fixture
def world(monkeypatch):
    closes = {"AAA": made(1), "BBB": made(2, "2020-06-01"), "SPY": made(3, "1993-01-29")}
    monkeypatch.setattr(trend, "_with_dividends", lambda s: closes[s])
    monkeypatch.setattr(dividends, "dividends", lambda s: {"pays": None})

    def none(_):
        raise RuntimeError("no filings")

    monkeypatch.setattr(financials, "financials", none)
    together.past.clear()
    yield closes
    together.past.clear()


def test_all_lines_cover_the_same_days(world):
    got = client.get("/api/compare/past?tickers=AAA&tickers=BBB").json()
    assert got["youngest"] == "BBB" and got["periods"]["all"]["since"] == "2020-06-01"
    assert set(got["periods"]) == {"year", "1y", "5y", "all"}  # one of them has no ten years
    for period in got["periods"].values():
        first = period["lines"][0]
        assert first == {"date": period["since"], "AAA": 1000, "BBB": 1000, "SPY": 1000}
        assert period["lines"][-1]["AAA"] == pytest.approx(period["results"]["AAA"]["worth"], abs=0.01)
        assert len({row["date"] for row in period["lines"]}) == len(period["lines"])


def test_gains_and_falls_match_a_plain_calculation(world):
    got = together.past(("AAA",))["periods"]["10y"]
    part = world["AAA"][world["AAA"].index >= got["since"]]
    assert got["since"] == "2016-12-23"  # the 24th was a Saturday
    result = got["results"]["AAA"]
    assert result["gain"] == pytest.approx((part.iloc[-1] / part.iloc[0] - 1) * 100)
    lowest = min(part.iloc[i] / part.iloc[: i + 1].max() - 1 for i in range(len(part)))
    assert result["fall"] == pytest.approx(lowest * 100)
    assert (1 + result["a_year"] / 100) ** (3653 / 365.25) == pytest.approx(result["worth"] / 1000, rel=1e-6)


def test_the_years_multiply_to_the_whole(world):
    got = together.past(("AAA", "BBB"))
    grown = np.prod([1 + y["AAA"] / 100 for y in got["years"]])
    assert grown == pytest.approx(got["periods"]["all"]["results"]["AAA"]["worth"] / 1000)


def test_alike_counts_weeks_in_the_same_direction():
    days = pd.bdate_range("2020-01-06", "2026-12-24")
    up = pd.Series(np.where(np.arange(len(days)) // 5 % 2, 1.01, 0.995), days).cumprod()
    closes = pd.DataFrame({"A": up, "B": up * 3, "C": 1 / up})
    got = together.alike(closes, ["A", "B", "C"])
    assert [(p["a"], p["b"], p["same"]) for p in got["pairs"]] == [("A", "B", 100), ("A", "C", 0), ("B", "C", 0)]
    assert together.alike(closes, ["A"]) is None


def test_one_without_prices_does_not_hide_the_others(world):
    got = client.get("/api/compare/past?tickers=AAA&tickers=GONE").json()
    assert got["missing"] == ["GONE"] and "AAA" in got["periods"]["1y"]["results"]
    assert client.get("/api/compare/past?tickers=GONE").json()["periods"] == {}


def test_similar_are_in_the_same_business_and_close_in_size(monkeypatch):
    def row(symbol, industry, cap, sector="Tech"):
        return {"symbol": symbol, "name": symbol, "industry": industry, "sector": sector, "market_cap": cap}

    rows = [
        row("A", "Chips", 100),
        row("B", "Chips", 90),
        row("C", "Chips", 5),
        row("D", "Apps", 100),
        row("E", "Apps", 9),
    ]
    others = [row("F", "Toys", 100)]
    monkeypatch.setattr(screener, "at_once", lambda: ({"rows": rows, "others": others}, False))
    names = lambda s: [r["symbol"] for r in together.similar(s)]  # noqa: E731
    assert names("A") == ["B", "C"]
    assert names("D") == ["A", "B", "E", "C"]  # one other in its business is too few, so the sector
    assert names("F") == ["A", "D", "B", "E"]
    assert names("NONE") == []


def test_compare_says_what_money_a_company_reports_in(monkeypatch):
    from app import market

    report = {"source": "sec", "annual": [], "earlier": [], "currency": "CAD"}
    monkeypatch.setattr(financials, "financials", lambda s: report)
    monkeypatch.setattr(market, "profile", lambda s: {"symbol": s, "name": s, "currency": "USD"})
    rate = pd.DataFrame({"Close": [0.72, 0.73]}, index=pd.bdate_range("2026-12-28", periods=2))
    monkeypatch.setattr(market, "daily", lambda *_: rate)
    found = main._compare_one("ENB")
    assert (found["currency"], found["in_dollars"]) == ("CAD", 0.73)
    report["currency"] = "USD"
    assert main._compare_one("XOM")["in_dollars"] is None


def test_no_exchange_rate_hides_only_the_dollars(monkeypatch):
    from app import market

    def none(*_):
        raise market.DataUnavailable("No price history found.")

    monkeypatch.setattr(market, "daily", none)
    assert financials.in_dollars("NOK") is None
