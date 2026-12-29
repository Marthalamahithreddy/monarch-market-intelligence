"""MMI in its own place: getting there, leading older links there, and leaving.

"Start MMI.command" is run here with a stand-in for uv. The whole of it is tried by .github/try-update.py.
"""

import os
import plistlib
import re
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

import background
import icon
import installed
import shortcut
import versions
from app import stopping, update
from app.config import ROOT
from app.main import app

client = TestClient(app)
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps the unzipped folder")
START, LINE = ROOT / "Start MMI.command", ROOT / "frontend" / "site-data" / "install.sh"
UV = """#!/bin/sh
[ "$1" = run ] && { echo "runs $PWD"; exit 0; }
mkdir -p .venv/bin && ln -sf /usr/bin/true .venv/bin/python
[ ! -e ../broken ]
"""


@pytest.fixture
def mac(tmp_path):
    """A computer with a download on it, and with a uv that only pretends."""
    home = tmp_path / "a home"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "uv").write_text(UV)
    (tmp_path / "bin" / "uv").chmod(0o755)
    place = home / ("Library/Application Support/MMI" if sys.platform == "darwin" else ".local/share/mmi")

    class Mac:
        program = place / "program"
        env = {"HOME": str(home), "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin", "TMPDIR": str(tmp_path)}

        def download(self, version: str, *extra: str):
            folder = tmp_path / "Downloads" / version / "Monarch Market Intelligence"
            for name, text in {
                "backend/pyproject.toml": f'[project]\nversion = "{version}"\n', "backend/launch.py": "",
                "frontend/dist/index.html": "", **dict.fromkeys(extra, ""),
            }.items():  # fmt: skip
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / name).write_text(text)
            shutil.copy(START, folder)
            return folder

        def start(self, folder, *options):
            command = ["sh", str(folder / START.name), *options]
            done = subprocess.run(command, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

        def version(self):
            return versions.tomllib.loads((self.program / "backend" / "pyproject.toml").read_text())["project"][
                "version"
            ]

    home.mkdir()
    return Mac()


def test_a_download_puts_itself_in_its_place_and_runs_there(mac):
    folder = mac.download("2.10.0", "versions/9.9.9/x", "backend/.venv/y", ".tools/z", ".DS_Store")
    code, said = mac.start(folder)
    assert code == 0 and f"runs {mac.program}/backend" in said and "You can delete the folder" in said, said
    assert mac.version() == "2.10.0" and [p.name for p in mac.program.parent.iterdir()] == ["program"]
    assert not any((mac.program / name).exists() for name in ("versions", "backend/.venv/y", ".tools", ".DS_Store"))
    assert os.access(mac.program / START.name, os.X_OK)


@pytest.mark.parametrize("inside", [".git/HEAD", "data/portfolio.db"])
def test_a_copy_with_git_or_with_its_own_trades_stays_where_it_is(mac, inside):
    folder = mac.download("2.3.0", inside)
    code, said = mac.start(folder)
    assert code == 0 and f"runs {folder.resolve()}/backend" in said and not mac.program.exists()


@pytest.mark.parametrize("option", ["--check", "--window"])
def test_with_an_option_nothing_is_installed(mac, option):
    assert mac.start(mac.download("2.3.0"), option)[0] == 0 and not mac.program.exists()


def test_a_newer_one_replaces_an_older_one_and_keeps_what_the_user_chose(mac):
    mac.start(mac.download("2.9.0"))
    (mac.program / ".env").write_text("KEY=mine\n")
    (mac.program / ".tools").mkdir()
    (mac.program / "versions").mkdir()
    (mac.program / "versions" / "current.json").write_text('{"version": "2.9.5", "icon": false}')
    assert "is already installed" in mac.start(mac.download("2.9.4"))[1] and mac.version() == "2.9.0"
    assert mac.start(mac.download("2.10.0"))[0] == 0 and mac.version() == "2.10.0"
    assert (mac.program / ".env").read_text() == "KEY=mine\n" and (mac.program / ".tools").is_dir()
    assert '"icon": false' in (mac.program / "versions" / "current.json").read_text()


def test_one_that_cannot_be_set_up_leaves_the_older_one_in_place(mac):
    mac.start(mac.download("2.3.0"))
    (mac.program / ".tools").mkdir()
    code, said = mac.start(mac.download("2.4.0", "broken"))
    assert code == 1 and "is back in its place" in said and mac.version() == "2.3.0"
    assert (mac.program / ".tools").is_dir() and [p.name for p in mac.program.parent.iterdir()] == ["program"]


def test_a_first_install_without_internet_can_be_tried_again(mac):
    code, said = mac.start(mac.download("2.3.0", "broken"))
    assert code == 1 and "try again" in said
    (mac.download("2.3.0") / "broken").unlink()
    assert mac.start(mac.download("2.3.0"))[0] == 0 and mac.version() == "2.3.0"


def test_a_half_unzipped_folder_is_refused(mac):
    folder = mac.download("2.3.0")
    shutil.rmtree(folder / "frontend")
    code, said = mac.start(folder)
    assert code == 1 and "Unzip the whole download" in said and not mac.program.exists()


# --- The line to paste --------------------------------------------------------------------------------


def paste(mac, tmp_path, folder, text=None):
    shutil.make_archive(str(tmp_path / "MMI"), "zip", folder.parent)
    env = mac.env | {"MMI_ZIP": (tmp_path / "MMI.zip").as_uri()}
    done = subprocess.run(["sh"], input=text or LINE.read_text(), env=env, capture_output=True, text=True, cwd=tmp_path)
    return done.returncode, done.stdout + done.stderr


@pytest.mark.skipif(not shutil.which("curl") or not shutil.which("unzip"), reason="needs curl and unzip")
def test_the_line_installs_and_leaves_no_download_behind(mac, tmp_path):
    before = {p.name for p in tmp_path.iterdir()}
    code, said = paste(mac, tmp_path, mac.download("2.3.0"))
    assert code == 0 and mac.version() == "2.3.0" and "You can delete" not in said, said
    assert {p.name for p in tmp_path.iterdir()} - before == {"MMI.zip", "Downloads"}
    old = mac.download("2.2.0")
    (old / START.name).write_text("#!/bin/sh\necho started\n")
    code, said = paste(mac, tmp_path, old)
    assert code == 1 and "not out yet" in said and "started" not in said


def test_a_line_that_arrives_in_part_does_nothing(mac, tmp_path):
    text = LINE.read_text()
    for share in (0.3, 0.6, 0.9, 0.97):
        assert "Downloading" not in paste(mac, tmp_path, mac.download("2.3.0"), text[: int(len(text) * share)])[1]
    assert not mac.program.exists()


def test_the_line_is_the_same_everywhere():
    line = "curl -fsSL https://marthalamahithreddy.github.io/monarch-market-intelligence/install.sh | sh"
    for name in ("README.md", "frontend/src/site/GetApp.tsx", "frontend/site-data/install.sh"):
        assert line in (ROOT / name).read_text()
    address = re.search(r'ADDRESS = "([^"]+)"', (ROOT / "frontend" / "vite.config.ts").read_text())[1]
    assert f"{address}install.sh" in line


# --- In its place -------------------------------------------------------------------------------------


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "UV", "MMI_DATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(installed, "_launchctl", lambda *words: None)
    root = installed.place()
    (root / "backend").mkdir(parents=True)
    monkeypatch.setattr(versions, "HOME", root)
    monkeypatch.setattr(versions, "FOLDER", root / "versions")
    monkeypatch.setattr(versions, "CURRENT", root / "versions" / "current.json")
    return tmp_path


def test_the_place_is_the_one_that_the_start_file_uses(home, monkeypatch):
    usual = {"darwin": "Library/Application Support/MMI", "linux": ".local/share/mmi"}
    for system, folder in usual.items():
        monkeypatch.setattr(sys, "platform", system)
        assert installed.place() == home / folder / "program" and f'/{folder}"' in START.read_text().replace("}", "")
        monkeypatch.setenv("MMI_DATA", "/elsewhere")
        assert installed.place() == home / folder / "program" and str(installed.data()) == "/elsewhere"
        monkeypatch.delenv("MMI_DATA")


def test_only_the_copy_in_its_place_counts_as_installed(home, monkeypatch, tmp_path):
    assert installed.here() and client.get("/api/opening").json()["installed"] is True
    monkeypatch.setattr(versions, "HOME", tmp_path / "Downloads")
    assert not installed.here()
    monkeypatch.setattr(stopping, "stop", lambda: None)
    answer = client.post("/api/remove")
    assert answer.status_code == 409 and "folder of yours" in answer.json()["detail"]


def test_a_removed_icon_comes_back_where_nothing_else_opens_mmi(home):
    icon.on_first_start(only_way=True)
    icon.remove()
    assert icon.on_first_start() is None and icon.on_first_start(only_way=True) and icon.installed()


def test_the_command_and_the_background_check_follow(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    root = installed.place()  # a Mac's, also where this runs on Linux
    (root / "backend").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(versions, "HOME", root)
    monkeypatch.setattr(shortcut, "found", lambda: True)
    installed.lead_here()
    assert not shortcut.place().exists() and not installed._alerts_file().exists()  # nothing that was not there
    monkeypatch.setattr(versions, "HOME", home / "Downloads")
    shortcut.add()
    monkeypatch.setattr(versions, "HOME", root)
    (root / "backend" / "send_alerts.py").touch()
    job = {"ProgramArguments": ["/old/python", "/old/send_alerts.py", "--background"], "StartInterval": 900}
    installed._alerts_file().parent.mkdir(parents=True)
    installed._alerts_file().write_bytes(plistlib.dumps(job))
    installed.lead_here()
    now = plistlib.loads(installed._alerts_file().read_bytes())
    assert now["ProgramArguments"][1:] == [str(root / "backend" / "send_alerts.py"), "--background"]
    assert now["StartInterval"] == 900 and shortcut.installed()


def test_a_command_that_is_not_ours_is_left_alone(home):
    shortcut.place().parent.mkdir(parents=True, exist_ok=True)
    shortcut.place().write_text("another program")
    installed.lead_here()
    assert shortcut.place().read_text() == "another program"


def test_removing_takes_the_program_and_nothing_of_the_user(home, monkeypatch):
    monkeypatch.setattr(installed.time, "sleep", lambda _: None)
    monkeypatch.setattr(shortcut, "found", lambda: True)
    trades = installed.data() / "portfolio.db"
    trades.write_text("trades")
    icon.set_sign_in(True)
    shortcut.add()
    monkeypatch.setattr(background, "stop", lambda url: "Not now.")
    installed.remove("http://127.0.0.1:8000")
    assert installed.place().is_dir() and icon.installed()
    monkeypatch.setattr(background, "stop", lambda url: None)
    installed.remove("http://127.0.0.1:8000")
    left = [p for p in home.rglob("*") if p.is_file() or p.is_symlink()]
    assert not installed.place().exists() and left == [trades], left


def test_removing_leaves_what_belongs_to_another_copy(home, monkeypatch):
    monkeypatch.setattr(installed.time, "sleep", lambda _: None)
    monkeypatch.setattr(background, "stop", lambda url: None)
    root, other = versions.HOME, home / "code"
    for place, act in ((other, lambda: icon.set_sign_in(True)), (root, lambda: installed.remove("x"))):
        monkeypatch.setattr(versions, "HOME", place)
        monkeypatch.setattr(versions, "FOLDER", place / "versions")
        monkeypatch.setattr(versions, "CURRENT", place / "versions" / "current.json")
        place.mkdir(exist_ok=True)
        act()
    assert icon.place().exists() and icon.sign_in_place().exists() and not root.exists()


def test_a_newer_one_only_stops_the_installed_copy_of_this_user(home, monkeypatch):
    said = {
        8001: {"installed": False, "data": str(installed.data())},
        8002: {"installed": True, "data": "/Users/other"},
        8003: {"installed": True, "data": str(installed.data())},
    }
    stopped = []
    monkeypatch.setattr(installed.launch, "is_mmi", lambda port: port in said)
    monkeypatch.setattr(background, "ask", lambda url, _: said[int(url[-4:])])
    monkeypatch.setattr(background, "stop", stopped.append)
    assert installed.stop() is None and stopped == ["http://127.0.0.1:8003"]


def test_updates_use_the_tools_in_mmis_own_folder(home, monkeypatch):
    own = versions.HOME / ".tools"
    assert update._uv_folders(str(own / "uv")) == {}
    (own / "python").mkdir(parents=True)
    assert update._uv_folders(str(own / "uv"))["UV_PYTHON_INSTALL_DIR"] == str(own / "python")
    assert update._uv_folders("/usr/bin/uv") == {}
    script = START.read_text()
    assert all(f'{name}="$PWD/.tools/' in script for name in update._uv_folders(str(own / "uv")))


def test_the_download_has_it():
    assert "backend/installed.py" in (ROOT / ".github" / "make-download.sh").read_text()
