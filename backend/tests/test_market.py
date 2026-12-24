import os
from datetime import datetime
from types import SimpleNamespace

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


def other(**changes):
    at = datetime(2026, 12, 22, 16, 0, tzinfo=market.NY).timestamp()
    return {
        "regularMarketTime": at,
        "regularMarketPrice": 10.0,
        "regularMarketChangePercent": 3.0,
        "regularMarketVolume": 200,
        "averageDailyVolume3Month": 100,
        "marketCap": 1e9,
        "fiftyDayAverageChangePercent": 0.05,
        "fiftyTwoWeekHighChangePercent": -0.2,
        **changes,
    }


def test_the_rest_of_the_market(rows, market_data):
    old = datetime(2026, 12, 18, 16, 0, tzinfo=market.NY).timestamp()
    quotes = {
        **market_data[2],
        "SML": other(longName="Small Co"),
        "SML-B": other(longName="Small Co", marketCap=9e8),
        "SMLLW": other(longName="Small Co", marketCap=1e8),
        "QUI": other(longName="Quiet Co", marketCap=8e8, regularMarketTime=old),
        "BIG-PC": other(longName="Big Bank"),
        "NOCAP": other(longName="No Value", marketCap=None),
        "SPA": other(longName="Blank Acquisition Corp."),
        "FND": other(longName="Some Income Trust"),
        "LAN": other(longName="Some Realty Trust", marketCap=7e8),
    }
    kinds = {
        "SML": ("Energy", "Oil"),
        "FND": ("Financials", "Capital Markets"),
        "LAN": ("Real Estate", "Capital Markets"),
    }
    listed = pd.DataFrame([(s, *k) for s, k in kinds.items()], columns=["symbol", "sector", "industry"])
    small, second, quiet, land = screener.build_others(rows, quotes, listed)
    assert [r["symbol"] for r in (small, second, quiet, land)] == ["SML", "SML-B", "QUI", "LAN"]
    assert (small["sector"], second["sector"]) == ("Energy", "Other")
    assert (small["vs_sma50"], small["from_high"], small["rsi14"]) == (5.0, -20.0, None)
    assert (small["on_map"], second["on_map"]) == (True, False)
    assert quiet["change_pct"] is None and quiet["rel_volume"] is None  # it did not trade today
    assert set(small) == set(rows[0])


def test_rsi_for_the_rest_of_the_market():
    days = pd.bdate_range(end="2026-12-21", periods=60)
    rising, short = np.linspace(8, 9.7, 60), [np.nan] * 55 + [9.0, 9.1, 9.2, 9.3, 9.7]
    close = pd.DataFrame({"UP": rising, "SPLIT": rising * 10, "NEW": short}, index=days)
    quotes = {s: other() for s in ("UP", "SPLIT", "NEW", "GONE")}
    rows = [{"symbol": s, "rsi14": None} for s in quotes]
    screener.add_rsi(rows, close, quotes)
    up, split, new, gone = (r["rsi14"] for r in rows)
    assert up == 100  # it only ever rose
    assert split is None  # its closes are from before the split, and would look like a crash
    assert new is None and gone is None


def test_closes_come_twenty_companies_at_a_time(monkeypatch, tmp_path):
    asked, down = [], []

    class Yahoo:
        def get(self, _, params):
            if down:
                raise OSError("down")
            asked.append(params["symbols"].split(","))
            bars = {"timestamp": [1766413800, 1766500200], "indicators": {"quote": [{"close": [1.0, None]}]}}
            result = [{"symbol": s, "response": [bars]} for s in asked[-1]]
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"spark": {"result": result}})

    monkeypatch.setattr(market, "YfData", Yahoo)
    monkeypatch.setattr(market, "DATA", tmp_path)
    symbols = [f"S{n}" for n in range(45)]
    assert list(market.closes(symbols).columns) == symbols
    assert sorted(map(len, asked)) == [5, 20, 20]
    market.closes(symbols)
    assert len(asked) == 3  # saved until the next close
    os.utime(tmp_path / "closes.parquet", (0, 0))
    down.append(True)
    assert len(market.closes(symbols).columns) == 45  # the saved copy


def test_screens_from_before_the_whole_market_stay_with_the_sp500(rows):
    more = [*rows, {**rows[0], "symbol": "SML", "sp500": False}]
    assert screener.apply_filters(more, {"sectors": ["Energy"]}) == ["AAA"]
    assert screener.apply_filters(more, {"sectors": ["Energy"], "scope": "all"}) == ["AAA", "SML"]


def test_quotes_with_a_page_missing_are_refused(monkeypatch):
    def screen(_, size, offset, **__):
        many = [{"symbol": f"S{n}", "regularMarketPrice": 1.0} for n in range(offset, min(offset + size, 700))]
        return {"total": 700, "quotes": [] if offset == missing else many}

    monkeypatch.setattr(market.yf, "screen", screen)
    missing = None
    assert len(market._fetch_quotes()) == 700
    missing = 250
    with pytest.raises(market.DataUnavailable):
        market._fetch_quotes()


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
