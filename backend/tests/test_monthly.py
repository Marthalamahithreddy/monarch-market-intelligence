from datetime import date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_portfolio import bars, trade, world  # noqa: F401

from app import alerts, backup, goals, market, monthly, notices, portfolio, year
from app.main import app

client = TestClient(app)
MAY, JULY = "month 2026-05", datetime(2026, 7, 1, 8, tzinfo=market.NY)


def at(day: str, hour: int = 12, minute: int = 0) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=market.NY)


def steps(before, after, since="2026-05-18", dividends=None):
    """One price until a day, and another from it."""
    frame = bars(before, dividends=dividends)
    late = frame.index >= since
    for name, by in (("Close", 1), ("High", 1.01), ("Low", 0.99)):
        frame.loc[late, name] = after * by
    return frame


@pytest.fixture
def owner(world, monkeypatch):  # noqa: F811
    """Someone who owned 10 shares long before May 2026, in which they rose from $100 to $120."""
    world["AAA"], world["SPY"] = steps(100.0, 120.0), steps(400.0, 440.0)
    portfolio.add([trade()])
    monthly._since(date(2026, 1, 1))
    return world


def test_the_message_says_what_the_month_brought(owner):
    owner["AAA"] = steps(100.0, 120.0, dividends={"2026-05-06": 1.5, "2026-06-02": 9.0})
    out = monthly.about(date(2026, 5, 31))
    assert out["title"] == "Your May 2026"
    assert out["text"].split("\n") == [
        "Your investments gained $215 in May. They were worth $1,200 at its end.",
        "That counts $15 of dividends.",
        "The same money in an S&P 500 fund would have gained $98.",  # the dividend was taken out before the rise
    ]


def test_money_added_or_taken_out_is_not_a_gain(owner):
    portfolio.add(
        [trade(day="2026-05-20", shares=5, price=120.0), trade(day="2026-05-22", side="sell", shares=3, price=120.0)]
    )
    text = monthly.about(date(2026, 5, 31))["text"]
    assert "gained $200 in May. They were worth $1,440" in text
    assert "fund would have gained $100" in text


def test_a_loss_and_an_empty_end(owner):
    owner["AAA"] = steps(100.0, 90.0)
    portfolio.add([trade(day="2026-05-27", side="sell", shares=10, price=90.0)])
    assert monthly.about(date(2026, 5, 31))["text"].startswith(
        "Your investments lost $100 in May. You owned none at its end."
    )


def test_the_months_add_up_to_the_year(owner, monkeypatch):
    owner["AAA"] = steps(100.0, 120.0, dividends={"2026-02-03": 1.0})
    portfolio.add([trade(day="2026-03-10", shares=4, price=101.0, fee=2.0)])
    found = portfolio.work_out(portfolio.saved())
    ends = [date(2025, 12, 31), *(d.date() for d in pd.date_range("2026-01-31", "2026-06-30", freq="ME"))]
    one = lambda a, b: sum(r["gain"] for r in year.between(found, a, b, lambda _: 1.0)[0])  # noqa: E731
    parts = [one(a, b) for a, b in zip(ends, ends[1:], strict=False)]
    assert sum(parts) == pytest.approx(one(ends[0], ends[-1])) and one(ends[0], ends[-1]) == pytest.approx(284)


@pytest.mark.parametrize(
    ("now", "due"),
    [
        (at("2026-06-01", 7, 59), False),
        (at("2026-06-01", 8), True),
        (at("2026-06-10", 23), True),  # the computer was off for a while
        (at("2026-06-11"), False),
        (at("2026-05-31", 23), False),
    ],
)
def test_it_comes_in_the_first_days_of_the_next_month(owner, now, due):
    assert [m["id"] for m in monthly.messages(now)] == ([MAY] if due else [])


def test_a_newcomer_gets_no_message_about_the_time_before(world):  # noqa: F811
    assert monthly.messages(at("2026-05-28")) == []  # without trades nothing is noted either
    portfolio.add([trade()])
    assert monthly.messages(at("2026-06-03")) == []
    assert [m["id"] for m in monthly.messages(JULY)] == ["month 2026-06"]


def test_it_waits_for_the_last_prices_of_the_month(owner):
    owner["AAA"] = owner["AAA"][:"2026-05-28"]
    owner_quote = datetime(2026, 5, 28, 16, tzinfo=market.NY).timestamp()
    quote = {"name": "AAA", "price": 120.0, "price_time": owner_quote, "change_pct": 0.0, "market_cap": None}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(monthly.watchlist, "latest_quote", lambda _: quote | {"price_source": "test", "old": False})
        with pytest.raises(market.DataUnavailable, match="not arrived"):
            monthly.about(date(2026, 5, 31))


def test_a_missing_price_holds_it_back_only_if_it_mattered(owner):
    owner["BBB"] = bars(50.0)
    portfolio.add([trade("BBB", "2025-02-03", price=50.0), trade("BBB", "2025-03-03", "sell", price=50.0)])
    del owner["BBB"]
    assert "gained $200" in monthly.about(date(2026, 5, 31))["text"]  # sold a year before
    del owner["AAA"]
    assert monthly.messages(at("2026-06-02")) == []
    with pytest.raises(market.DataUnavailable, match="No price is available for AAA"):
        monthly.about(date(2026, 5, 31))


def test_without_an_index_the_rest_is_still_told(owner):
    del owner["SPY"]
    assert "The S&P 500 could not be compared." in monthly.about(date(2026, 5, 31))["text"]


def test_goals_are_named_with_how_they_stand(owner, monkeypatch):
    found = [
        {"name": "House", "standing": "even"},
        {"name": "Car", "standing": "there"},
        {"name": "X", "standing": None},
    ]
    monkeypatch.setattr(goals, "check", lambda: found)
    last = monthly.about(date(2026, 5, 31))["text"].split("\n")[-1]
    assert last == "Your goals now: House, on track; Car, you have enough now; X, could not be checked."

    def down():
        raise OSError

    monkeypatch.setattr(goals, "check", down)
    assert monthly.about(date(2026, 5, 31))["text"].endswith("Your goals could not be checked.")


@pytest.fixture
def outbox(owner, monkeypatch):
    """Everything but the monthly message is quiet, and the clock says June 2."""
    sent = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at("2026-06-02").astimezone(tz)

    monkeypatch.setattr(monthly, "datetime", Clock)
    monkeypatch.setattr(notices, "datetime", Clock)
    notices.keep([])  # the list was filled once before
    monkeypatch.setattr(alerts, "pending", alerts._month)
    monkeypatch.setattr(alerts, "channels", lambda: {"Telegram": lambda *message: sent.append(message)})
    return sent


def test_it_stays_on_this_computer_until_the_user_wants_it_sent(outbox):
    assert alerts.run() == {"Telegram": "nothing new"} and outbox == []
    (notice,) = notices.view()["items"]
    assert (notice["kind"], notice["title"], notice["seen"]) == ("month", "Your May 2026", False)
    assert notice["text"].count("\n") == 1  # all of it, and not only the first line
    assert notices.unseen()["own"] == []  # amounts are not put on the screen by themselves
    monthly.choose(None, True)
    assert alerts.run() == {"Telegram": "sent 1"}
    assert alerts.run() == {"Telegram": "nothing new"}
    ((subject, text),) = outbox
    assert subject == "MMI: Your May 2026" and text.startswith(notice["text"])


def test_it_is_worked_out_once_and_then_stays_as_it_was(outbox, monkeypatch):
    alerts.run()
    first = notices.view()["items"]
    monkeypatch.setattr(monthly, "about", lambda _: pytest.fail("worked out again"))
    portfolio.add([trade(day="2026-05-04", shares=50)])
    alerts.run()
    assert notices.view()["items"] == first


def test_it_can_be_turned_off(outbox):
    monthly.choose(False, None)
    alerts.run()
    assert notices.view()["items"] == []


def test_a_problem_with_it_does_not_hold_back_other_alerts(monkeypatch):
    def broken():
        raise ValueError

    monkeypatch.setattr(monthly, "messages", broken)
    assert alerts._month() == []


def test_the_choices_and_a_look_at_last_month_through_the_api(outbox):
    others = {"remind": False, "reason": False}
    assert client.put("/api/reminders", json=others | {"month": True, "month_sent": True}).status_code == 204
    assert client.put("/api/reminders", json=others).status_code == 204  # an older page leaves them as they are
    got = client.get("/api/reminders").json()
    assert (got["month"], got["month_sent"]) == (True, True)
    assert client.get("/api/reminders/month").json()["title"] == "Your May 2026"
    assert notices.view()["items"] == [] and outbox == []
    portfolio.delete_all()
    answer = client.get("/api/reminders/month")
    assert answer.status_code == 404 and "owned nothing in May 2026" in answer.json()["detail"]


def test_the_choice_is_part_of_a_backup(owner):
    monthly.choose(True, True)
    name = backup.make("manual", "test")
    monthly.choose(False, False)
    backup.restore(backup.content(name))
    assert monthly.choices() == {"month": True, "month_sent": True}
