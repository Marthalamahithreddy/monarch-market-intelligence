import io
import json
import os
import time
from datetime import date, datetime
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
        "TINYW": other(shortName="Tiny Inc - Warrants", marketCap=1e6),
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


def at(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=market.NY)


@pytest.mark.parametrize(
    "now,expected",
    [
        ("2026-12-23 10:00", "2026-12-22 16:30"),
        ("2026-12-23 17:00", "2026-12-23 16:30"),
        ("2026-12-21 09:00", "2026-12-18 16:30"),  # Monday morning looks back to Friday
        ("2026-12-28 09:00", "2026-12-24 16:30"),  # and over Christmas, which was a Friday, to Thursday
        ("2026-11-27 09:00", "2026-11-25 16:30"),  # Thanksgiving
    ],
)
def test_last_close_time(now, expected):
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


@pytest.mark.parametrize(("earned", "loss"), [(-0.4, True), (2.0, False), (None, False)])
def test_a_missing_price_to_earnings_is_not_taken_for_a_loss(monkeypatch, earned, loss):
    class Ticker:
        news = []
        info = {"regularMarketPrice": 10.0, "trailingEps": earned}

    monkeypatch.setattr(market.yf, "Ticker", lambda symbol: Ticker)
    found = market._fetch_profile("AAA")
    assert found["pe"] is None and found["loss"] is loss


def test_the_money_of_the_price_is_told_apart_from_that_of_the_reports(monkeypatch):
    """Enbridge reports in Canadian dollars, but its shares in New York trade in US dollars."""

    class Ticker:
        news = []
        info = {"regularMarketPrice": 48.0, "currency": "USD", "financialCurrency": "CAD"}

    monkeypatch.setattr(market.yf, "Ticker", lambda symbol: Ticker)
    found = market._fetch_profile("ENB")
    assert (found["currency"], found["price_currency"]) == ("CAD", "USD")


def test_the_list_of_companies_leaves_out_what_is_gone_or_not_american(tmp_path, monkeypatch):
    def table(**columns):
        return pd.DataFrame(columns | {"summary": "Long words that are not read"})

    files = {
        "equities": table(
            symbol=["AAPL", "GONE", "SAP.DE", "BLNK", "NA", "TWICE"],
            name=["Apple Inc.", "Gone Inc.", "SAP SE", None, "Nano Labs", "Twice Inc."],
            exchange=["NMS", "NYQ", "GER", "NMS", "NGM", "NYQ"],
            delisted=[False, True, False, False, None, False],
            sector=["Information Technology", "Energy", "Information Technology", None, None, "Energy"],
            industry=["Hardware", "Oil", "Software", None, None, "Oil"],
        ),
        "etfs": table(
            symbol=["VOO", "OLD", "TWICE"],
            name=["Vanguard S&P 500 ETF", "Old ETF", "Twice ETF"],
            exchange=["PCX", "PCX", "PCX"],
            delisted=[False, True, False],
        ),
    }

    class Answer:
        def __init__(self, url, **_):
            out = io.BytesIO()
            files[url.rsplit("/", 1)[1].removesuffix(".parquet")].to_parquet(out)
            self.content = out.getvalue()

        def raise_for_status(self):
            pass

    monkeypatch.setattr(market, "DATA", tmp_path)
    monkeypatch.setattr(market.requests, "get", Answer)
    market.directory.clear()
    found = market.directory().set_index("symbol")
    assert found.index.tolist() == ["AAPL", "NA", "TWICE", "VOO"]
    assert found["fund"].tolist() == [False, False, False, True]
    assert found.loc["AAPL", ["sector", "industry"]].tolist() == ["Information Technology", "Hardware"]
    assert (tmp_path / "directory.parquet").exists()

    # An empty list is a fault, so the older copy stays in use.
    pd.DataFrame({"symbol": ["AAPL"], "name": ["Apple"], "fund": [False]}).to_parquet(tmp_path / "directory.parquet")
    files["equities"] = files["equities"].iloc[:0]
    market.directory.clear()
    assert market.directory()["symbol"].tolist() == ["AAPL"]
    market.directory.clear()


@pytest.mark.parametrize(
    "saved, now, same",
    [
        ("2026-12-22 21:30", "2026-12-23 03:59", True),  # the night after the last corrections
        ("2026-12-22 21:30", "2026-12-23 04:00", False),  # a new trading day, with its splits and dividends
        ("2026-12-22 20:59", "2026-12-22 23:00", False),  # too soon after the close
        ("2026-12-22 11:00", "2026-12-22 11:01", False),  # open
        ("2026-12-22 03:00", "2026-12-22 03:30", True),
        ("2026-12-24 18:00", "2026-12-25 05:00", True),  # closed at 1 PM, then Christmas
        ("2026-12-24 17:59", "2026-12-25 05:00", False),
        ("2026-12-26 10:00", "2026-12-26 21:59", True),
        ("2026-12-26 10:00", "2026-12-26 22:00", False),  # never longer than 12 hours
        ("2026-12-26 10:00", "2026-12-26 09:00", False),  # a clock that was set back
    ],
)
def test_when_a_saved_price_is_as_good_as_a_new_one(saved, now, same):
    assert market.is_quiet(at(saved), at(now)) is same


@pytest.mark.parametrize(
    "now, day",
    [
        ("2026-12-23 12:00", "2026-12-22"),
        ("2026-12-23 16:00", "2026-12-23"),
        ("2026-12-24 13:00", "2026-12-24"),
        ("2026-12-27 12:00", "2026-12-24"),
    ],
)
def test_last_session(now, day):
    assert str(market.last_session(at(now))) == day


@pytest.fixture
def shut(monkeypatch):
    """The market is closed, and Tuesday 22 December was its last session."""
    monkeypatch.setattr(market, "is_quiet_since", lambda path: path.exists())
    monkeypatch.setattr(market, "last_session", lambda now: datetime(2026, 12, 22).date())
    cached = (market.daily, market.quotes, market.profile)
    for f in cached:
        f.clear()
    yield
    for f in cached:
        f.clear()


def test_history_is_not_asked_for_again_while_the_market_is_closed(shut, monkeypatch):
    asked = []

    class Ticker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, **_):
            asked.append(self.symbol)
            days = pd.bdate_range(end="2026-12-22", periods=5, tz="America/New_York")
            return pd.DataFrame({k: 10.0 for k in ("Open", "High", "Low", "Close", "Volume")}, index=days)

    monkeypatch.setattr(market.yf, "Ticker", Ticker)
    for symbol in ("AAA", "GC=F", "BTC-USD"):
        first = market.daily(symbol, 5, False)
        market.daily.clear()
        pd.testing.assert_frame_equal(market.daily(symbol, 5, False), first, check_freq=False)
        market.daily.clear()
    assert asked == ["AAA", "GC=F", "GC=F", "BTC-USD", "BTC-USD"]  # gold and coins trade at other hours

    monkeypatch.setattr(market, "last_session", lambda now: datetime(2026, 12, 23).date())
    market.daily("AAA", 5, False)
    assert asked[-1] == "AAA"  # the copy lacks the newest day


def test_quotes_are_not_asked_for_again_while_the_market_is_closed(shut, monkeypatch, market_data):
    asked = []
    monkeypatch.setattr(market, "_fetch_quotes", lambda: asked.append(1) or market_data[2])
    first = market.quotes()
    market.quotes.clear()
    assert market.quotes() == first and len(asked) == 1
    market.quotes.clear()

    # After an hour the copy is still shown at once, and a new one is fetched behind it.
    path = market.feeds.SAVED / "quotes.json"
    os.utime(path, (time.time() - 4000,) * 2)
    assert market.quotes() == first
    until = time.time() + 5
    while not market.is_recent(path, 1) and time.time() < until:
        time.sleep(0.01)
    assert len(asked) == 2 and market.is_recent(path, 1)
    market.quotes.clear()
    monkeypatch.setattr(market, "last_session", lambda now: datetime(2026, 12, 23).date())
    assert market.quotes() == first and len(asked) == 3  # prices from an earlier session


def test_a_saved_profile_gives_the_sector_and_the_closing_price(shut, monkeypatch):
    asked = []

    def fetch(symbol):
        asked.append(symbol)
        price = {"price": 10.0, "price_time": at("2026-12-22 16:00").timestamp(), "change_pct": 1.0}
        return {"symbol": symbol, "name": "A Fund", "sector": None, "fund": True, "fee": 0.1, "news": [], **price}

    monkeypatch.setattr(market, "_fetch_profile", fetch)
    monkeypatch.setattr(market, "is_behind", lambda *_, **__: False)
    first = market.priced("AAA")
    market.profile.clear()
    again = market.priced("AAA")
    assert {k: again[k] for k in ("name", "price", "price_time", "change_pct", "old")} == {
        k: first[k] for k in ("name", "price", "price_time", "change_pct", "old")
    }
    assert market.sort_of("AAA") == {"sector": None, "industry": None, "fund": True, "fee": 0.1} and asked == ["AAA"]
    os.utime(market.feeds.SAVED / "profile_AAA.json", (0, 0))
    market.sort_of("AAA")
    assert asked == ["AAA", "AAA"]  # a sector is looked up again after a week


def test_saved_lists_are_used_for_half_a_day(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(market, "DATA", tmp_path)
    listed = pd.DataFrame({"symbol": ["NEW"], "name": ["New Company"], "fund": [False]})
    monkeypatch.setattr(market, "_fetch_listed", lambda: asked.append(1) or listed)
    monkeypatch.setattr(market, "directory", lambda: listed.assign(symbol="OLD"))
    for _ in range(2):
        market.tickers.clear()
        assert list(market.tickers()["symbol"]) == ["OLD", "NEW"]
    assert len(asked) == 1
    os.utime(tmp_path / "listed.parquet", (0, 0))
    market.tickers.clear()
    market.tickers()
    market.tickers.clear()
    assert len(asked) == 2


def test_a_long_history_keeps_every_low_and_both_ends():
    days = pd.bdate_range("2000-01-03", "2015-01-07")
    close = pd.Series(100.0, index=days)
    close["2008-10-08"] = 40.0  # one bad Wednesday
    close["2010-06-03"] = 200.0
    close.iloc[-1] = 150.0
    points = market.with_drops(close)
    assert len(points) < len(close) / 4
    assert [p["date"] for p in points] == sorted({p["date"] for p in points})
    assert (points[0]["date"], points[-1]["date"]) == ("2000-01-03", "2015-01-07")
    assert min(points, key=lambda p: p["drawdown"]) == {"date": "2008-10-08", "close": 40.0, "drawdown": -60.0}
    assert max(p["close"] for p in points) == 200.0
    assert points[-1]["drawdown"] == -25.0
    # Ten years or less have every day.
    assert len(market.with_drops(close["2006":])) == len(close["2006":])
    # A day that a chart marks is always there.
    assert pd.Timestamp("2003-05-14") in market.days_to_draw(close, [pd.Timestamp("2003-05-14")])


def test_shares_traded_leave_out_a_day_that_is_not_over(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 22, 15, 0, tzinfo=market.NY)

    monkeypatch.setattr(market, "datetime", Clock)
    days = pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22"])
    bars = pd.DataFrame({"Close": [1.0, 2.0, 4.0], "Volume": [300, 0, 50]}, index=days)
    points = market.with_volume(market.with_drops(bars["Close"]), market.traded(bars, "AAA"))
    assert [p["volume"] for p in points] == [300, None, None]
    assert market.traded(bars, "BTC-USD") is None and market.traded(bars.assign(Volume=0), "VTSAX") is None
    assert market.traded(bars[["Close"]], "AAA") is None
    assert "volume" not in market.with_volume(market.with_drops(bars["Close"]), None)[0]


def test_a_bar_for_a_week_is_its_usual_day():
    days = pd.bdate_range("2000-01-03", "2015-01-07")
    close = pd.Series(100.0, index=days)
    volume = pd.Series(range(len(days)), index=days, dtype=float)
    points = market.with_volume(market.with_drops(close), volume)
    counted, before = 0, -1
    for p in points:
        at = days.get_loc(p["date"])
        assert p["volume"] == round(volume.iloc[before + 1 : at + 1].mean())
        counted, before = counted + at - before, at
    assert counted == len(days) and len(points) < len(days) / 4


def test_the_smallest_companies_are_there_only_when_asked_for():
    def row(symbol, value, sp500=False):
        return {"symbol": symbol, "market_cap": value, "sector": "Energy", "sp500": sp500}

    rows = [row("BIG", 1e11, True), row("ODD", None, True), row("MID", 1e9), row("TINY", 4e6), row("NONE", None)]
    found = {
        s: screener.apply_filters(rows, {"scope": s, "sectors": [], "ranges": {}}) for s in ("sp500", "all", "every")
    }
    assert found == {
        "sp500": ["BIG", "ODD"],
        "all": ["BIG", "ODD", "MID"],
        "every": ["BIG", "ODD", "MID", "TINY", "NONE"],
    }


def test_a_company_without_a_sector_gets_the_one_yahoo_names(monkeypatch, tmp_path):
    monkeypatch.setattr(market.feeds, "SAVED", tmp_path / "saved")
    asked = []

    def ticker(symbol):
        asked.append(symbol)
        if symbol == "OFF":
            raise OSError
        return SimpleNamespace(info={"NEW": {"sector": "Healthcare", "industry": "Biotechnology"}}.get(symbol, {}))

    class Now:  # runs at once instead of beside the page
        def __init__(self, target, args, daemon):
            self.start = lambda: target(*args)

    monkeypatch.setattr(market.yf, "Ticker", ticker)
    monkeypatch.setattr(market, "threading", SimpleNamespace(Thread=Now))
    rows = [{"symbol": s, "sector": "Other", "industry": "Other"} for s in ("NEW", "ODD", "OFF")]
    rows.append({"symbol": "OLD", "sector": "Energy", "industry": "Oil"})
    screener.add_sorts(rows)
    assert sorted(asked) == ["NEW", "ODD", "OFF"] and rows[0]["sector"] == "Other"  # there the next time
    screener.add_sorts(rows)
    assert (rows[0]["sector"], rows[0]["industry"]) == ("Health Care", "Biotechnology")
    assert [r["sector"] for r in rows[1:]] == ["Other", "Other", "Energy"]
    assert sorted(asked) == ["NEW", "ODD", "OFF", "OFF"]  # only the one that did not answer is asked again


# --- Days on which the exchange stays shut without a plan -----------------------------------------


@pytest.fixture
def exchange(monkeypatch):
    """Prices of two shares that always trade. The days in `shut` have none, and `last` is the newest."""
    shut = {date(2025, 1, 9), date(2026, 12, 7)}
    last = {"SPY": None, "KO": None, "BTC-USD": None}

    def daily(symbol, *_):
        days = pd.bdate_range("2024-12-02", "2026-12-08")
        return pd.DataFrame(index=[d for d in days if market._planned(d.date()) and d.date() not in shut])

    monkeypatch.setattr(market, "daily", daily)
    monkeypatch.setattr(market, "live", lambda s: {"price_time": last[s].timestamp()})
    return shut, last


def ny(text):
    return datetime.fromisoformat(text).replace(tzinfo=market.NY)


def test_past_closings_come_from_the_prices(exchange):
    assert market.is_trading_day(date(2025, 1, 9))
    market.learn_closings(ny("2026-12-09 08:00"))
    assert not market.is_trading_day(date(2025, 1, 9)) and market.session(date(2025, 1, 9)) is None
    assert market.is_trading_day(date(2026, 12, 7))  # too recent: Yahoo can lack one of the last days
    assert json.loads(market.CLOSINGS.read_text()) == ["2025-01-09"]


def test_a_closing_shows_on_the_day_itself(exchange):
    _, last = exchange
    last |= {"SPY": ny("2026-12-08 16:00"), "KO": ny("2026-12-08 16:00"), "BTC-USD": ny("2026-12-09 10:20")}
    market.learn_closings(ny("2026-12-09 09:50"))
    assert market.is_open(ny("2026-12-09 11:00"))  # a late start says nothing yet
    market.learn_closings(ny("2026-12-09 10:25"))
    assert not market.is_open(ny("2026-12-09 11:00"))
    assert market.next_open(ny("2026-12-09 11:00")) == ny("2026-12-10 09:30")


def test_a_source_that_is_down_is_no_closing(exchange):
    _, last = exchange
    last |= dict.fromkeys(last, ny("2026-12-08 16:00"))
    market.learn_closings(ny("2026-12-09 11:00"))
    assert market.is_open(ny("2026-12-09 11:00"))


def test_a_wrong_closing_is_taken_back(exchange):
    market.CLOSINGS.write_text('["2026-12-08"]')
    assert not market.is_trading_day(date(2026, 12, 8))
    market.learn_closings(ny("2026-12-09 08:00"))
    assert market.is_trading_day(date(2026, 12, 8))


def test_the_exchange_opened_on_martin_luther_king_day_until_1997():
    assert market.is_trading_day(date(1997, 1, 20)) and not market.is_trading_day(date(1998, 1, 19))


def test_on_the_day_of_a_split_saved_prices_count_in_todays_shares(market_data):
    """The daily prices of the S&P 500 come once a day, after the close. A split counts from the morning."""
    members, hist, quotes = market_data
    quotes["AAA"]["regularMarketChangePercent"] = 100 * (110 / hist["Close"]["AAA"].dropna().iloc[-1] - 1)
    before = {r["symbol"]: r for r in screener.build_rows(members, market.with_latest_quotes(hist, quotes), quotes)}
    old = {f: v.copy() for f, v in hist.items()}
    symbol = hist["Close"].columns[0]
    for f in ("Close", "High"):
        old[f][symbol] *= 10  # as they were before ten shares were made of each
    after = {r["symbol"]: r for r in screener.build_rows(members, market.with_latest_quotes(old, quotes), quotes)}
    for k in ("vs_sma50", "vs_sma200", "rsi14", "from_high"):
        assert after[symbol][k] == pytest.approx(before[symbol][k], abs=0.5), k


@pytest.mark.parametrize(
    ("last", "factor"), [(100, 1), (110, 1), (1000, 0.1), (150, 2 / 3), (200, 0.5), (10, 10), (137, None), (4, 25)]
)
def test_what_a_split_did_to_the_saved_prices(last, factor):
    close = pd.Series([last * 1.01, last], index=pd.to_datetime(["2026-12-21", "2026-12-22"]))
    noon = datetime(2026, 12, 23, 12, tzinfo=market.NY).timestamp()
    quote = {"regularMarketPrice": 102.0, "regularMarketChangePercent": 2.0, "regularMarketTime": noon}
    found = screener._since_split(close, quote)
    assert np.isnan(found) if factor is None else found == pytest.approx(factor)


def test_a_price_history_that_misses_a_split_gives_no_rsi():
    days = pd.bdate_range(end="2026-12-21", periods=60)
    close = pd.DataFrame({"ODD": [75.0] * 30 + [18.0] * 29 + [9.7]}, index=days)
    rows = [{"symbol": "ODD", "rsi14": None}]
    screener.add_rsi(rows, close, {"ODD": other() | {"fiftyDayAverageChangePercent": 0.019}})
    assert rows[0]["rsi14"] is None


def test_a_price_to_earnings_below_one_is_not_shown():
    assert [market.real_pe(x) for x in (None, "Infinity", 1e-9, 0.4, 1, 27.5)] == [None, None, None, None, 1, 27.5]
