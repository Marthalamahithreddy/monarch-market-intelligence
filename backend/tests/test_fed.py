from datetime import date, datetime

import pytest

from app import alerts, fed, feeds, market, portfolio, upcoming


def at(day: str, hour: int = 12, minute: int = 0) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=market.NY)


def row(month: str, days: str, statement: str = "") -> str:
    link = f'<a href="/newsevents/pressreleases/monetary{statement}a.htm">HTML</a>' if statement else ""
    return (
        f'<div class="fomc-meeting__month col-xs-5"><strong>{month}</strong></div>\n'
        f'<div class="fomc-meeting__date col-xs-4">{days}</div><div>{link}</div>'
    )


def calendar(*held: str) -> str:
    """Three meetings. `held` lists those with a statement."""
    dates = {"20261209": ("December", "8-9*"), "20270127": ("January", "26-27"), "20270317": ("March", "16-17*")}
    rows = {k: row(*v, k if k in held else "") for k, v in dates.items()}
    return (
        f"<h4><a>2026 FOMC Meetings</a></h4>{rows['20261209']}"
        f"<h4><a>2027 FOMC Meetings</a></h4>{rows['20270127']}{rows['20270317']}"
    )


def statement(words: str) -> str:
    against = (
        "Voting against was A, who preferred to lower the target range for the federal funds rate to 1 to 2 percent."
    )
    return f"<p>In support of its goals, the Committee decided to {words}.</p><p>{against}</p>"


RAISED = statement("raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4‑1/4 percent")
KEPT = statement("maintain the target range for the federal funds rate at 4 to 4-1/4 percent")


@pytest.fixture
def site(monkeypatch):
    """A pretend Fed website: `pages` maps the end of an address to a page."""
    pages = {"calendars.htm": calendar("20261209"), "20261209a.htm": RAISED}

    def get(url):
        if pages.get("down"):
            raise OSError("no network")
        return next(page for end, page in pages.items() if url.endswith(end))

    monkeypatch.setattr(fed, "_get", get)
    return pages


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("raise {} by 1/4 percentage point to 4 to 4‑1/4 percent", ("raised", 4, 4.25)),
        ("lower {} by 1/2 percentage point, to 4-3/4 to 5 percent", ("cut", 4.75, 5)),
        ("maintain {} at 3-1/2 to 3-3/4 percent", ("kept", 3.5, 3.75)),
        ("lower {} to 0 to 1/4 percent", ("cut", 0, 0.25)),
    ],
)
def test_what_a_statement_decided(words, expected):
    said = statement(words.format("the target range for the federal funds rate"))
    assert tuple(fed.decision(said).values()) == expected


def test_a_statement_that_is_not_clear_is_not_read():
    assert fed.decision(statement("continue its review of its strategy")) is None
    assert fed.decision(statement("maintain the target range for the federal funds rate at 4-1/4 to 4 percent")) is None


def test_only_regular_meetings_are_listed_on_their_last_day():
    page = "<a>2027 FOMC Meetings</a>" + "".join(
        [row("January", "26-27"), row("Apr/May", "30-1"), row("August", "22 (notation vote)"), row("June", "8-9*")]
    )
    assert fed.meetings(page) == [date(2027, 1, 27), date(2027, 5, 1), date(2027, 6, 9)]


def test_the_next_date_is_confirmed_by_the_meeting_before_it(site):
    got = fed.view(at("2026-12-25"))
    assert (got["date"], got["confirmed"], got["missing"]) == ("2027-01-27", True, None)
    assert (got["last"]["action"], got["last"]["high"]) == ("raised", 4.25)
    # On the day itself it stays the next one until the statement is out.
    assert fed.view(at("2027-01-27", 14, 5))["date"] == "2027-01-27"
    site |= {"calendars.htm": calendar("20261209", "20270127"), "20270127a.htm": KEPT}
    got = fed.view(at("2027-01-27", 14, 20))
    assert (got["date"], got["confirmed"]) == ("2027-03-17", True)
    assert (got["last"]["date"], got["last"]["action"]) == ("2027-01-27", "kept")


def test_when_the_website_fails_the_old_copy_never_passes_for_the_latest_decision(site):
    fed.view(at("2027-01-26"))
    site["down"] = True
    got = fed.view(at("2027-01-28"))
    assert (got["date"], got["confirmed"], got["missing"], got["old"]) == ("2027-03-17", False, "2027-01-27", True)
    assert not feeds.status()[0]["working"]
    del site["down"]
    site |= {"calendars.htm": calendar("20261209", "20270127"), "20270127a.htm": KEPT}
    assert fed.view(at("2027-01-28", 12, 5))["missing"] == "2027-01-27"  # not asked again within ten minutes
    assert fed.view(at("2027-01-28", 12, 11))["missing"] is None


def test_an_unreadable_decision_is_not_replaced_by_the_one_before(site):
    site |= {"calendars.htm": calendar("20261209", "20270127"), "20270127a.htm": "<p>New words.</p>"}
    last = fed.view(at("2027-01-28"))["last"]
    assert (last["date"], last["action"]) == ("2027-01-27", None)


def test_a_statement_between_meetings_about_something_else_is_passed_over(site):
    site["calendars.htm"] += row("January", "5 (notation vote)", "20270105")
    site["20270105a.htm"] = "<p>The Committee renewed its strategy.</p>"
    assert fed.view(at("2027-01-06"))["last"]["date"] == "2026-12-09"


def test_nothing_is_shown_when_nothing_ever_loaded(site):
    site["down"] = True
    assert fed.view(at("2026-12-25")) is None
    site.pop("down")
    site["calendars.htm"] = "<html>A new design</html>"
    assert fed.view(at("2026-12-26")) is None


# --- The reminder ---


def test_the_reminder_is_off_until_chosen_and_apart_from_the_others(site, monkeypatch):
    monkeypatch.setattr(portfolio, "held", list)
    assert upcoming.messages([], at("2027-01-26", 9)) == []
    upcoming.set_reminders(False, False, True)
    [m] = upcoming.messages([], at("2027-01-26", 9))
    assert (m["id"], m["title"]) == ("fed 2027-01-27", "Fed decision on Jan 27")
    assert "decides on interest rates on Wednesday, Jan 27. Its rate is now 4–4.25%." in m["text"]
    upcoming.set_reminders(True, False)  # an older page does not know this choice
    assert upcoming.reminders() == {"remind": True, "reason": False, "fed": True}


@pytest.mark.parametrize(
    ("now", "due"),
    [
        (at("2027-01-26", 7, 59), False),
        (at("2027-01-26", 8), True),
        (at("2027-01-27", 13, 59), True),
        (at("2027-01-27", 14), False),
    ],
)
def test_the_reminder_comes_before_the_decision(site, now, due):
    upcoming.set_reminders(False, False, True)
    assert bool(upcoming.messages([], now)) == due


def test_a_reminder_goes_out_once(site, monkeypatch):
    out = []
    monkeypatch.setattr(alerts, "channels", lambda: {"Telegram": lambda subject, _: out.append(subject)})
    upcoming.set_reminders(False, False, True)
    for _ in range(2):
        alerts._send(upcoming.messages([], at("2027-01-26", 9)))
    assert out == ["MMI: Fed decision on Jan 27"]
