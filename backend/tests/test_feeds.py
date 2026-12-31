import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import pytest

from app import feeds, market

WEDNESDAY = datetime(2026, 6, 17, 11, 0, tzinfo=market.NY)


def at(day: int, hour: int = 16) -> float:
    return datetime(2026, 6, day, hour, tzinfo=market.NY).timestamp()


@pytest.fixture(autouse=True)
def separate_files(monkeypatch, tmp_path):
    monkeypatch.setattr(feeds, "DB", tmp_path / "feeds.db")
    monkeypatch.setattr(feeds, "SAVED", tmp_path / "saved")
    cached = [market.quotes, market.profile, market.daily, market.backup_quote]
    for function in cached:
        function.clear()
    yield
    for function in cached:
        function.clear()


def fail(*_args, **_kwargs):
    raise ConnectionError("no route to https://example.com/q?apikey=SECRET")


def test_the_last_copy_is_used_when_a_source_fails():
    assert feeds.with_copy("Prices", "x", lambda: {"a": 1}) == {"a": 1}
    assert feeds.status()[0]["working"]
    assert feeds.with_copy("Prices", "x", fail) == {"a": 1}
    assert not feeds.status()[0]["working"]


def test_a_failure_without_a_copy_is_raised_and_recorded_without_the_address():
    with pytest.raises(ConnectionError):
        feeds.with_copy("Prices", "x", fail)
    assert "SECRET" not in feeds.status()[0]["error"]


def test_an_unknown_ticker_does_not_mark_the_source_as_broken():
    def unknown():
        raise market.DataUnavailable("no such company")

    with pytest.raises(market.DataUnavailable):
        feeds.with_copy("Prices", "x", unknown, (market.DataUnavailable,))
    assert feeds.status() == []


@pytest.mark.parametrize(
    ("price_time", "one_behind", "two_behind"),
    [
        (at(17, 10), False, False),
        (at(16), False, False),
        (at(15), True, False),
        (at(12), True, True),
        (None, True, True),
    ],
)
def test_old_prices_are_recognised(price_time, one_behind, two_behind):
    assert market.is_behind(price_time, now=WEDNESDAY) == one_behind
    assert market.is_behind(price_time, closes=2, now=WEDNESDAY) == two_behind


def test_a_monday_morning_price_from_friday_is_current():
    assert not market.is_behind(at(12), now=datetime(2026, 6, 15, 9, 0, tzinfo=market.NY))


def test_after_a_holiday_no_backup_is_asked(monkeypatch):
    """It was asked for every share on every page, until its 25 requests of the day were gone."""
    eve = datetime(2026, 12, 24, 13, 0, tzinfo=market.NY).timestamp()
    sunday = datetime(2026, 12, 27, 10, 0, tzinfo=market.NY)
    assert not market.is_behind(eve, now=sunday)
    assert market.is_behind(eve, now=sunday + timedelta(days=2)) and not market.is_behind(eve, closes=2, now=sunday)


OLD = {"name": "Acme", "price": 50.0, "price_time": at(1), "change_pct": 1.0, "pe": 20.0, "market_cap": 5e9}
NEWER = {"price": 60.0, "price_time": at(16), "change_pct": 2.0, "price_source": market.BACKUP}


def test_the_backup_replaces_an_older_price_and_the_figures_based_on_it(monkeypatch):
    monkeypatch.setattr(market, "backup_quote", lambda _: NEWER)
    out = market.freshest(OLD, "ACME")
    assert (out["price"], out["price_source"], out["name"]) == (60.0, market.BACKUP, "Acme")
    assert out["pe"] is None and out["market_cap"] is None


def test_an_older_backup_is_ignored(monkeypatch):
    monkeypatch.setattr(market, "backup_quote", lambda _: {**NEWER, "price_time": OLD["price_time"] - 86400})
    out = market.freshest(OLD, "ACME")
    assert out["price"] == 50.0 and out["old"]


def test_the_backup_does_not_replace_a_price_from_the_same_day(monkeypatch):
    """On Christmas Eve trading ends at 1 PM. The backup names only the day, which counts as 4 PM."""
    monkeypatch.setattr(market, "backup_quote", lambda _: {**NEWER, "price_time": at(1, 16)})
    out = market.freshest({**OLD, "price_time": at(1, 13)}, "ACME")
    assert (out["price"], out["pe"], out["market_cap"]) == (50.0, 20.0, 5e9)


def test_the_backup_key_never_reaches_an_error(monkeypatch):
    monkeypatch.setenv("ALPHA_VANTAGE_KEY", "SECRET")

    def refuse(*_args, **_kwargs):
        raise market.requests.ConnectionError("https://www.alphavantage.co/query?apikey=SECRET")

    monkeypatch.setattr(market.requests, "get", refuse)
    with pytest.raises(market.DataUnavailable) as caught:
        market.backup_quote("IBM")
    assert "SECRET" not in str(caught.value) and caught.value.__suppress_context__
    assert "SECRET" not in str(feeds.status())


def test_the_backup_answer_is_read_correctly(monkeypatch):
    answer = {"05. price": "280.7600", "07. latest trading day": "2026-06-16", "10. change percent": "-0.2416%"}
    reply = type("Reply", (), {"json": lambda self: {"Global Quote": answer}})()
    monkeypatch.setenv("ALPHA_VANTAGE_KEY", "key")
    monkeypatch.setattr(market.requests, "get", lambda *_a, **_k: reply)
    out = market.backup_quote("IBM")
    assert (out["price"], out["change_pct"], out["price_time"]) == (280.76, -0.2416, at(16))


def test_a_backup_that_refuses_is_recorded(monkeypatch):
    reply = type("Reply", (), {"json": lambda self: {"Information": "daily limit reached"}})()
    monkeypatch.setenv("ALPHA_VANTAGE_KEY", "key")
    monkeypatch.setattr(market.requests, "get", lambda *_a, **_k: reply)
    with pytest.raises(market.DataUnavailable):
        market.backup_quote("IBM")
    assert not feeds.status()[0]["working"]


def test_saved_price_history_is_used_when_yahoo_fails(monkeypatch):
    columns = ["Open", "High", "Low", "Close", "Volume"]
    index = pd.date_range("2026-06-01", periods=5, tz=market.NY)
    good = type("T", (), {"history": lambda self, **_: pd.DataFrame(1.0, index=index, columns=columns)})
    monkeypatch.setattr(market.yf, "Ticker", lambda _: good())
    first = market.daily("ACME", 5, False)
    market.daily.clear()
    monkeypatch.setattr(market.yf, "Ticker", lambda _: type("T", (), {"history": fail})())
    pd.testing.assert_frame_equal(market.daily("ACME", 5, False), first, check_freq=False)


def test_a_file_is_whole_whenever_someone_reads_it(tmp_path):
    """Two pages that fetch the same prices write the file at once, and a third reads it meanwhile."""
    path, sizes, stop = tmp_path / "deeper" / "prices.parquet", set(), threading.Event()
    frames = [pd.DataFrame({"Close": range(n)}) for n in (200_000, 300_000)]
    feeds.keep(path, frames[0].to_parquet)

    def read():
        while not stop.is_set():
            sizes.add(len(feeds.table(path)))
        return True

    with ThreadPoolExecutor(3) as pool:
        reader = pool.submit(read)
        for job in [pool.submit(feeds.keep, path, frames[i % 2].to_parquet) for i in range(40)]:
            job.result()
        stop.set()
        assert reader.result()
    assert sizes <= {200_000, 300_000} and [p.name for p in path.parent.iterdir()] == ["prices.parquet"]


def test_writing_that_fails_leaves_the_older_file(tmp_path, monkeypatch):
    path = tmp_path / "a.json"
    feeds.keep(path, lambda to: to.write_text("old"))

    def breaks(to):
        to.write_text("ne")
        raise OSError("the disk is full")

    with pytest.raises(OSError):
        feeds.keep(path, breaks)
    monkeypatch.setattr(type(path), "replace", lambda *_: (_ for _ in ()).throw(PermissionError("in use")))
    feeds.keep(path, lambda to: to.write_text("new"))  # Windows, while someone reads it
    assert path.read_text() == "old" and len(list(tmp_path.glob("*"))) == len(list(tmp_path.glob("a.json")))
