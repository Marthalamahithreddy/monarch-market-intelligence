from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import main, market, screener, screens


@pytest.fixture
def market_data():
    index = pd.bdate_range(end="2026-12-22", periods=300)
    close = pd.DataFrame({"AAA": np.linspace(50, 100, 300), "BBB": np.linspace(100, 50, 300), "BBC": 50.0}, index=index)
    close.iloc[-1] = np.nan  # what the daily feed does for the newest day
    hist = {"Close": close, "High": close * 1.01, "Volume": close * 0 + 1000}
    at = datetime(2026, 12, 22, 16, 0, tzinfo=market.NY).timestamp()
    quotes = {
        s: {
            "regularMarketTime": at,
            "regularMarketPrice": p,
            "regularMarketDayHigh": p,
            "regularMarketVolume": 3000,
            "averageDailyVolume3Month": 1500,
            "regularMarketChangePercent": c,
            "marketCap": cap,
            "trailingPE": pe,
        }
        for s, p, c, cap, pe in [
            ("AAA", 110.0, 5.0, 3e11, 12.0),
            ("BBB", 45.0, -4.0, 5e9, None),
            ("BBC", 50.0, 0, 5e9, 30.0),
        ]
    }
    members = pd.DataFrame(
        {
            "symbol": ["AAA", "BBB", "BBC"],
            "name": ["Alpha", "Beta A", "Beta C"],
            "sector": ["Energy", "Utilities", "Utilities"],
            "industry": ["x", "y", "y"],
            "cik": [1, 2, 2],
        }
    )
    return members, hist, quotes


@pytest.fixture
def rows(market_data):
    members, hist, quotes = market_data
    return screener.build_rows(members, market.with_latest_quotes(hist, quotes), quotes)


def test_quote_fills_the_blank_newest_day(market_data):
    _, hist, quotes = market_data
    out = market.with_latest_quotes(hist, quotes)
    assert out["Close"].iloc[-1].tolist() == [110, 45, 50]
    assert len(out["Close"]) == 300
    assert hist["Close"].iloc[-1].isna().all()  # the input is untouched


def test_chart_ends_at_the_latest_quote():
    close = pd.Series([10.0, 11.0], index=pd.to_datetime(["2026-12-18", "2026-12-21"]))

    def at(day):
        return datetime(2026, 12, day, 16, 0, tzinfo=market.NY).timestamp()

    assert market.closes_to_now(close, 9.0, at(22)).tolist() == [10, 11, 9]
    assert market.closes_to_now(close, 9.0, at(21)).tolist() == [10, 9]
    assert market.closes_to_now(close, 9.0, at(18)).tolist() == [10, 11]  # stale quote
    assert market.closes_to_now(close, None, None).tolist() == [10, 11]


def test_rows(rows):
    alpha, beta, beta_c = rows
    assert alpha["vs_sma50"] > 0 > beta["vs_sma50"]
    assert alpha["from_high"] == 0
    assert alpha["rel_volume"] == 2
    assert beta["pe"] is None
    assert (beta["on_map"], beta_c["on_map"]) == (True, False)  # same company, counted once


def test_filters(rows):
    def run(**f):
        return screener.apply_filters(rows, f)

    assert run() == ["AAA", "BBB", "BBC"]
    assert run(sectors=["Energy"]) == ["AAA"]
    assert run(ranges={"pe": {"min": None, "max": 40}}) == ["AAA", "BBC"]  # missing P/E does not pass
    assert run(ranges={"pe": {"max": 40}, "change_pct": {"min": 1}}) == ["AAA"]


def test_screens_report_what_entered_and_left(rows, monkeypatch, tmp_path):
    monkeypatch.setattr(screens, "DB", tmp_path / "s.db")
    screens.save("Up", {"ranges": {"change_pct": {"min": 1}}}, rows)
    assert screens.refresh(rows)[0]["changed_at"] is None
    moved = [{**r, "change_pct": -r["change_pct"]} for r in rows]
    (after,) = screens.refresh(moved)
    assert (after["entered"], after["departed"]) == (["BBB"], ["AAA"])
    assert screens.refresh(moved)[0]["entered"] == ["BBB"]  # still visible until the next change
    assert screens.delete(after["id"]) and not screens.delete(after["id"])


@pytest.mark.parametrize(
    "now,expected",
    [
        ("2026-12-23 10:00", "2026-12-22 16:30"),
        ("2026-12-23 17:00", "2026-12-23 16:30"),
        ("2026-12-21 09:00", "2026-12-18 16:30"),  # Monday morning looks back to Friday
    ],
)
def test_last_close_time(now, expected):
    def at(text):
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=market.NY)

    assert market.last_close_time(at(now)) == at(expected)


def test_api_rejects_bad_input():
    client = TestClient(main.app)  # no lifespan, so nothing is downloaded
    assert client.post("/api/screen", json={"ranges": {"nope": {"min": 1}}}).status_code == 422
    assert client.get("/api/company/..%2F..%2Fetc").status_code in (404, 422)
    assert client.get("/api/company/bad$ticker").status_code == 422
    assert client.post("/api/backtest", json={"symbol": "SPY", "strategy": "magic"}).status_code == 422
    assert client.post("/api/backtest", json={"symbol": "SPY", "strategy": "trend", "fee_pct": -1}).status_code == 422


@pytest.mark.parametrize(
    ("code", "full", "shown"),
    [
        ("NMS", "NasdaqGS", "Nasdaq"),
        ("NYQ", "NYSE", "NYSE"),
        ("OQX", "OTC Markets OTCQX", "OTC Markets OTCQX"),
        (None, None, None),
    ],
)
def test_profile_names_the_exchange(monkeypatch, code, full, shown):
    class Ticker:
        news = []
        info = {"regularMarketPrice": 10.0, "exchange": code, "fullExchangeName": full}

    monkeypatch.setattr(market.yf, "Ticker", lambda symbol: Ticker)
    assert market._fetch_profile("AAA")["exchange"] == shown
