import sqlite3
from datetime import UTC, date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import alerts, earnings, feeds, journal, main, market, portfolio, upcoming, watchlist


def at(day: str, hour: int = 12, minute: int = 0) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=market.NY)


NOW = at("2027-01-04")  # a Monday


def info(day: datetime, estimate: bool | None = False, end: datetime | None = None) -> dict:
    return {
        "quoteType": "EQUITY",
        "longName": "Up Inc.",
        "earningsTimestampStart": int(day.timestamp()),
        "earningsTimestampEnd": int((end or day).timestamp()),
        "isEarningsDateEstimate": estimate,
    }


# --- Confirmed or expected ---


def test_a_date_that_passes_every_check_is_confirmed():
    day = at("2027-01-14", 8, 30)
    assert upcoming.read(info(day), [at("2027-01-14", 8)], NOW) == {
        "date": "2027-01-14",
        "confirmed": True,
        "time": "before",
    }


@pytest.mark.parametrize(
    ("data", "listed"),
    [
        (info(at("2027-01-14", 8), True), [at("2027-01-14", 8)]),  # Yahoo says it is an estimate
        (info(at("2027-01-14", 8), None), [at("2027-01-14", 8)]),  # Yahoo does not say
        (info(at("2027-01-14", 8)), []),  # missing from the other list, as FedEx was
        (info(at("2027-01-14", 8)), [at("2027-01-15", 8)]),  # the two lists disagree
        (info(at("2027-01-14", 8), end=at("2027-01-18", 8)), [at("2027-01-14", 8)]),  # a range of days
        (info(at("2027-01-14", 8)) | {"earningsTimestampEnd": None}, [at("2027-01-14", 8)]),
    ],
)
def test_any_doubt_makes_it_expected_and_hides_the_hour(data, listed):
    assert upcoming.read(data, listed, NOW) == {"date": "2027-01-14", "confirmed": False, "time": None}


@pytest.mark.parametrize("day", ["2027-02-27", "2027-02-15", "2027-01-18"])  # a Saturday and two holidays
def test_a_day_when_the_market_is_closed_is_never_confirmed(day):
    assert not upcoming.read(info(at(day, 8)), [at(day, 8)], NOW)["confirmed"]


def test_after_results_the_next_date_comes_from_the_list_and_is_only_expected():
    past = info(at("2026-12-17", 16))
    listed = [at("2027-03-30", 16), at("2026-12-17", 16)]
    assert upcoming.read(past, listed, NOW) == {"date": "2027-03-30", "confirmed": False, "time": None}
    # The same results listed again within days are not the next ones.
    twice = [at("2027-03-30", 16), at("2027-01-05", 16), at("2026-12-17", 16)]
    assert upcoming.read(past, twice, NOW)["date"] == "2027-03-30"
    assert upcoming.read(past, [at("2026-12-17", 16)], NOW)["date"] is None
    assert upcoming.read({}, [], NOW)["date"] is None


def test_a_late_evening_in_new_york_is_not_read_as_the_next_day():
    day = at("2027-01-14", 21)  # already the 15th in London
    assert upcoming.read(info(day), [day], NOW)["date"] == "2027-01-14"
    # It is still the 14th in New York, though it is the 15th in UTC.
    late = at("2027-01-14", 22).astimezone(UTC)
    assert upcoming.read(info(at("2027-01-14", 16)), [at("2027-01-14", 16)], late)["date"] == "2027-01-14"


@pytest.mark.parametrize(
    ("hour", "minute", "said"), [(8, 30, "before"), (9, 29, "before"), (16, 0, "after"), (5, 0, None), (12, 0, None)]
)
def test_the_hour_is_only_given_when_it_is_clear(hour, minute, said):
    day = at("2027-01-14", hour, minute)
    assert upcoming.read(info(day), [day], NOW)["time"] == said


def test_market_holidays():
    closed = (
        "2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25"
    )
    days = {d.date() for d in pd.bdate_range("2026-01-01", "2026-12-31") if not market.is_trading_day(d.date())}
    assert days == {date.fromisoformat(d) for d in closed.split()}
    assert market.is_trading_day(date(2021, 12, 31))  # New Year's Day 2022 was a Saturday


# --- Saving and checking again ---


@pytest.fixture
def yahoo(monkeypatch, tmp_path):
    """A pretend Yahoo. Set `day`, `estimate` or `down`; `asked` counts the requests."""

    class Yahoo:
        day, estimate, down, asked = at("2027-01-14", 8, 30), False, False, 0

        def __init__(self, symbol):
            self.symbol = symbol

        @property
        def info(self):
            Yahoo.asked += 1
            if Yahoo.down:
                raise OSError("no network")
            if self.symbol == "FUND":
                return {"quoteType": "ETF", "longName": "A fund"}
            return info(Yahoo.day, Yahoo.estimate) if Yahoo.day else {"quoteType": "EQUITY", "shortName": "New Co"}

    monkeypatch.setattr(upcoming.yf, "Ticker", Yahoo)
    monkeypatch.setattr(earnings, "listed", lambda _: [Yahoo.day] if Yahoo.day else [])
    monkeypatch.setattr(watchlist, "DB", tmp_path / "w.db")
    monkeypatch.setattr(portfolio, "DB", tmp_path / "p.db")
    monkeypatch.setattr(feeds, "DB", tmp_path / "f.db")
    return Yahoo


def test_dates_are_saved_and_checked_again_after_six_hours(yahoo):
    first = upcoming.next_results("UPP", at("2027-01-04", 8))
    assert (first["date"], first["confirmed"], first["name"], first["old"]) == ("2027-01-14", True, "Up Inc.", False)
    upcoming.next_results("UPP", at("2027-01-04", 13))
    assert yahoo.asked == 1
    yahoo.day, yahoo.estimate = at("2027-01-21", 16), True
    moved = upcoming.next_results("UPP", at("2027-01-04", 15))
    assert (moved["date"], moved["confirmed"], moved["time"]) == ("2027-01-21", False, None)


def test_when_yahoo_fails_the_saved_date_stays_and_says_it_is_old(yahoo):
    upcoming.next_results("UPP", at("2027-01-04", 8))
    yahoo.down = True
    later = upcoming.next_results("UPP", at("2027-01-05", 9))
    assert (later["date"], later["old"], later["checked"]) == ("2027-01-14", True, at("2027-01-04", 8).isoformat())
    upcoming.next_results("UPP", at("2027-01-05", 9, 20))
    assert yahoo.asked == 2  # not asked again for half an hour
    yahoo.down = False
    assert not upcoming.next_results("UPP", at("2027-01-05", 9, 31))["old"]


def test_a_saved_date_that_passed_is_not_shown(yahoo):
    upcoming.next_results("UPP", at("2027-01-04", 8))
    yahoo.down = True
    assert upcoming.next_results("UPP", at("2027-01-14", 20))["date"] == "2027-01-14"
    gone = upcoming.next_results("UPP", at("2027-01-15", 8))
    assert (gone["date"], gone["confirmed"], gone["time"]) == (None, False, None)


def test_a_failure_without_a_saved_date_is_an_error_not_a_guess(yahoo):
    yahoo.down = True
    with pytest.raises(market.DataUnavailable):
        upcoming.next_results("UPP", NOW)


def test_the_list_has_followed_and_owned_companies_in_date_order(yahoo, monkeypatch):
    monkeypatch.setattr(watchlist, "saved", lambda: (["AAA", "BBB", "FAR", "FUND", "NONE", "BAD"], 5))
    monkeypatch.setattr(portfolio, "held", lambda: ["OWN", "AAA"])
    today = datetime.now(market.NY).date()
    days = {"AAA": 9, "BBB": 2, "OWN": 30, "FAR": 31, "NONE": None}

    def one(symbol):
        if symbol == "BAD":
            return None
        ahead = days.get(symbol)
        day = None if ahead is None else (today + pd.Timedelta(days=ahead)).isoformat()
        return {"symbol": symbol, "date": day, "fund": symbol == "FUND"}

    monkeypatch.setattr(upcoming, "_try", one)
    got = upcoming.view()
    assert [r["symbol"] for r in got["items"]] == ["BBB", "AAA", "OWN"]
    assert (got["later"], got["unknown"], got["failed"]) == (None, ["NONE"], ["BAD"])
    monkeypatch.setattr(watchlist, "saved", lambda: (["FAR"], 5))
    monkeypatch.setattr(portfolio, "held", list)
    got = upcoming.view()
    assert (got["items"], got["later"]["symbol"]) == ([], "FAR")


def test_funds_and_companies_without_a_date(yahoo):
    assert upcoming.next_results("FUND", NOW)["fund"]
    yahoo.day = None
    got = upcoming.next_results("NEW", NOW)
    assert (got["date"], got["fund"], got["name"]) == (None, False, "New Co")


# --- Reminders ---


@pytest.fixture
def owner(yahoo, monkeypatch):
    monkeypatch.setattr(portfolio, "held", lambda: ["UPP"])
    upcoming.set_reminders(True, False)
    return yahoo


def ids(sent: list[str], now: datetime) -> list[str]:
    return [m["id"] for m in upcoming.messages(sent, now)]


def test_reminders_are_off_until_the_user_turns_them_on(yahoo, monkeypatch):
    monkeypatch.setattr(portfolio, "held", lambda: ["UPP"])
    assert upcoming.reminders() == {"remind": False, "reason": False, "fed": False}
    assert ids([], at("2027-01-13", 12)) == []
    assert yahoo.asked == 0


@pytest.mark.parametrize(
    ("results", "now", "due"),
    [
        (at("2027-01-14", 8), at("2027-01-13", 7, 59), False),
        (at("2027-01-14", 8), at("2027-01-13", 8), True),
        (at("2027-01-14", 8), at("2027-01-13", 23, 59), True),  # the laptop slept all day
        (at("2027-01-14", 8), at("2027-01-14", 0), False),  # may already be out
        (at("2027-01-14", 16), at("2027-01-14", 15, 59), True),
        (at("2027-01-14", 16), at("2027-01-14", 16), False),
        (at("2027-01-11", 8), at("2027-01-08", 9), True),  # Monday's results on Friday
        (at("2027-01-11", 8), at("2027-01-10", 9), True),  # and still on Sunday
        (at("2027-01-19", 8), at("2027-01-15", 9), True),  # Monday the 18th is a holiday
        (at("2027-01-19", 8), at("2027-01-14", 9), False),
        (at("2027-03-15", 8), at("2027-03-12", 8), True),  # clocks change on the Sunday between
    ],
)
def test_one_reminder_from_the_last_trading_day_before(owner, results, now, due):
    owner.day = results
    assert ids([], now) == ([f"results UPP {results.date()}"] if due else [])


def test_the_words_say_how_sure_the_date_is(owner):
    [sure] = upcoming.messages([], at("2027-01-13", 12))
    assert sure["title"] == "UPP results on Jan 14"
    assert sure["text"] == (
        "UPP: Up Inc. reports results on Thursday, Jan 14, before the market opens. "
        "Yahoo Finance lists this date as confirmed."
    )
    owner.estimate = True
    [unsure] = upcoming.messages([], at("2027-01-13", 20))
    assert unsure["title"] == "UPP results expected Jan 14"
    assert "is expected to report results on Thursday, Jan 14. This date is not confirmed." in unsure["text"]
    assert "market opens" not in unsure["text"]


def test_a_date_that_moves_after_a_reminder_gets_one_correction(owner):
    sent = ["results UPP 2027-01-14"]
    assert ids(sent, at("2027-01-13", 12)) == sent  # the same id, which is sent only once
    owner.day, owner.estimate = at("2027-01-21", 8), True
    [m] = upcoming.messages(sent, at("2027-01-13", 20))
    assert m["id"] == "moved UPP 2027-01-14"
    assert "expected to report results on Thursday, Jan 21" in m["text"]
    assert "An earlier message said Thursday, Jan 14. The date has changed." in m["text"]
    owner.day = at("2027-01-22", 8)  # moved again: the id is the same, so nothing more is sent
    assert ids(sent, at("2027-01-14", 3)) == ["moved UPP 2027-01-14"]
    # Close to the new date there is one reminder, not a reminder and a correction.
    assert ids(sent, at("2027-01-21", 9)) == ["results UPP 2027-01-22"]


def test_the_next_quarter_is_not_a_moved_date(owner):
    owner.day = at("2027-04-14", 8)
    assert ids(["results UPP 2027-01-14"], at("2027-01-14", 12)) == []


def test_another_company_with_a_similar_ticker_is_not_mixed_up(owner):
    owner.day = at("2027-01-21", 8)
    assert ids(["results UPPX 2027-01-14", "results UP 2027-01-14"], at("2027-01-13", 12)) == []


def test_an_old_date_says_so(owner):
    upcoming.next_results("UPP", at("2027-01-11", 8))
    owner.down = True
    [m] = upcoming.messages([], at("2027-01-13", 12))
    assert "The date could not be checked again since Monday, Jan 11." in m["text"]


def test_the_users_words_are_sent_only_when_they_ask(owner, monkeypatch):
    conditions = [
        {"text": "Debt grew more than 50% in a year", "met": True},
        {"text": "Price fell below $90", "met": None},
    ]
    note = {"symbol": "UPP", "text": "Cheap " * 200, "conditions": conditions}
    monkeypatch.setattr(journal, "view", lambda s: [note] if s == "UPP" else [])
    now = at("2027-01-13", 12)
    assert "Cheap" not in upcoming.messages([], now)[0]["text"]
    upcoming.set_reminders(True, True)
    text = upcoming.messages([], now)[0]["text"]
    assert "Why you own it: Cheap Cheap" in text and "…" in text and len(text) < 900
    assert "- Debt grew more than 50% in a year (true now)\n- Price fell below $90" in text
    monkeypatch.setattr(journal, "view", lambda _: [])
    assert "Why you own it" not in upcoming.messages([], now)[0]["text"]

    def broken(_):
        raise sqlite3.OperationalError("locked")

    monkeypatch.setattr(journal, "view", broken)
    assert "reports results" in upcoming.messages([], now)[0]["text"]  # the reminder still goes


def test_a_reminder_is_sent_once_per_channel_and_again_only_if_it_failed(owner, monkeypatch):
    out, broken = [], {"Email"}

    def channel(name):
        def send(subject, text):
            if name in broken:
                raise alerts.DeliveryFailed("no")
            out.append((name, subject, text))

        return send

    real = upcoming.messages
    monkeypatch.setattr(upcoming, "messages", lambda sent: real(sent, at("2027-01-13", 12)))
    monkeypatch.setattr(alerts, "channels", lambda: {n: channel(n) for n in ("Telegram", "Email")})
    monkeypatch.setattr(alerts, "pending", alerts._results)
    alerts.run()
    alerts.run()
    assert [n for n, *_ in out] == ["Telegram"]
    broken.clear()
    alerts.run()
    alerts.run()
    assert [n for n, *_ in out] == ["Telegram", "Email"]
    assert out[0][1] == "MMI: UPP results on Jan 14"


def test_a_problem_with_reminders_does_not_hold_back_other_alerts(owner, monkeypatch):
    def broken(_):
        raise RuntimeError

    monkeypatch.setattr(upcoming, "messages", broken)
    assert alerts._results() == []


def test_sold_stocks_are_not_owned(yahoo, monkeypatch):
    def trade(symbol, side, shares, day="2025-01-02"):
        return {"id": 1, "symbol": symbol, "day": day, "side": side, "shares": shares, "price": 1.0, "fee": 0.0}

    trades = [trade("KEEP", "buy", 5), trade("GONE", "buy", 5), trade("GONE", "sell", 20, "2025-06-02")]
    trades += [trade("PART", "buy", 5), trade("PART", "sell", 2, "2025-06-02")]
    monkeypatch.setattr(portfolio, "saved", lambda: trades)
    split = pd.Series([4.0], index=pd.DatetimeIndex(["2025-03-03"]))  # 5 shares became 20
    none = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    monkeypatch.setattr(portfolio, "_history", lambda s, _: {"splits": split if s == "GONE" else none})
    assert portfolio.held() == ["KEEP", "PART"]


def test_the_choice_is_saved_through_the_api(yahoo, monkeypatch):
    monkeypatch.setattr(alerts, "channels", dict)
    client = TestClient(main.app)
    first = {"remind": False, "reason": False, "fed": False, "month": True, "month_sent": False, "channels": []}
    assert client.get("/api/reminders").json() == first
    assert client.put("/api/reminders", json={"remind": True, "reason": False, "fed": True}).status_code == 204
    got = client.get("/api/reminders").json()
    assert got["remind"] is True and got["fed"] is True
    assert client.put("/api/reminders", json={"remind": True}).status_code == 422
