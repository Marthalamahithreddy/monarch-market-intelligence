"""Replay the past: nothing hidden may reach the page, and no choice may use a later price."""

from contextlib import closing
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import financials, main, many, market, past, practice, replay

client = TestClient(main.app)
DAYS = pd.bdate_range("2005-01-03", "2012-12-31")


def made(seed, days=DAYS):
    rng = np.random.default_rng(seed)
    close = 37 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, len(days))))
    return pd.DataFrame({"Open": close * np.exp(rng.normal(0, 0.01, len(days))), "Close": close}, days)


@pytest.fixture
def world(monkeypatch):
    prices = {"ACME": made(1), "SPY": made(2)}
    monkeypatch.setattr(many, "prices", lambda s, adjusted: prices[s])
    members = pd.DataFrame({"symbol": ["ACME"], "name": ["Acme Rockets"], "sector": ["Industrials"]})
    monkeypatch.setattr(market, "members", lambda: members)
    months = pd.period_range("2004-01", "2013-06", freq="M").astype(str)
    monkeypatch.setattr(past, "returns", lambda: {m: [1.0, 0.3] for m in months})
    return prices


def walk(bars, start, choices, rate):
    """The same round with a plain walk through the calendar."""
    cash, shares, held, out = 10_000.0, 0.0, 0, [10_000.0]
    fridays = [d for d in pd.date_range(start, periods=len(choices) * 7 + 1) if d.weekday() == 4]
    for k, choice in enumerate(choices):
        for day in pd.date_range(fridays[k] + pd.Timedelta(days=1), fridays[k + 1]):
            cash *= 1.003 ** (1 / day.days_in_month) if rate else 1
            if day.weekday() == 0 and choice != held:
                price = bars["Open"][day]
                target = (cash + shares * price) * choice / 100
                if target > shares * price:
                    spend = min(cash, target - shares * price)
                    shares += spend / price / 1.0005
                    cash -= spend
                else:
                    sold = shares - target / price
                    shares -= sold
                    cash += sold * price * 0.9995
                held = choice
        out.append(cash + shares * bars["Close"][fridays[k + 1]])
    return out


@pytest.mark.parametrize("seed", range(6))
def test_a_round_matches_a_separate_walk(world, seed):
    rng = np.random.default_rng(seed)
    choices = [int(c) for c in rng.choice([0, 50, 100], 52)]
    of = replay.stretch("ACME", date(2008, 2, 29))
    lines = replay._lines(of, choices)
    assert lines["yours"] == pytest.approx(walk(world["ACME"], "2008-02-29", choices, True))
    assert lines["held"] == pytest.approx(walk(world["ACME"], "2008-02-29", [100] * 52, True))
    assert lines["fund"] == pytest.approx(walk(world["SPY"], "2008-02-29", [100] * 52, True))
    assert len(lines["trades"]) == sum(a != b for a, b in zip([0, *choices], choices, strict=False))


def test_later_prices_change_nothing_that_was_played(world):
    choices = [100, 50, 50, 0, 100]
    before = replay._lines(replay.stretch("ACME", date(2008, 2, 29)), choices)
    late = world["ACME"].index > "2008-04-04"
    world["ACME"].loc[late] *= 3
    assert replay._lines(replay.stretch("ACME", date(2008, 2, 29)), choices) == before


KEYS = """round score id week weeks before sector prices parts worth trades interest reveal side
pe loss growth margin""".split()


def strings(thing) -> list[str]:
    """Every word in an answer, names of fields included. A date can only be one of these, never a number."""
    if isinstance(thing, dict):
        return [*thing, *(w for v in thing.values() for w in strings(v))]
    if isinstance(thing, list):
        return [w for v in thing for w in strings(v)]
    return [thing] if isinstance(thing, str) else []


def test_the_page_is_told_nothing_hidden_until_the_end(world, monkeypatch):
    monkeypatch.setattr(
        financials,
        "financials",
        lambda s: {
            "source": "sec",
            "earlier": [],
            "annual": [
                {"filed": "2004-03-01", "revenue_growth": 7.5, "net_margin": 12.0, "net_income": 5},
                {"filed": "2031-03-01", "revenue_growth": 99.0, "net_margin": 99.0, "net_income": -5},
            ],
            "valuation": [{"date": "2005-01-07", "pe": 14.0}, {"date": "2031-03-07", "pe": 99.0}],
        },
    )
    got = client.post("/api/practice/replay").json()
    now = got["round"]
    with closing(practice._connect()) as con:
        symbol, start = con.execute("SELECT symbol, start FROM replays").fetchone()
    while now["reveal"] is None:
        said = client.get("/api/practice/replay/business").json()
        words = strings(got) + strings(said)
        assert set(words) <= {"Industrials", "buy", *KEYS}
        assert (said["growth"], said["margin"], said["pe"]) == (7.5, 12.0, 14.0)
        assert len(now["prices"]) == replay.BEFORE + now["week"] + 1
        assert now["prices"][replay.BEFORE] == 100
        got = client.post(
            "/api/practice/replay/weeks", json={"round": now["id"], "week": now["week"], "part": 100, "weeks": 4}
        ).json()
        now = got["round"]
    end = now["reveal"]
    assert (end["symbol"], end["name"], end["start"]) == ("ACME", "Acme Rockets", start)
    assert len(end["dates"]) == len(now["prices"]) == replay.BEFORE + replay.WEEKS + 1
    assert now["worth"] == pytest.approx(end["held"])
    score = got["score"]
    assert (score["played"], score["beat_held"]) == (1, 0)
    assert score["yours"] == pytest.approx(score["held"]) == pytest.approx((end["held"][-1] / 10_000 - 1) * 100)


def test_what_the_reports_said_comes_from_reports_that_were_out(world, monkeypatch):
    rows = [
        {"filed": f"{y}-02-20", "revenue_growth": float(y), "net_margin": 1.0, "net_income": 1}
        for y in range(2006, 2013)
    ]
    data = {"source": "sec", "earlier": rows[:3], "annual": rows[3:], "valuation": []}
    monkeypatch.setattr(financials, "financials", lambda s: data)
    with closing(practice._connect()) as con, con:
        con.execute("INSERT INTO replays (symbol, start, choices) VALUES ('ACME', '2009-02-13', '[]')")
    assert replay.business()["growth"] == 2008.0
    replay.play(1, 0, 0, 1)
    assert replay.business()["growth"] == 2009.0


def test_a_second_press_changes_nothing(world):
    now = client.post("/api/practice/replay").json()["round"]
    body = {"round": now["id"], "week": 0, "part": 50, "weeks": 1}
    first = client.post("/api/practice/replay/weeks", json=body).json()
    assert client.post("/api/practice/replay/weeks", json=body).json() == first
    assert first["round"]["week"] == 1
    old = {"round": now["id"] + 5, "week": 1, "part": 50, "weeks": 1}
    assert client.post("/api/practice/replay/weeks", json=old).json() == first


def test_an_unfinished_round_is_dropped_and_does_not_count(world):
    first = client.post("/api/practice/replay").json()["round"]["id"]
    second = client.post("/api/practice/replay").json()
    assert second["round"]["id"] > first and second["score"] is None
    with closing(practice._connect()) as con:
        assert con.execute("SELECT COUNT(*) FROM replays").fetchone()[0] == 1


def test_a_round_leaves_room_before_and_after(world):
    weeks = replay.possible(world["ACME"], world["ACME"].index[0])
    ends = replay.week_ends(world["ACME"].index)
    for day in (weeks[0], weeks[-1]):
        of = replay.stretch("ACME", day.date())
        assert of.zero >= replay.BEFORE and of.zero + replay.WEEKS < len(ends)
    assert replay.possible(world["ACME"], pd.Timestamp("2010-01-01"))[0] >= pd.Timestamp("2010-01-01")
    assert replay.possible(world["ACME"].iloc[:700], DAYS[0]) == []


def test_nothing_to_play_with_says_so(world):
    assert client.get("/api/practice/replay").json() == {"round": None, "score": None}
    body = {"round": 1, "week": 0, "part": 0}
    assert client.post("/api/practice/replay/weeks", json=body).status_code == 404
    assert client.get("/api/practice/replay/business").status_code == 404
    assert client.post("/api/practice/replay/weeks", json=body | {"part": 70}).status_code == 422


def test_closing_the_practice_account_keeps_the_rounds(world):
    client.post("/api/practice/replay")
    practice.close()
    assert client.get("/api/practice/replay").json()["round"]
