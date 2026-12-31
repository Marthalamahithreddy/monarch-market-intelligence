import io
import json
import sqlite3
import sys
import zipfile
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import (
    alerts,
    arrange,
    backup,
    config,
    journal,
    monthly,
    newreports,
    notices,
    portfolio,
    practice,
    pricealerts,
    rivals,
    screens,
    upcoming,
    watchlist,
)
from app.main import app

client = TestClient(app)
BUY = {"symbol": "KO", "day": date(2024, 1, 2), "side": "buy", "shares": 10, "price": 60, "fee": 0}


def test_no_test_can_reach_the_real_data():
    for path in (*backup._files().values(), backup.FOLDER):
        assert config.DATA not in path.parents


@pytest.fixture(autouse=True)
def own_data(tmp_path, monkeypatch):
    for module, name in (
        (portfolio, "portfolio"),
        (practice, "practice"),
        (watchlist, "watchlist"),
        (screens, "screens"),
    ):
        monkeypatch.setattr(module, "DB", tmp_path / f"{name}.db")
    monkeypatch.setattr(portfolio, "check_sales", lambda *_: None)  # it asks Yahoo for splits


def buy(symbol="KO", shares=10):
    portfolio.add([portfolio.tidy(BUY | {"symbol": symbol, "shares": shares})])


def names():
    return [c["name"] for c in backup.copies()]


def test_nothing_is_copied_before_there_is_anything_to_lose():
    backup.daily()
    backup.before("a test")
    assert backup.copies() == []


def test_deleting_every_trade_can_be_undone():
    buy("KO")
    buy("PEP")
    before = portfolio.saved()
    assert client.delete("/api/portfolio").status_code == 204 and portfolio.saved() == []
    [copy] = client.get("/api/backups").json()["copies"]
    assert copy["why"] == "Before deleting every trade" and copy["counts"]["trades"] == 2
    assert client.post(f"/api/backups/{copy['name']}/restore").json()["counts"]["trades"] == 2
    assert portfolio.saved() == before


def test_a_restore_puts_back_every_kind_of_data_and_can_be_undone():
    buy()
    with closing(journal._connect()) as con, con:
        con.execute("INSERT INTO notes VALUES ('KO', 'People drink it', '2024-01-02')")
    with closing(practice._connect()) as con, con:
        con.execute("INSERT INTO account VALUES (1, 5000, '2024-01-02T10:00:00-05:00', 400)")
    with closing(watchlist._connect()) as con, con:
        con.execute("INSERT INTO stocks VALUES ('AAPL')")
    screens.save("Cheap", {}, [])
    arrange.save(["debt", "price"], ["price"])
    name = backup.make("manual", "Made by you")
    arrange.save([], [])
    portfolio.delete_all()
    buy("MSFT", 3)
    watchlist.remove("AAPL")
    practice.DB.unlink()
    backup.restore(backup.content(name))
    assert portfolio.symbols() == ["KO"] and watchlist.saved()[0] == ["AAPL"] and practice.account()["cash"] == 5000
    assert arrange.saved() == {"sections": ["debt", "price"], "away": ["price"]}
    with closing(journal._connect()) as con:
        assert con.execute("SELECT text FROM notes").fetchall() == [("People drink it",)]
    with closing(screens._connect()) as con:
        assert con.execute("SELECT COUNT(*) FROM screens").fetchone()[0] == 1
    undo = next(c for c in backup.copies() if c["why"] == "Before restoring a backup")
    backup.restore(backup.content(undo["name"]))
    assert portfolio.symbols() == ["MSFT"] and practice.account() is None


def test_an_alert_already_sent_is_not_sent_again_after_a_restore():
    buy()
    name = backup.make("manual", "Made by you")
    with closing(alerts._connect()) as con, con:
        con.execute("INSERT INTO sent VALUES ('Telegram', 'KO-fell', '2024-01-03')")
    backup.restore(backup.content(name))
    assert backup._sent() == [("Telegram", "KO-fell", "2024-01-03")]


def test_one_daily_copy_a_day_and_none_twice_before_the_same_change():
    buy()
    backup.daily()
    backup.daily()
    backup.before("a test")
    assert len(names()) == 1
    buy("PEP")
    backup.before("a test")
    backup.before("a test")
    assert len(names()) == 2


def test_many_changes_never_push_out_the_daily_copies():
    buy()
    backup.daily()
    daily = names()[0]
    for n in range(backup.KEEP + 3):
        buy("PEP", n + 1)
        backup.before(f"change {n}")
    assert daily in names() and len(names()) == backup.KEEP + 1
    assert backup.copies()[0]["why"] == f"Before change {backup.KEEP + 2}"


def test_the_first_start_of_another_version_makes_a_copy(monkeypatch):
    buy()
    backup.make("daily", "Daily")
    backup.on_start()
    assert len(names()) == 1
    monkeypatch.setattr(backup, "version", lambda: "99.0.0")
    buy("PEP")
    backup.on_start()
    assert backup.copies()[0]["why"] == "Before updating MMI"
    backup.on_start()
    assert len(names()) == 2


def test_without_a_backup_nothing_is_deleted(tmp_path, monkeypatch):
    buy()
    (tmp_path / "blocked").write_text("a file, not a folder")
    monkeypatch.setattr(backup, "FOLDER", tmp_path / "blocked" / "backups")
    answer = client.delete("/api/portfolio")
    assert answer.status_code == 507 and "nothing was changed" in answer.json()["detail"]
    assert portfolio.symbols() == ["KO"]


def test_a_copy_holds_no_contact_or_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONTACT", tmp_path / "contact.txt")
    config.save_contact("Zoe", "zoe@site.org")
    buy()
    with zipfile.ZipFile(io.BytesIO(backup.content(backup.make("manual", "Made by you")))) as z:
        assert set(z.namelist()) == {"about.json", *backup.TABLES}
        assert all(b"zoe" not in z.read(n) for n in z.namelist())


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps a user's folder private by itself")
def test_other_accounts_on_the_computer_cannot_read_the_files(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir(mode=0o755)
    for name in ("portfolio.db", "contact.txt", ".env"):
        (data / name).touch()
        (data / name).chmod(0o644)
    monkeypatch.delenv("MMI_DATA", raising=False)
    monkeypatch.setattr(config, "DATA", data)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    config.keep_private()
    assert data.stat().st_mode & 0o777 == 0o700
    assert all((data / n).stat().st_mode & 0o777 == 0o600 for n in ("portfolio.db", "contact.txt", ".env"))
    buy()
    name = backup.make("manual", "Made by you")
    assert (backup.FOLDER / name).stat().st_mode & 0o077 == 0 and backup.FOLDER.stat().st_mode & 0o077 == 0
    backup.restore(backup.content(name))
    assert portfolio.DB.stat().st_mode & 0o077 == 0


def changed(data: bytes, **files) -> bytes:
    """The same copy with some files replaced, or left out when None."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        for n in old.namelist():
            content = files.get(n.split(".")[0], old.read(n))
            if content is not None:
                new.writestr(n, content)
    return out.getvalue()


def database(sql: str) -> bytes:
    with closing(sqlite3.connect(":memory:")) as con:
        con.executescript(sql)
        return con.serialize()


@pytest.mark.parametrize(
    "bad",
    [
        lambda d: b"",
        lambda d: b"not a zip",
        lambda d: d[: len(d) // 2],
        lambda d: changed(d, practice=None),
        lambda d: changed(d, portfolio=b"SQLite format 3\x00" + b"x" * 5000),
        lambda d: changed(d, portfolio=database("CREATE TABLE trades (id)")),
        lambda d: changed(d, portfolio=database("CREATE TABLE other (id)")),
        lambda d: changed(
            d,
            screens=database(
                "CREATE TABLE screens (id, name, filters, matches, entered, departed, changed_at);"
                "CREATE TRIGGER t AFTER INSERT ON screens BEGIN DELETE FROM screens; END"
            ),
        ),
    ],
)
def test_a_wrong_or_damaged_file_changes_nothing(bad):
    buy()
    data = bad(backup.content(backup.make("manual", "Made by you")))
    buy("PEP")
    for save in ("false", "true"):
        answer = client.put(f"/api/backups/file?save={save}", content=data)
        assert answer.status_code == 422 and "Nothing was changed" in answer.json()["detail"]
    assert portfolio.symbols() == ["KO", "PEP"] and len(names()) == 1


def test_a_file_from_elsewhere_is_shown_before_it_is_used():
    buy()
    data = backup.content(backup.make("manual", "Made by you"))
    portfolio.delete_all()
    assert client.put("/api/backups/file", content=data).json()["counts"]["trades"] == 1
    assert portfolio.saved() == []
    assert client.put("/api/backups/file?save=true", content=data).status_code == 200
    assert portfolio.symbols() == ["KO"]


def test_a_restore_that_fails_halfway_leaves_everything_as_it_was(monkeypatch):
    buy()
    name = backup.make("manual", "Made by you")
    buy("PEP")
    write, calls = backup._write, []

    def breaks_once(files):
        calls.append(1)
        if len(calls) == 1:
            write(files)
            raise sqlite3.OperationalError("disk I/O error")
        write(files)

    monkeypatch.setattr(backup, "_write", breaks_once)
    assert client.post(f"/api/backups/{name}/restore").status_code == 507
    assert portfolio.symbols() == ["KO", "PEP"]


@pytest.mark.parametrize("name", ["portfolio.db", "..%2Fportfolio.db", "mmi-backup-2024-01-01-000000000-daily.zip"])
def test_only_copies_can_be_read_by_name(name):
    buy()
    assert client.get(f"/api/backups/{name}").status_code == 404
    assert client.post(f"/api/backups/{name}/restore").status_code in (404, 405)


def test_another_website_cannot_change_anything():
    buy()
    for site in ("cross-site", "same-site"):
        assert client.delete("/api/portfolio", headers={"Sec-Fetch-Site": site}).status_code == 403
        assert client.post("/api/backups", headers={"Sec-Fetch-Site": site}).status_code == 403
    assert portfolio.symbols() == ["KO"] and names() == []
    assert client.post("/api/backups", headers={"Sec-Fetch-Site": "same-origin"}).json()["name"] in names()


def test_the_list_of_tables_matches_what_the_app_writes():
    """A table added later must be added to the backup too."""
    for connect in (portfolio.connect, journal._connect, practice._connect, watchlist._connect, alerts._connect):
        connect().close()
    for connect in (
        upcoming._connect,
        screens._connect,
        pricealerts._connect,
        notices._connect,
        monthly._connect,
        newreports._connect,
        arrange._connect,
        rivals._connect,
    ):
        connect().close()
    with closing(sqlite3.connect(":memory:")) as shape:
        shape.executescript(backup.SHAPE)
        for name, path in backup._files().items():
            with closing(sqlite3.connect(path)) as con:
                made = {n for (n,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                assert made == backup.TABLES[name]
                for table in made:
                    columns = lambda c, t=table: [r[1] for r in c.execute(f"PRAGMA table_info({t})")]  # noqa: E731
                    assert columns(con) == columns(shape)


def test_about_is_readable_json():
    buy()
    with zipfile.ZipFile(io.BytesIO(backup.content(backup.make("manual", "Made by you")))) as z:
        about = json.loads(z.read("about.json"))
    assert about["version"] == backup.version() and about["counts"]["trades"] == 1


def test_data_from_before_there_were_backups_is_copied_at_the_first_start():
    backup.on_start()
    assert backup.copies() == []  # a new user has nothing to copy
    buy()
    backup.on_start()
    (copy,) = backup.copies()
    assert copy["why"] == "Before updating MMI" and copy["counts"]["trades"] == 1
    backup.on_start()
    assert len(backup.copies()) == 1
