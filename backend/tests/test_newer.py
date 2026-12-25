from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import backup, newer
from app.main import app

client = TestClient(app)
NOW = datetime(2027, 1, 5, 9, tzinfo=UTC)


@pytest.fixture
def github(monkeypatch):
    """GitHub's answer, and what it was asked."""
    state = SimpleNamespace(version="1.10.0", asked=[])

    def head(url, **options):
        state.asked.append((url, options))
        return SimpleNamespace(
            status_code=302, headers={"Location": f"https://github.com/x/releases/tag/v{state.version}"}
        )

    monkeypatch.setattr(newer.requests, "head", head)
    monkeypatch.setattr(backup, "version", lambda: "1.9.0")
    return state


def test_a_newer_version_is_told_once_it_is_out(github):
    assert newer.view()["newer"] is None and newer.view()["ask"]
    newer.check(NOW)
    assert newer.view() == {"version": "1.9.0", "ask": True, "newer": "1.10.0"}
    (url, options) = github.asked[0]
    assert url == newer.LATEST and options["headers"] == {"User-Agent": "MMI"} and "data" not in options


@pytest.mark.parametrize("latest", ["1.9.0", "1.8.9", "0.99.0"])
def test_the_same_or_an_older_version_is_not_news(github, latest):
    github.version = latest
    newer.check(NOW)
    assert newer.view()["newer"] is None


def test_it_asks_once_a_day(github):
    for hours in (0, 1, 19, 24, 25):
        newer.check(NOW + timedelta(hours=hours))
    assert len(github.asked) == 2
    newer.check(NOW)  # the clock was set back
    assert len(github.asked) == 3


def test_switched_off_it_asks_nobody_and_says_nothing(github):
    newer.check(NOW)
    assert client.put("/api/newer", json={"ask": False}).status_code == 204
    assert client.get("/api/newer").json()["newer"] is None
    newer.check(NOW + timedelta(days=9))
    assert len(github.asked) == 1


def test_a_strange_answer_changes_nothing(github):
    newer.check(NOW)
    github.version = "2.0.0-beta"
    with pytest.raises(ValueError, match="no version"):
        newer.check(NOW + timedelta(days=2))
    assert newer.view()["newer"] == "1.10.0"
