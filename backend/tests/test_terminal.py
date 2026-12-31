import builtins
import datetime as dt
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import doctor
import mmi
import shortcut
import versions
from app.main import app

client = TestClient(app)
posix = pytest.mark.skipif(sys.platform == "win32", reason="Windows gets a .cmd file, tried in GitHub's checks")


def holding(symbol="KO", **new):
    return {
        "symbol": symbol, "name": "The Coca-Cola Company", "shares": 1234.5, "price": 94.07, "change_pct": 0.51,
        "value": 116129.4, "gain": 54321.0, "gain_pct": 87.9, "weight": 100.0, "old": False,
    } | new  # fmt: skip


TODAY = {
    "day": "2026-12-24", "now": False, "change": -891.9, "pct": -0.92,
    "market": {"name": "an S&P 500 fund", "pct": 0.79}, "rows": [{"symbol": "KO", "change": -891.9, "pct": -0.92}],
}  # fmt: skip
PORTFOLIO = {
    "holdings": [holding()], "together": 116129.4, "today": TODAY,
    "total": {"gain": 54321.0, "since": "2018-02-01", "yearly": 22.0},
    "market": {"name": "an S&P 500 fund", "yearly": 14.7, "value": 1.0},
    "accounts": [
        {"id": 1, "name": "Main", "owner": ""}, {"id": 2, "name": "Roth", "owner": "Sam"},
    ],
}  # fmt: skip
COMPANY = {
    "symbol": "KO", "name": "The Coca-Cola Company", "exchange": "NYSE", "industry": "Beverages", "sector": None,
    "fund": False, "fee": None, "price": 94.07, "price_time": 1798135201, "change_pct": 0.51, "old": False,
    "market_cap": 405e9, "pe": 27.7, "loss": False, "low_52w": 60.0, "high_52w": 99.0, "error": None,
    "annual": [{"revenue": 47.9e9, "revenue_growth": 1.9, "net_margin": -2.0}],
}  # fmt: skip
UPCOMING = {
    "items": [{"symbol": "KO", "date": "2027-02-10", "confirmed": False}],
    "later": None,
    "fed": {"date": "2027-01-27"},
}
WATCHED = {"symbol": "KO", "name": "Coke", "price": 94.07, "change_pct": 0.51, "month_pct": -3.6, "market_cap": 4e11}
ALERT = {"at": "2026-12-24T13:07:42-05:00", "text": "In November, your investments gained $4,321.50.", "seen": False}
GOAL = {
    "name": "House", "amount": 200000.0, "until": "2032-06", "have": 97431.0, "monthly": 500.0, "standing": "behind",
    "rise": 3.0, "sums": [{"month": "2029-06", "amount": -20000.0, "name": "A car"}],
    "result": {"reached": 40.9, "poor": 110715.8, "middle": 185283.7},
}  # fmt: skip
RESULT = {"worth": 1379.0}
ANSWERS = {
    "portfolio": PORTFOLIO,
    "watchlist": {"stocks": [WATCHED]},
    "watchlist/upcoming": UPCOMING,
    "alerts": {"items": [ALERT], "prices": []},
    "company/KO": COMPANY,
    "company/KO/prices": [
        {"date": "2020-12-24", "close": 10.0},
        {"date": "2026-12-01", "close": 90.0},
        {"date": "2026-12-24", "close": 94.0},
    ],
    "company/KO/returns": {"market": "an S&P 500 fund", "rows": [{"label": "1 year", "stock": 37.5, "market": 8.4}]},
    "company/KO/upcoming": {"date": "2027-02-10", "confirmed": False},
    "compare": [COMPANY, COMPANY | {"symbol": "PEP"}],
    "compare/past": {
        "fund": "SPY", "market": "an S&P 500 fund",
        "periods": {"1y": {"since": "2025-12-24", "results": {"KO": RESULT, "SPY": RESULT}}},
    },
    "portfolio/goals/check": [GOAL],
    "practice": {"started": None},
    "practice/rules": {"rules": []},
    "search": [{"symbol": "KO", "name": "The Coca-Cola Company"}],
    "status": {"feeds": [], "sec": True},
    "newer": {"version": doctor.version(), "newer": None},
    "update": {"problem": None},
}  # fmt: skip


@pytest.fixture
def server(monkeypatch):
    """An MMI that writes down what it is asked."""
    asked = []

    class Answer(BaseHTTPRequestHandler):
        def do(self):
            path = self.path.removeprefix("/api/").split("?")[0]
            asked.append((self.command, self.path))
            body = json.dumps(ANSWERS.get(path, {"detail": "No company found."})).encode()
            self.send_response(200 if path in ANSWERS else 404)
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do

        def log_message(self, *_):
            pass

    made = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=made.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setenv("MMI_PORT", str(made.server_port))
    yield asked
    made.shutdown()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A user of their own, so that no test touches the real one's command or shell."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.delenv("ZDOTDIR", raising=False)
    monkeypatch.setattr(shortcut, "found", lambda: False)
    return tmp_path


COMMANDS = ["today", "portfolio", "stock KO", "compare KO PEP", "watchlist", "goals", "alerts", "practice"]
COMMANDS += ["search coca cola", "doctor"]


@pytest.mark.parametrize("line", COMMANDS)
def test_every_command_answers_and_only_reads(line, server, capsys, monkeypatch):
    monkeypatch.setattr(doctor.versions, "of", lambda folder: "9.9.9")  # the pages may not be built here
    assert mmi.run(line.split()) == 0
    said = capsys.readouterr().out
    assert said.strip() and "None" not in said and "\033" not in said
    assert server and {method for method, _ in server} == {"GET"}
    assert mmi.run([*line.split(), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)


def test_every_command_is_tried():
    assert {c.split()[0] for c in COMMANDS} == set(mmi.ANSWERS)


@pytest.mark.parametrize("line", ["portfolio", "today", "stock KO", "goals"])
def test_hidden_amounts_do_not_appear(line, server, capsys):
    own = ("116,129", "54,321", "1,234", "892", "97,431", "200,000", "110,716", "185,284", "$500", "4,321")
    mmi.run(line.split())
    said = capsys.readouterr().out
    assert any(x in said for x in own)
    mmi.run([*line.split(), "--hide"])
    said = capsys.readouterr().out
    assert mmi.DOTS in said and not any(x in said for x in own)
    with pytest.raises(SystemExit):  # the data itself holds every amount
        mmi.run([*line.split(), "--hide", "--json"])


def test_a_chart_starts_where_it_was_asked_to(server, capsys):
    mmi.run(["stock", "ko", "--time", "1y"])
    assert "since Dec 1, 2026" in capsys.readouterr().out
    mmi.run(["stock", "ko", "--time", "ALL"])
    assert "since Dec 24, 2020" in capsys.readouterr().out
    assert "/api/company/KO/prices?years=all" in [path for _, path in server]


def test_symbols_can_be_typed_as_other_apps_write_them():
    assert [mmi.symbol(s) for s in ("brk.b", "aapl", "BTC-USD", "GC=F")] == ["BRK-B", "AAPL", "BTC-USD", "GC=F"]


def test_opening_a_page_of_the_app(server, monkeypatch):
    opened = []
    monkeypatch.setattr(mmi.webbrowser, "open", opened.append)
    for words in (["open"], ["open", "Goals"], ["open", "brk.b"]):
        assert mmi.run(words) == 0
    assert [o.split("/", 3)[3:] for o in opened] == [[], ["portfolio?view=goals"], ["company/BRK-B"]]
    with pytest.raises(mmi.Problem, match="not a page"):
        mmi.run(["open", "../x"])


def test_a_name_instead_of_a_symbol_gets_a_hint(server):
    with pytest.raises(mmi.Problem, match=r"No company found\. Did you mean KO \(The Coca-Cola Company\)\?"):
        mmi.run(["stock", "COKE"])


def test_a_wrong_symbol_is_not_looked_up_everywhere(server):
    """Each source would count it as a failure of its own."""
    with pytest.raises(mmi.Problem):
        mmi.run(["stock", "COKE"])
    assert [path for _, path in server if "COKE" in path] == ["/api/company/COKE", "/api/search?q=COKE"]


def test_an_account_is_found_by_its_name_or_its_owner(server):
    asked = mmi.running()
    assert [mmi.scope(asked, n) for n in (None, "roth", "SAM")] == ["all", "2", "person:Sam"]
    with pytest.raises(mmi.Problem, match="You have: Main, Roth"):
        mmi.scope(asked, "Bob")


def test_without_mmi_it_says_how_to_start_it(monkeypatch):
    monkeypatch.setattr(mmi, "answers", lambda port: False)
    with pytest.raises(mmi.Problem, match="mmi start"):
        mmi.run(["portfolio"])


def test_the_app_gives_what_the_commands_read(monkeypatch, capsys):
    """The other tests use answers written down here. These come from the app itself."""

    def get(self, path, seconds=0, **query):
        return client.get(f"/api/{path}", params=query).raise_for_status().json()

    monkeypatch.setattr(mmi.Asked, "get", get)
    monkeypatch.setattr(mmi, "find", lambda: mmi.Asked(1))
    for name, words in (("portfolio", "empty"), ("goals", "no goals"), ("alerts", "No alerts"), ("practice", "no pr")):
        assert mmi.run([name]) == 0 and words in capsys.readouterr().out
    assert mmi.run(["doctor"]) in (0, 1) and "MMI is running" in capsys.readouterr().out


def test_nothing_from_elsewhere_can_steer_the_terminal():
    evil = {"name": ["\033[2J\033]0;x\007Evil\u202e\x9b1m\nInc\u2019s"]}
    assert mmi.clean(evil) == {"name": ["[2J]0;xEvil1m Inc\u2019s"]}


def test_numbers_read_as_in_the_app():
    assert [mmi.compact(v) for v in (5.023e12, 405e9, 47.9e9, -2.5e6, 950, None)] == [
        "$5.02T", "$405B", "$47.9B", "\u2212$2.50M", "$950", "-",
    ]  # fmt: skip
    assert mmi.change(-0.04) == ("0.0%", None) and mmi.change(-0.06) == ("\u22120.1%", mmi.FALL)
    assert mmi.percent(1191.6, plus=True) == "+1,191.6%"
    assert mmi.moment(1798135201) == "Dec 24, 1:00 PM New York time"


def test_a_table_fits_the_window_and_a_name_gives_way():
    page = mmi.Page(width=30)
    page.table(["", "", "Price"], [["KO", "The Coca-Cola Company of Atlanta", ("$94.07", mmi.RISE)]], left=2)
    assert max(map(len, page.lines)) <= 30 and page.lines[1].endswith("$94.07") and "\u2026" in page.lines[1]
    page = mmi.Page(width=20)
    page.table(["", "", "Price"], [["KO", "The Coca-Cola Company of Atlanta", "$94.07"]], left=2)
    assert page.lines[1] == "KO  $94.07"
    page = mmi.Page(width=30, color=True)
    page.table([""], [[("up", mmi.RISE)]])
    assert page.lines == [f"\033[{mmi.RISE}mup\033[0m"]


def test_the_chart_goes_from_the_lowest_to_the_highest():
    up = mmi.draw([1.0, 2.0, 3.0, 4.0], 10, 4)
    assert len(up) == 4 and all(len(line) == 10 for line in up)
    assert up[-1][0] != " " and up[0][-1] != " " and up[0][0] == " " and up[-1][-1] == " "
    flat = mmi.draw([5.0, 5.0], 10, 4)
    assert flat[:3] == [" " * 10] * 3 and " " not in flat[3]


# --- The doctor -------------------------------------------------------------------------------------


def states(found):
    return [f["state"] for f in found]


def test_the_doctor_finds_a_damaged_file(tmp_path):
    for name in ("portfolio.db", "practice.db"):
        with closing(sqlite3.connect(tmp_path / name)) as con, con:
            con.execute("CREATE TABLE t (x)")
            con.executemany("INSERT INTO t VALUES (?)", [("x" * 500,)] * 200)
    assert "bad" not in states(doctor.data(tmp_path))
    whole = (tmp_path / "practice.db").read_bytes()
    (tmp_path / "practice.db").write_bytes(whole[:4096] + b"\x99" * 8192 + whole[12288:])
    (bad,) = (f for f in doctor.data(tmp_path) if f["state"] == "bad")
    assert "practice.db, is damaged" in bad["says"] and "Restore a backup" in bad["says"]
    assert (tmp_path / "practice.db").stat().st_size == len(whole)


def test_the_doctor_knows_how_old_the_backup_is(tmp_path):
    today = dt.date(2026, 12, 27)
    assert "no backup yet" in doctor.backups(tmp_path, today)[0]["says"]
    (tmp_path / "backups").mkdir()
    (tmp_path / "backups" / "mmi-backup-2026-12-10-105941699-daily.zip").touch()
    assert states(doctor.backups(tmp_path, today)) == ["note"]
    (tmp_path / "backups" / "mmi-backup-2026-12-26-105941699-daily.zip").touch()
    assert doctor.backups(tmp_path, today) == [doctor.good("The last backup is from Dec 26, 2026")]


def test_the_doctor_reads_the_names_that_backups_have(tmp_path):
    from app import backup

    assert backup.NAME.fullmatch("mmi-backup-2026-12-26-105941699-daily.zip")
    assert set(doctor.NAMES) == set(backup.TABLES)


def test_the_doctor_never_opens_the_file_with_keys(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("TELEGRAM_BOT_TOKEN=secret")
    monkeypatch.setenv("MMI_DATA", str(tmp_path))
    opened, real = [], builtins.open
    monkeypatch.setattr(builtins, "open", lambda f, *a, **k: (opened.append(str(f)), real(f, *a, **k))[1])
    said = json.dumps(doctor.look(None))
    assert "secret" not in said and not any(f.endswith(".env") for f in opened)
    assert ".env" not in Path(doctor.__file__).read_text().split('"""')[2]


def test_the_doctor_tells_a_pause_from_a_source_that_never_worked():
    feeds = [{"name": n, "working": False, "ok_at": at, "error": "no answer"} for n, at in (("A", "x"), ("B", None))]
    said = {"status": {"feeds": feeds, "sec": False}, "update": {"problem": "Too little space."}}
    said["newer"] = {"version": "0.0.1", "newer": "9.9.9"}

    class Fake:
        url = "http://127.0.0.1:1"

        def get(self, path, seconds):
            return said[path]

    found = doctor.live(Fake())
    assert states(found) == ["good", "note", "bad", "note", "note", "note", "bad"]


# --- The command itself -----------------------------------------------------------------------------


@posix
def test_the_command_can_be_added_and_taken_away(home):
    (home / ".zshrc").write_bytes(b"alias x=y")
    assert client.get("/api/terminal").json()["installed"] is False
    said = client.post("/api/terminal").json()["said"]
    path = home / ".local/bin/mmi"
    assert str(path) in said and "added one line" in said and os.access(path, os.X_OK)
    assert (home / ".zshrc").read_text() == f"alias x=y\n{shortcut.LINE}\n"
    assert client.get("/api/terminal").json()["installed"] is True
    assert "added one line" not in shortcut.add()  # twice changes nothing more
    assert (home / ".zshrc").read_text().count(shortcut.LINE) == 1
    assert client.delete("/api/terminal").status_code == 200
    assert not path.exists() and (home / ".zshrc").read_text() == "alias x=y\n"
    assert "no mmi command" in shortcut.remove()


@posix
def test_another_program_called_mmi_is_left_alone(home):
    path = home / ".local/bin/mmi"
    path.parent.mkdir(parents=True)
    path.write_text("#!/bin/sh\necho mine\n")
    for method in ("POST", "DELETE"):
        answer = client.request(method, "/api/terminal")
        assert answer.status_code == 409 and "another program" in answer.json()["detail"]
    assert path.read_text() == "#!/bin/sh\necho mine\n" and not (home / ".zshrc").exists()


@posix
def test_a_shell_that_finds_it_is_not_changed(home, monkeypatch):
    monkeypatch.setattr(shortcut, "found", lambda: True)
    assert "added one line" not in shortcut.add() and not (home / ".zshrc").exists()


@posix
def test_the_command_runs_whatever_lies_in_the_folder(home):
    shortcut.add()
    here = home / "somewhere"
    here.mkdir()
    for name in ("json.py", "versions.py", "doctor.py"):
        (here / name).write_text("raise SystemExit('a trap')")
    done = subprocess.run([home / ".local/bin/mmi", "--version"], cwd=here, capture_output=True, text=True)
    assert done.stdout == f"MMI {doctor.version()}\n" and not done.stderr


@posix
def test_the_command_uses_the_newest_version(home, monkeypatch):
    """After an update, the downloaded copy keeps the command, and the new version answers."""
    backend = Path(shortcut.__file__).parent

    def copy(root, number):
        (root / "backend" / ".venv" / "bin").mkdir(parents=True)
        (root / "backend" / ".venv" / "bin" / "python").symlink_to(sys.executable)
        (root / "backend" / "pyproject.toml").write_text(f'[project]\nversion = "{number}"\n')
        (root / "frontend" / "dist").mkdir(parents=True)
        (root / "frontend" / "dist" / "index.html").touch()
        for name in ("launch.py", "versions.py"):
            shutil.copy(backend / name, root / "backend")

    first = home / "It's 100% MMI"
    copy(first, "2.1.0")  # from before there was a command
    copy(first / "versions" / "9.9.9", "9.9.9")
    for name in ("mmi.py", "shortcut.py", "doctor.py"):
        shutil.copy(backend / name, first / "versions" / "9.9.9" / "backend")
    monkeypatch.setattr(versions, "HOME", first)
    shortcut.add()
    run = [home / ".local/bin/mmi", "--version"]
    said = subprocess.run(run, capture_output=True, text=True)
    assert said.returncode == 1 and "no terminal command" in said.stderr
    (first / "versions" / "current.json").write_text('{"version": "9.9.9"}')
    assert subprocess.run(run, capture_output=True, text=True).stdout == "MMI 9.9.9\n"
    shutil.rmtree(first)
    said = subprocess.run(run, capture_output=True, text=True)
    assert said.returncode == 1 and "no longer in the folder" in said.stderr


def test_the_windows_file_is_one_that_windows_can_read(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(shortcut, "python", lambda: Path("C:/50% off/python.exe"))
    text = shortcut.text()
    assert shortcut.place().name == "mmi.cmd" and "50%% off" in text
    assert text.count("\r\n") == text.count("\n") == 7
    # "mmi uninstall" deletes this file, so Windows must have stopped reading it by then
    assert text.splitlines()[-2] == ":remove" and text.splitlines()[-1].startswith("(goto) 2>nul & ")
    assert all(line.endswith(("%* & exit /b", "%*")) for line in text.splitlines() if "runpy" in line)
    assert not set('"%!^&|<>\n') & set(shortcut.RUN)


def test_the_download_has_every_file_the_command_needs():
    packed = (versions.HOME / ".github" / "make-download.sh").read_text()
    assert all(f"backend/{name}" in packed for name in ("mmi.py", "shortcut.py", "doctor.py", "versions.py"))
