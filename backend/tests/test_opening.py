"""MMI without a window: its icon, starting in the background, stopping, and what it writes down meanwhile.

The whole of it is tried on real computers by .github/try-update.py.
"""

import logging
import os
import plistlib
import re
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

import background
import icon
import launch
import mmi
import versions
from app import config, space, stopping, update
from app.config import ROOT
from app.main import app

client = TestClient(app)
posix = pytest.mark.skipif(sys.platform == "win32", reason="Windows makes a shortcut, tried in GitHub's checks")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A user of their own, with a downloaded copy in a folder that is hard to quote."""
    user, root = tmp_path / "user", tmp_path / 'it\'s "50%" $HOME of `mine`'
    user.mkdir()
    (root / "backend").mkdir(parents=True)
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(user))
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "UV", "MMI_DATA"):
        monkeypatch.delenv(name, raising=False)
    move_to(root, monkeypatch)
    return user


def move_to(root, monkeypatch):
    monkeypatch.setattr(versions, "HOME", root)
    monkeypatch.setattr(versions, "FOLDER", root / "versions")
    monkeypatch.setattr(versions, "CURRENT", root / "versions" / "current.json")


@pytest.fixture(params=["darwin", "linux"])
def system(request, monkeypatch):
    monkeypatch.setattr(sys, "platform", request.param)
    return request.param


@posix
def test_the_icon_and_the_start_at_sign_in_come_and_go(home, system):
    def files():
        return [p for p in home.rglob("*") if not p.is_dir()]

    assert client.get("/api/opening").json() == {
        "icon": False, "sign_in": False, "path": str(icon.place()), "can_stop": False,
        "installed": False, "data": str(config.DATA),
    }  # fmt: skip
    said = client.put("/api/opening", json={"icon": True}).json()["said"]
    assert said.startswith("Done. MMI is now") and icon.installed() and not icon.signs_in()
    client.put("/api/opening", json={"sign_in": True})
    assert icon.installed() and icon.signs_in()
    client.put("/api/opening", json={"sign_in": False})
    assert icon.installed() and not icon.signs_in()
    client.put("/api/opening", json={"sign_in": True})
    client.put("/api/opening", json={"icon": False})
    assert files() == [] and versions.state()["icon"] is False
    assert client.put("/api/opening", json={}).json() == {"said": None} and files() == []


@posix
def test_starting_at_sign_in_brings_the_icon_along(home, system):
    assert "when you sign in" in client.put("/api/opening", json={"sign_in": True}).json()["said"]
    assert icon.view() == {"icon": True, "sign_in": True, "path": str(icon.place())}


@posix
def test_what_someone_else_made_is_left_alone(home, system):
    place = icon.place()
    other = place / "Contents" / "Info.plist" if place.suffix == ".app" else place
    other.parent.mkdir(parents=True)
    other.write_bytes(plistlib.dumps({"CFBundleIdentifier": "org.other.mmi"}))
    before = other.read_bytes()
    for wanted in ({"icon": True}, {"sign_in": True}, {"icon": False}):
        answer = client.put("/api/opening", json=wanted)
        assert answer.status_code == 409 and "another" in answer.json()["detail"]
    with pytest.raises(icon.Cannot):
        icon.remove()
    assert other.read_bytes() == before and not icon.sign_in_place().exists()


@posix
def test_the_first_start_makes_the_icon_unless_the_user_took_it_away(home, system):
    assert "now" in icon.on_first_start() and icon.installed()
    assert icon.on_first_start() is None
    icon.remove()
    assert icon.on_first_start() is None and not icon.installed()


@posix
def test_a_copy_made_with_git_makes_no_icon_by_itself(home, system):
    (versions.HOME / ".git").mkdir()
    assert icon.on_first_start() is None and not icon.installed()


@posix
def test_a_new_download_takes_over_the_icon(home, system, tmp_path, monkeypatch):
    icon.set_sign_in(True)
    (tmp_path / "again" / "backend").mkdir(parents=True)
    move_to(tmp_path / "again", monkeypatch)
    assert icon.view()["icon"] is False
    assert icon.on_first_start() and icon.installed() and icon.signs_in()


def run_icon(system: str, *options: str) -> subprocess.CompletedProcess:
    """As the computer does it."""
    if system == "darwin":
        command = [str(icon.place() / "Contents" / "MacOS" / "MMI")]
    else:
        line = re.search(r"^Exec=(.*)$", icon.place().read_text(), re.M)[1]
        command = ["sh", "-c", line.replace("\\\\", "\\").replace("%%", "%") + ' "$@"', "sh"]
    return subprocess.run([*command, *options], capture_output=True, text=True, timeout=30)


@posix
def test_the_icon_starts_the_version_in_use_from_a_folder_with_any_name(home, system):
    fake = 'import os, sys\nprint("{}", os.environ.get("MMI_HOME"), sys.argv[1:], __name__)\n'
    source = (ROOT / "backend" / "versions.py").read_text()
    (versions.HOME / "backend" / "versions.py").write_text(source)
    (versions.HOME / "backend" / "background.py").write_text(fake.format("first"))
    icon.add()
    done = run_icon(system, "--quiet")
    assert done.stdout == f"first {versions.HOME} ['--quiet'] __main__\n", done.stderr
    # An update, then a return to a copy from before there was an icon
    new = versions.FOLDER / "3.0.0"
    for root, number in ((versions.HOME, "2.0.0"), (new, "3.0.0")):
        for name in ("backend/launch.py", "backend/pyproject.toml", "frontend/dist/index.html"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(f'[project]\nversion = "{number}"\n' if "toml" in name else "")
    versions.python(new).parent.mkdir(parents=True)
    versions.python(new).touch()
    (new / "backend" / "background.py").write_text(fake.format("new"))
    versions.save(version="3.0.0")
    assert run_icon(system).stdout == f"new {versions.HOME} [] __main__\n"
    versions.save(version=None)
    (versions.HOME / "backend" / "background.py").unlink()
    (versions.HOME / "backend" / "launch.py").write_text(fake.format("old"))
    assert run_icon(system, "--quiet").stdout == "old None [] __main__\n"


@pytest.mark.skipif(sys.platform != "darwin", reason="a Mac's own tool")
def test_a_mac_accepts_the_files(home):
    icon.set_sign_in(True)
    for path in (icon.place() / "Contents" / "Info.plist", icon.sign_in_place()):
        assert subprocess.run(["plutil", "-lint", str(path)], capture_output=True).returncode == 0
    script = icon.place() / "Contents" / "MacOS" / "MMI"
    assert subprocess.run(["sh", "-n", str(script)]).returncode == 0 and os.access(script, os.X_OK)


@pytest.mark.skipif(sys.platform != "darwin", reason="a Mac's own script")
def test_an_icon_that_cannot_work_says_why(home, tmp_path):
    """Without a window it says nothing, because a message at every sign-in would only annoy."""
    icon.add()
    (tmp_path / "osascript").write_text('#!/bin/sh\necho "$2" >&2\n')
    (tmp_path / "osascript").chmod(0o755)
    env = os.environ | {"PATH": f"{tmp_path}:/usr/bin:/bin"}

    def said(*options):
        command = [str(icon.place() / "Contents" / "MacOS" / "MMI"), *options]
        done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
        assert done.returncode == 1 and not done.stdout
        return done.stderr

    icon.opener().chmod(0)
    assert icon.DENIED in said() and said("--quiet") == ""
    icon.opener().unlink()
    assert icon.GONE in said() and said("--quiet") == ""


def test_the_icon_remembers_where_uv_is_for_updates(home, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    uv = tmp_path / "uv"
    uv.touch()
    monkeypatch.setenv("UV", str(uv))
    icon.add()
    monkeypatch.delenv("UV")
    monkeypatch.setattr(update.shutil, "which", lambda _: None)
    assert update._uv() == str(uv)
    uv.unlink()
    assert update._uv() is None


# --- Stopping -----------------------------------------------------------------------------------------


def test_stop_is_only_for_an_mmi_that_can_start_again(monkeypatch):
    done = []
    monkeypatch.setattr(stopping, "MOMENT", 0)
    monkeypatch.setattr(stopping.threading, "Timer", lambda _, what: type("Now", (), {"start": staticmethod(what)}))
    answer = client.post("/api/stop")
    assert answer.status_code == 409 and "with a command" in answer.json()["detail"]
    monkeypatch.setattr(stopping, "stop", lambda: done.append(1))
    monkeypatch.setattr(update, "going", lambda: True)
    assert "updating" in client.post("/api/stop").json()["detail"] and not done
    monkeypatch.setattr(update, "going", lambda: False)
    assert client.post("/api/stop", headers={"sec-fetch-site": "cross-site"}).status_code == 403 and not done
    assert client.post("/api/stop").status_code == 202 and done == [1]


def test_mmi_stop_says_what_happened(monkeypatch, capsys):
    monkeypatch.setattr(mmi, "running", lambda: mmi.Asked(8000))
    monkeypatch.setattr(background, "stop", lambda url: None)
    assert mmi.run(["stop"]) == 0 and "has stopped" in capsys.readouterr().out
    monkeypatch.setattr(background, "stop", lambda url: "Not now.")
    with pytest.raises(mmi.Problem, match="Not now"):
        mmi.run(["stop"])


# --- Starting in the background -----------------------------------------------------------------------


@pytest.fixture
def start(home, monkeypatch):
    """What starting does, without a real MMI. `state["url"]` is the one that runs."""
    state = {"url": None, "version": "2.3.0", "opened": [], "begun": [], "stopped": [], "problem": None, "code": None}

    class Child:
        def poll(self):
            return state["code"]

    def begin(quiet):
        state["begun"].append(quiet)
        state["url"] = None if state["code"] else "http://127.0.0.1:8000"
        return Child()

    def stop(url):
        state["stopped"].append(url)
        if not state["problem"]:
            state["url"] = None
        return state["problem"]

    monkeypatch.setattr(background, "running", lambda: state["url"])
    monkeypatch.setattr(background, "ask", lambda url, path: {"version": state["version"]})
    monkeypatch.setattr(background.versions, "of", lambda root: "2.3.0")
    monkeypatch.setattr(background.webbrowser, "open", state["opened"].append)
    monkeypatch.setattr(background, "begin", begin)
    monkeypatch.setattr(background, "stop", stop)
    return state


def test_the_one_that_runs_is_opened_and_not_started_again(start):
    start["url"] = "http://127.0.0.1:8003"
    assert background.start() == ("http://127.0.0.1:8003", None)
    assert start["opened"] == ["http://127.0.0.1:8003"] and not start["begun"] and not start["stopped"]
    background.start(quiet=True)
    assert len(start["opened"]) == 1


def test_an_older_one_makes_place_for_this_one(start):
    start.update(url="http://127.0.0.1:8003", version="2.2.9")
    assert background.start() == ("http://127.0.0.1:8000", None)
    assert start["stopped"] == ["http://127.0.0.1:8003"] and start["begun"] == [False]


def test_an_older_one_that_cannot_be_stopped_is_opened(start):
    said = []
    start.update(url="http://127.0.0.1:8003", version="2.2.0", problem="Close its window.")
    assert background.start(say=said.append) == ("http://127.0.0.1:8003", None)
    assert start["opened"] and not start["begun"] and "Close its window" in said[-1]


@pytest.mark.parametrize("version", ["2.3.0", "10.0.0", None, 5, "x"])
def test_a_newer_or_unknown_one_is_never_stopped(start, version):
    start.update(url="http://127.0.0.1:8003", version=version)
    background.start()
    assert not start["stopped"] and not start["begun"]


def test_a_start_that_fails_says_why(start):
    start["code"] = 1
    background.log_file().write_text("Traceback\nImportError: no module named x\n\n")
    url, problem = background.start()
    assert url is None and problem.startswith("ImportError: no module named x") and "mmi.log" in problem
    start["code"] = launch.BUSY
    assert background.start()[1] == background.PORTS_TAKEN


@posix
def test_it_goes_on_in_a_session_of_its_own_and_only_the_user_can_read_what_it_says(home, monkeypatch):
    program = (
        "import os, sys; print(os.getsid(0) == os.getpid(), os.environ.get('MMI_QUIET'), os.environ.get('MMI_HOME'))"
    )
    (versions.HOME / "backend" / "launch.py").write_text(program)
    monkeypatch.setenv("MMI_HOME", "/elsewhere")
    monkeypatch.setenv("MMI_QUIET", "1")
    for quiet, said in ((True, "True 1 None\n"), (False, "True None None\n")):
        assert background.begin(quiet).wait(20) == 0
        assert background.log_file().read_text() == said
    assert background.log_file().stat().st_mode & 0o077 == 0


# --- What it writes down ------------------------------------------------------------------------------


def test_no_key_ever_reaches_the_file(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "12345:made-up")
    monkeypatch.setenv("SEC_IDENTITY", "Test Person test@site.org")
    try:
        raise OSError("https://api.telegram.org/bot12345:made-up/sendMessage")
    except OSError:
        record = logging.LogRecord("x", 30, "", 0, "for %s", ("Test Person test@site.org",), sys.exc_info())
    said = config.WithoutKeys("%(message)s").format(record)
    assert "made-up" not in said and "test@site.org" not in said and "bot(left out)/sendMessage" in said


@posix
def test_a_long_file_starts_anew(tmp_path, monkeypatch):
    path = tmp_path / "mmi.log"
    code = (
        "import os\nfrom app import space\nspace.LOG_LIMIT = 100\nos.write(1, b'x' * 90)\nspace.trim_log()\n"
        "os.write(1, b'y' * 90)\nspace.trim_log()\nos.write(1, b'z')\n"
    )
    env = os.environ | {"MMI_BACKGROUND": "1", "MMI_DATA": str(tmp_path / "data")}
    with path.open("ab") as out:
        subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", env=env, stdout=out, check=True)
    assert path.read_text() == "z"
    monkeypatch.delenv("MMI_BACKGROUND", raising=False)
    space.trim_log()  # in a window, nothing is touched


def test_everything_the_icon_needs_is_in_the_download():
    packed = (ROOT / ".github" / "make-download.sh").read_text()
    assert all(name in packed for name in ("backend/background.py", "backend/icon.py", "backend/app "))
    for name, start in {"MMI.icns": b"icns", "MMI.ico": b"\0\0\1\0", "MMI.png": b"\x89PNG"}.items():
        assert (icon.ICONS / name).read_bytes().startswith(start)
