from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from app import alerts, events, feeds, market, notices, watchlist

FRI, MON, TUE = date(2026, 6, 12), date(2026, 6, 15), date(2026, 6, 16)
DAYS = [FRI, MON, TUE]


def moment(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 6, day, hour, minute, tzinfo=market.NY)


@pytest.mark.parametrize(
    ("when", "day"),
    [
        (moment(12, 9), FRI),
        (moment(12, 15, 59), FRI),
        (moment(12, 16, 5), MON),  # after Friday's close
        (moment(14, 12), MON),  # on Sunday
        (moment(16, 17), None),  # after the last close there is
    ],
)
def test_news_belongs_to_the_first_close_after_it(when, day):
    assert events.felt_on(when, DAYS) == day


@pytest.fixture
def quiet_market(monkeypatch):
    index = pd.DatetimeIndex(DAYS)
    middle = pd.Series([0.1, -2.0, 0.3], index=index)
    monkeypatch.setattr(events, "typical_moves", lambda: (middle, pd.DataFrame({"Tech": middle * 2}), {"UPP": "Tech"}))


def filing(accepted: datetime, id: str = "f1") -> dict:
    return {
        "id": id,
        "symbol": "UPP",
        "form": "8-K",
        "events": ["Changed directors or executives"],
        "important": True,
        "accepted": accepted.isoformat(),
        "url": "https://www.sec.gov/x",
    }


def test_a_move_gets_only_that_days_filings_and_the_market_comparison(quiet_market):
    filed = [filing(moment(12, 16, 30)), filing(moment(15, 18), "f2")]
    out = events.reasons_for({"symbol": "UPP", "date": "2026-06-15"}, DAYS, filed, [])
    assert [f["id"] for f in out["filings"]] == ["f1"]
    assert (out["market_pct"], out["sector"], out["sector_pct"]) == (-2.0, "Tech", -4.0)


def test_filings_that_could_not_be_checked_are_not_reported_as_none(quiet_market):
    move = {"symbol": "UPP", "name": "Up", "date": "2026-06-15", "change_pct": -6.0, "close": 94.0}
    unknown = events.reasons_for(move, DAYS, None, [])
    assert unknown["filings"] is None
    assert "could not be checked" in alerts._move_text(move, unknown)
    assert "No SEC filing" in alerts._move_text(move, {**unknown, "filings": []})


@pytest.fixture
def inbox(monkeypatch, tmp_path):
    """A watchlist with one move today, explained by a filing, and a second channel that can fail."""
    today = datetime.now(market.NY)
    day = today.date().isoformat()
    move = {"symbol": "UPP", "name": "Up Co", "date": day, "change_pct": -6.0, "close": 94.0}
    old = {**move, "date": (today - timedelta(days=10)).date().isoformat()}
    explained, other = filing(today), filing(today, "f2")
    why = {"filings": [explained], "news": [], "market_pct": -0.5, "sector": None, "sector_pct": None}
    monkeypatch.setattr(watchlist, "DB", tmp_path / "watchlist.db")
    monkeypatch.setattr(feeds, "DB", tmp_path / "feeds.db")
    monkeypatch.setattr(watchlist, "view", lambda: {"moves": [move, old], "stocks": []})
    found = {"reasons": {f"UPP {day}": why}, "filings": [explained, other]}
    monkeypatch.setattr(events, "view", lambda _: found)
    monkeypatch.setattr(alerts, "_insider_buys", lambda *_: [])
    monkeypatch.setattr(alerts.portfolio, "held", list)
    box = {"good": [], "bad": [], "broken": True}

    def bad(subject, text):
        if box["broken"]:
            raise alerts.DeliveryFailed("no")
        box["bad"].append(text)

    ready = {"Good": lambda subject, text: box["good"].append((subject, text)), "Bad": bad}
    monkeypatch.setattr(alerts, "channels", lambda: ready)
    return box


def test_each_alert_is_sent_once_and_says_what_else_happened(inbox):
    alerts.run()
    alerts.run()
    [(subject, text)] = inbox["good"]
    assert subject == "MMI: UPP down 6.0%, UPP filing"
    assert text.count("https://www.sec.gov/x") == 2  # one under the move, one separate filing
    assert "Changed directors or executives" in text and "-0.5%" in text


def test_a_failed_channel_is_tried_again_without_repeating_the_others(inbox):
    assert alerts.run()["Bad"].startswith("failed")
    inbox["broken"] = False
    assert alerts.run() == {"Good": "nothing new", "Bad": "sent 2"}
    assert len(inbox["good"]) == 1 and len(inbox["bad"]) == 1


def test_without_a_channel_the_app_still_lists_what_it_found(inbox, monkeypatch):
    monkeypatch.setattr(alerts, "channels", dict)
    assert alerts.run() == {}
    listed = notices.view()["items"]
    assert {n["title"] for n in listed} == {"UPP down 6.0%", "UPP filing"}
    assert all(n["symbol"] == "UPP" and "http" not in n["text"] for n in listed)


def test_email_goes_to_the_chosen_address_over_a_secure_connection(monkeypatch):
    sent = []

    class Server:
        def __init__(self, host, port, timeout):
            sent.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def login(self, user, password):
            sent.append((user, password))

        def send_message(self, message):
            sent.append((message["To"], message["Subject"], message.get_content().strip()))

    for name, value in {"SMTP_USER": "me@example.com", "SMTP_PASSWORD": "pw", "ALERT_EMAIL": "you@example.com"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.setattr(alerts.smtplib, "SMTP_SSL", Server)
    alerts.email("MMI: test", "Hello")
    assert sent == [("smtp.gmail.com", 465), ("me@example.com", "pw"), ("you@example.com", "MMI: test", "Hello")]


def test_a_telegram_failure_does_not_reveal_the_token(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")

    def refuse(url, **_):
        raise alerts.requests.ConnectionError(url)

    monkeypatch.setattr(alerts.requests, "post", refuse)
    with pytest.raises(alerts.DeliveryFailed) as caught:
        alerts.telegram("s", "t")
    assert "SECRET" not in str(caught.value) and caught.value.__suppress_context__
