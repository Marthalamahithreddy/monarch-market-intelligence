import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import launch
from app import cache, config, market, portfolio, practice, pricealerts, rules, watchlist
from app.main import app

client = TestClient(app)


@pytest.fixture
def contact(tmp_path, monkeypatch):
    monkeypatch.delenv("SEC_IDENTITY", raising=False)
    monkeypatch.setattr(config, "CONTACT", tmp_path / "contact.txt")
    return tmp_path / "contact.txt"


def test_a_contact_typed_into_the_app_is_used_and_never_sent_back(contact):
    assert client.get("/api/status").json()["contact"] is None and config.sec_identity() is None
    assert client.put("/api/contact", json={"name": " Zoë  Núñez\n", "email": "zoe@site.org "}).status_code == 204
    assert config.sec_identity() == "Zoe Nunez zoe@site.org"
    assert contact.stat().st_mode & 0o077 == 0 or launch.sys.platform == "win32"
    said = client.get("/api/status").json()
    assert said["contact"] == "app" and said["sec"] is True and "zoe" not in str(said)


@pytest.mark.parametrize(
    "name, email",
    [("A", "nobody"), ("A", "a@example.com"), ("A", "a@b.co\r\nX: y"), ("", "a@b.co"), ("A", "a b@c.co"), ("A", "")],
)
def test_a_contact_that_cannot_be_real_is_refused(contact, name, email):
    assert client.put("/api/contact", json={"name": name, "email": email}).status_code == 422
    assert not contact.exists()


def test_a_name_in_another_alphabet_still_works(contact):
    config.save_contact("李雷", "li@site.cn")
    assert config.sec_identity() == "li@site.cn"


def test_the_env_file_comes_first(contact, monkeypatch):
    config.save_contact("A", "a@b.co")
    monkeypatch.setenv("SEC_IDENTITY", "Me me@site.org")
    assert config.sec_identity() == "Me me@site.org" and config.contact_from() == "env"


def test_answers_from_before_the_contact_are_forgotten(contact):
    calls = []

    @cache.ttl_cache(60)
    def answer():
        calls.append(1)

    answer(), answer()
    client.put("/api/contact", json={"name": "A", "email": "a@b.co"})
    answer()
    assert len(calls) == 2


def test_trades_are_kept_outside_a_downloaded_copy(tmp_path):
    home = Path("/home/me")
    assert config.data_folder(tmp_path, home, "darwin", {}) == home / "Library/Application Support/MMI"
    assert config.data_folder(tmp_path, home, "win32", {"LOCALAPPDATA": "/local"}) == Path("/local/MMI")
    assert config.data_folder(tmp_path, home, "linux", {}) == home / ".local/share/mmi"
    assert config.data_folder(tmp_path, home, "linux", {"MMI_DATA": "/x"}) == Path("/x")
    (tmp_path / "data").mkdir()
    assert config.data_folder(tmp_path, home, "darwin", {}) == tmp_path / "data"


def test_a_copy_made_with_git_keeps_its_trades_beside_the_code(tmp_path):
    (tmp_path / ".git").mkdir()
    assert config.data_folder(tmp_path, Path("/home/me"), "darwin", {}) == tmp_path / "data"


def test_another_program_on_the_port_is_not_taken_for_mmi(monkeypatch):
    for answer in (None, b"<html>", b"[]", b"5", b'{"sec": 1}'):
        monkeypatch.setattr(launch, "get", lambda _, a=answer: a)
        assert launch.is_mmi(8000) is False
    monkeypatch.setattr(launch, "get", lambda _: b'{"sec": true, "feeds": []}')
    assert launch.is_mmi(8000) is True


@pytest.fixture
def tried(monkeypatch):
    """A version in its trial: with something in every part, and an internet that never answers."""
    then = "2026-12-01T10:00:00-05:00"
    with closing(pricealerts._connect()) as con, con:
        row = ("KO", 60, 0, then, then)
        con.execute("INSERT INTO price_alerts (symbol, price, rises, made, checked) VALUES (?, ?, ?, ?, ?)", row)
    with closing(practice._connect()) as con, con:
        row = ("KO", "trend", 1000, 0, 50, 2, then, 600)
        names = "symbol, strategy, amount, monthly, setting, stop, started, fund_price"
        con.execute(f"INSERT INTO rules ({names}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
    asked = []

    def silent(*args, **_):
        asked.append(args)
        raise AssertionError("the trial asked the internet")

    for name in ("live", "daily"):
        monkeypatch.setattr(market, name, silent)
    monkeypatch.setattr(watchlist, "latest_quote", silent)

    def get(url, seconds=3):
        if not url.count("/api/"):
            return b'<div id="root">'
        answer = client.get(url.removeprefix("http://127.0.0.1:8000"))
        return answer.content if answer.status_code == 200 else None

    monkeypatch.setattr(launch, "get", get)
    return asked


def test_the_trial_of_an_update_never_waits_for_the_internet(tried):
    """With a price alert, it asked Yahoo and gave up after 3 seconds, so v2.0.0 would have refused v2.1.0."""
    assert len(pricealerts.waiting()) == len(rules.saved()) == 1
    assert launch.fault("http://127.0.0.1:8000") is None
    assert tried == []


def test_the_trial_says_what_does_not_work(tried, monkeypatch):
    get = launch.get
    monkeypatch.setattr(launch, "get", lambda url, _=3: None if "reminders" in url else get(url))
    assert launch.fault("http://127.0.0.1:8000") == "no answer from reminders"
    monkeypatch.setattr(launch, "get", get)
    with closing(sqlite3.connect(portfolio.DB)) as con:
        con.execute("DROP TABLE IF EXISTS notes")
        con.execute("CREATE TABLE notes (something)")
    assert "saved data could not be read" in launch.fault("http://127.0.0.1:8000")


def test_a_busy_port_is_skipped(monkeypatch):
    first = launch.free_port()
    first.listen()
    second = launch.free_port()
    assert second.getsockname()[1] > first.getsockname()[1]
    first.close(), second.close()
