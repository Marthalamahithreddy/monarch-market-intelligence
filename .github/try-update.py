"""Rehearses updates on throwaway copies.

python .github/try-update.py [MMI.zip]                      this version, to good and bad ones that are made from it
python .github/try-update.py MMI.zip v2.0.0.zip v2.1.0.zip  from each of these older downloads to this version

It starts a downloaded copy the way a user does, with an empty home folder, and lets it update from a pretend GitHub on
this computer: to good versions, a damaged file, and versions that do not start. Nothing outside a temporary folder is
used, apart from uv's store of packages. Works on a Mac, Linux and Windows.

The first has four parts: updates that fail, updates that work, MMI without a window, and installing. The second fills the older version with something
in every table (see full_data.py), and gives it an internet that never answers: v2.0.0 would have refused v2.1.0 for
that, and only if the user had set a price alert. All rehearsals run side by side, each with its own copy and ports.
"""

import hashlib
import http.server
import io
import json
import os
import re
import select
import shutil
import signal
import socket
import socketserver
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile
from contextlib import closing
from pathlib import Path

WINDOWS = sys.platform == "win32"
FOLDER = "Monarch Market Intelligence"
FILE = sys.argv[1] if len(sys.argv) > 1 else "MMI.zip"
ROLE = os.environ.get("MMI_REHEARSAL")  # a name in ROLES, or the older download. None for the one that starts them
PLACE = int(os.environ.get("MMI_REHEARSAL_PLACE", "0"))
PORTS = range(8020 + 10 * PLACE, 8030 + 10 * PLACE)
GITHUB, INTERNET = 8100 + PLACE, 8110 + PLACE
PACKAGES = ("pypi.org", "pythonhosted.org", "github.com", "githubusercontent.com", "astral.sh")  # where uv gets them
SAVED = ("portfolio.db", "practice.db", "watchlist.db", "screens.db")
WAIT = ("2.0.0", "2.1.0")  # these wait for every unfinished download before they let a new version start
GROWS = ("sent", "notices", "coming")  # MMI adds to these by itself
READ = """
from app import accounts, goals, journal, practice, pricealerts, regular, rules, screens, watchlist
for part in (goals, journal, regular, rules, screens, watchlist):
    assert part.saved() if hasattr(part, "saved") else part._connect(), part  # v2.0.0 has two without it
assert practice.account() and practice.orders() and pricealerts.waiting()
print([account["name"] for account in accounts.saved()])
"""
ITS_OWN = {"coming": ("checked", "tried")}  # when it last looked
offered: dict = {}
unanswered: set[str] = set()


class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = offered["file"]
        if self.path == "/latest":
            asset = {"name": "MMI.zip", "browser_download_url": f"http://127.0.0.1:{GITHUB}/MMI.zip"}
            asset["digest"] = f"sha256:{offered['digest']}"
            body = json.dumps({"tag_name": f"v{offered['version']}", "assets": [asset]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class SlowInternet(socketserver.BaseRequestHandler):
    """The only way out for a copy. uv gets its packages, and everybody else waits for an answer that never comes."""

    def handle(self):
        asked = b""
        while b"\r\n\r\n" not in asked:
            if not (piece := self.request.recv(65536)):
                return
            asked += piece
        method, target = asked.split(b" ", 2)[:2]
        host, _, port = target.decode().rpartition(":")
        if method == b"CONNECT" and host.endswith(PACKAGES) and not host.startswith("raw."):
            with socket.create_connection((host, int(port)), timeout=30) as out:
                self.request.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                self.pass_on(out)
            return
        unanswered.add(host or target.decode())
        while self.request.recv(65536):
            pass

    def pass_on(self, out: socket.socket) -> None:
        other = {out: self.request, self.request: out}
        while True:
            for side in select.select(list(other), [], [])[0]:
                if not (piece := side.recv(65536)):
                    return
                other[side].sendall(piece)


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = not WINDOWS

    def handle_error(self, *_):
        pass  # the other side gave up


def edition(original: bytes, version: str | None, change: tuple[str, str, str] | None = None, slowest: int = 25) -> bytes:
    """The same download under another version number, asking the pretend GitHub, and with one thing changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        mine = re.search(r'(?m)^version = "(.+)"', old.read(f"{FOLDER}/backend/pyproject.toml").decode())[1]
        version = version or mine
        name = re.search(r'(?m)^name = "(.+)"', old.read(f"{FOLDER}/backend/pyproject.toml").decode())[1]
        for item in old.infolist():
            data = old.read(item)
            path = item.filename.removeprefix(f"{FOLDER}/")
            swaps = {
                "backend/pyproject.toml": [(f'version = "{mine}"', f'version = "{version}"')],
                "backend/uv.lock": [(f'name = "{name}"\nversion = "{mine}"', f'name = "{name}"\nversion = "{version}"')],
                "backend/app/update.py": [
                    ("https://api.github.com/repos/Marthalamahithreddy/monarch-market-intelligence/releases",
                     f"http://127.0.0.1:{GITHUB}")
                ],
                "backend/launch.py": [
                    ("PORTS = range(8000, 8010)", f"PORTS = range({PORTS.start}, {PORTS.stop})"),
                    ("webbrowser.open(", "print('browser:', "),
                    ("SLOWEST = 300", f"SLOWEST = {slowest}"),
                ],
                "backend/background.py": [("webbrowser.open(", "print('browser:', ")],
            }.get(path, [])
            swaps += [change[1:]] if change and change[0] == path else []
            for a, b in swaps:
                text = data.decode()
                assert a in text, f"{a!r} is not in {path}"
                data = text.replace(a, b).encode()
            new.writestr(item, data)
    return out.getvalue()


def ask(path: str, method: str = "GET", body: dict | None = None, port: int = PORTS.start):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/{path}", data, {"Content-Type": "application/json"})
    request.method = method
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=60) as answer:
            text = answer.read()
            return json.loads(text) if text[:1] in b"[{" and text else text
    except OSError:
        return None


def until(what: str, true, seconds: int = 240):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := true():
            return found
        time.sleep(0.4)
    raise AssertionError(f"Waited {seconds} seconds in vain: {what}")


def version() -> str | None:
    return (ask("newer") or {}).get("version")


class Copy:
    """One downloaded copy, with a home folder of its own."""

    def __init__(self, folder: Path, content: bytes):
        folder.mkdir(exist_ok=True)
        self.home, self.download, self.log = folder / "home", folder / FOLDER, folder / "log.txt"
        self.home.mkdir()
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            z.extractall(folder)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MMI_", "VIRTUAL_ENV", "TELEGRAM", "SMTP", "SEC_"))}
        store = lambda what: subprocess.run(["uv", *what], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
        for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME"):
            env.pop(name, None)
        env |= dict.fromkeys(("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"), str(self.home))
        env |= {"MMI_PORT": str(PORTS.start), "UV_CACHE_DIR": store(["cache", "dir"])}
        self.env = env | {"UV_PYTHON_INSTALL_DIR": store(["python", "dir"]), "NO_COLOR": "1", "PYTHONUTF8": "1"}
        self.runs = None

    @property
    def root(self) -> Path:
        """Where it runs. From v2.3.0 on, it puts itself in its own place, except on Windows."""
        folder = "Library/Application Support/MMI" if sys.platform == "darwin" else ".local/share/mmi"
        place = self.home / folder / "program"
        return place if place.is_dir() and (self.download / "backend" / "installed.py").exists() else self.download

    def start(self) -> None:
        script = ["cmd", "/c", str(self.download / "Start MMI.cmd")] if WINDOWS else ["sh", str(self.download / "Start MMI.command")]
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        with self.log.open("a") as log:
            self.runs = subprocess.Popen(script, env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **group)
        until("MMI answers", version)

    def stop(self) -> None:
        """With its Stop button, or for a version that has none, as when its window is closed."""
        if ask("stop", "POST") is None and self.runs and self.runs.poll() is None:
            if WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.runs.pid)], capture_output=True)
            else:
                os.killpg(self.runs.pid, signal.SIGHUP)
            self.runs.wait(20)
        until("MMI has stopped", lambda: version() is None, 20)
        until("its window is free", lambda: self.runs is None or self.runs.poll() is not None, 40)
        # It answers no more, but may still be finishing what it was at, such as deleting an old version.
        if WINDOWS:
            time.sleep(5)
        else:
            until("its programs have ended", lambda: not self.launchers(), 20)

    def said(self) -> str:
        """In its window, and in the file it uses without one."""
        logs = [self.log, *self.home.rglob("mmi.log")]
        return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in logs if p.exists())

    def launchers(self) -> list[int]:
        """The programs that watch over the version that runs, and end after it. Not on Windows."""
        out = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True).stdout
        mine = [line.split(None, 1) for line in out.splitlines() if str(self.root) in line and "launch.py" in line]
        return [int(pid) for pid, command in mine if "--serve" not in command and "/python" in command.split(" launch.py")[0]]

    def places(self) -> tuple[Path, Path]:
        """Where its icon is, and what starts it when the user signs in."""
        if WINDOWS:
            menu = self.home / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            return menu / "MMI.lnk", menu / "Startup" / "MMI.lnk"
        if sys.platform == "darwin":
            agents = self.home / "Library" / "LaunchAgents"
            return self.home / "Applications" / "MMI.app", agents / "io.github.marthalamahithreddy.mmi.plist"
        return self.home / ".local/share/applications/mmi.desktop", self.home / ".config/autostart/mmi.desktop"

    def click(self, *options: str) -> subprocess.Popen:
        """On the icon."""
        icon = self.places()[0]
        if WINDOWS and not options:
            command = ["cmd", "/c", "start", "/wait", "", str(icon)]
        elif sys.platform == "darwin":
            command = [str(icon / "Contents" / "MacOS" / "MMI"), *options]
        else:
            command = [self.python(), "-I", str(self.root / "versions" / "open.py"), *options]
        return subprocess.Popen(command, env=self.env, cwd=self.home, stdin=subprocess.DEVNULL)

    def state(self) -> dict:
        path = self.root / "versions" / "current.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def folders(self) -> set[str]:
        return {p.name for p in (self.root / "versions").glob("*.*.*") if p.is_dir()}

    def python(self) -> str:
        return str(self.root / "backend" / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python"))

    def update(self, patience: int | None = None) -> dict[str, float]:
        """Press Update, and wait until it is over. Returns the steps it said it was at, and the seconds they took.

        With patience, the user closes MMI and starts it again if the new version has not started after that long.
        """
        assert ask("update", "POST") is not None
        seen, began = {}, version()

        def over():
            now = ask("update")
            if now and now["step"]:
                seen.setdefault(now["step"], time.monotonic())
            if patience and not now and time.monotonic() - max(seen.values()) > patience:
                assert self.state()["version"], "it stopped before it switched"
                self.stop()
                self.start()
                now = ask("update")
            return now and now["step"] is None and (now["problem"] or now["failed"] or version() != began)

        until("the update is over", over, 400)
        ends = [*list(seen.values())[1:], time.monotonic()]
        return {step: end - start for (step, start), end in zip(seen.items(), ends, strict=False)}


def every(file: str, older: list[str]) -> None:
    started = [
        subprocess.Popen([sys.executable, __file__, file], env=os.environ | {"MMI_REHEARSAL": role, "MMI_REHEARSAL_PLACE": str(n)})
        for n, role in (enumerate(older, len(ROLES)) if older else enumerate(role for role in ROLES if role != "install" or not WINDOWS))
    ]
    if any([one.wait() for one in started]):
        sys.exit("A rehearsal failed.")
    print("Every rehearsal passed.")


def saved(folder: Path) -> dict[str, list[dict]]:
    """Everything the user has in MMI, table by table."""
    out = {}
    for name in SAVED:
        with closing(sqlite3.connect(folder / name, timeout=20)) as con:
            con.row_factory = sqlite3.Row
            for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                out[table] = [dict(row) for row in con.execute(f"SELECT * FROM {table}")]
    return out


def lost(before: dict[str, list[dict]], now: dict[str, list[dict]]) -> list[str]:
    """What is gone, changed or suddenly there. A newer version may add tables and columns, and nothing else."""
    out = []
    for table, rows in before.items():
        names = [name for name in rows[0] if name not in ITS_OWN.get(table, ())] if rows else []
        was, are = ([{k: row.get(k, "no such column") for k in names} for row in x] for x in (rows, now.get(table, [])))
        out += [f"{table} no longer has {row}" for row in was if row not in are]
        if len(are) != len(was) and table not in GROWS:
            out.append(f"{table} had {len(was)} rows and has {len(are)}")
    return out


def bad(copy: Copy, offer, said, trades, folder: Path) -> None:
    offer("90.0.1", digest="0" * 64)
    copy.update()
    assert version() == "90.0.0" and "damaged" in ask("update")["problem"] and copy.folders() == set()
    said("a damaged download is refused")

    offer("90.0.1", ("backend/app/main.py", "import asyncio\n", "import asyncio\nraise SystemExit(1)\n"))
    began = time.monotonic()
    steps = copy.update()
    assert time.monotonic() - began < 240, "it hung, and was not refused for its fault"
    assert version() == "90.0.0" and "did not start" in ask("update")["problem"] and copy.folders() == set()
    assert "restart" not in steps and copy.state().get("version") is None
    said("a version that does not start is found out before switching")

    # It starts on the copy of the data, and fails only when it is used for real.
    real = ("backend/launch.py", "    place = free_port(args.port)\n", '    place = free_port(args.port)\n    if os.environ.get("MMI_READY"):\n        {}\n')
    offer("90.0.2", (*real[:2], real[2].format("sys.exit(1)")))
    copy.update()
    assert version() == "90.0.0" and ask("update")["failed"] == "90.0.2" and trades() == 1
    said("a version that fails after switching: MMI goes back by itself")

    offer("90.0.3", (*real[:2], real[2].format("time.sleep(999)")))
    copy.update()
    assert version() == "90.0.0" and ask("update")["failed"] == "90.0.3" and trades() == 1
    said("a version that hangs after switching: MMI goes back by itself")


def good(copy: Copy, offer, said, trades, folder: Path) -> None:
    offer("90.1.0")
    copy.update()
    assert version() == "90.1.0" and trades() == 1 and ask("update")["failed"] is None
    backups = [c["why"] for c in ask("backups")["copies"]]
    assert any("updating MMI" in why for why in backups), backups
    until("old tries are deleted", lambda: copy.folders() == {"90.1.0"}, 20)
    said("a good version takes over at the same address, with the same trades, after a backup")

    offer("90.2.0")
    copy.update()
    assert version() == "90.2.0" and trades() == 1 and copy.state()["before"] == "90.1.0"
    said("an updated copy updates itself again")

    copy.stop()
    copy.start()
    assert version() == "90.2.0" and trades() == 1
    said("closed and started again, the newest version runs")

    done = subprocess.run([copy.python(), "send_alerts.py"], cwd=copy.root / "backend", env=copy.env, capture_output=True, text=True, timeout=90)
    assert "No alert channel" in done.stderr, done.stderr
    said("the alert check of the first version hands over to the new one")

    copy.stop()
    newest = copy.root / "versions" / "90.2.0"
    shutil.move(newest / "backend" / "app" / "main.py", folder / "lost.py")
    copy.start()
    assert version() == "90.1.0" and ask("update")["failed"] == "90.2.0" and trades() == 1
    said("a version that breaks later: MMI starts the one before")

    copy.stop()
    shutil.rmtree(copy.root / "versions")
    copy.start()
    assert version() == "90.0.0" and trades() == 1
    said("without the folder of updates, the downloaded version still runs")

    if not WINDOWS:
        (starter,) = copy.launchers()
        os.kill(starter, signal.SIGKILL)
        until("the version ends with its starter", lambda: version() is None, 15)
        said("if the starter is killed, nothing is left running")
    copy.stop()


def icon(copy: Copy, offer, said, trades, folder: Path) -> None:
    """MMI without a window: its icon, starting when the user signs in, stopping, and a newer download taking over."""
    shown, at_sign_in = copy.places()
    # MMI answers before its window has made the icon, which takes Windows some seconds.
    until("its window is free", lambda: copy.runs.poll() is not None, 90)
    now = ask("opening")
    assert now["icon"] and not now["sign_in"] and now["can_stop"] and now["path"] == str(shown) and shown.exists(), now
    assert now["installed"] is not WINDOWS, now
    assert copy.runs.returncode == 0 and "You can close this window" in copy.said(), copy.said()
    said("the first start makes the icon, and MMI goes on after the window is done")

    copy.stop()
    clicks = [copy.click(), copy.click()]
    until("MMI answers", version)
    assert [c.wait(60) for c in clicks] == [0, 0]
    time.sleep(2)
    others = [port for port in list(PORTS)[1:] if ask("newer", port=port)]
    assert version() == "90.0.0" and trades() == 1 and not others, others
    assert WINDOWS or len(copy.launchers()) == 1
    said("two quick clicks on the icon start one MMI")

    assert ask("opening", "PUT", {"sign_in": True}) and at_sign_in.exists()
    copy.stop()
    if WINDOWS:
        subprocess.run(["cmd", "/c", "start", "/wait", "", str(at_sign_in)], env=copy.env, cwd=copy.home, check=True)
    else:
        assert copy.click("--quiet").wait(120) == 0
    until("MMI answers", version)
    time.sleep(2)
    log = next(copy.home.rglob("mmi.log")).read_text(encoding="utf-8", errors="replace")
    assert "browser:" not in log, log
    said("when the user signs in, it starts without opening a page")

    offer("90.1.0")
    copy.update()
    assert version() == "90.1.0" and trades() == 1 and ask("opening")["icon"]
    copy.stop()
    assert copy.click().wait(120) == 0 and version() == "90.1.0"
    said("after an update, the same icon starts the new version")

    newer = Copy(folder / "again", edition(Path(FILE).read_bytes(), "90.2.0"))
    newer.env, newer.home = copy.env, copy.home
    before = copy.launchers() if not WINDOWS else None
    newer.start()
    until("its window is free", lambda: newer.runs.poll() is not None, 40)
    assert WINDOWS or (len(newer.launchers()) == 1 and newer.launchers() != before), "the older one still runs"
    assert version() == "90.2.0" and trades() == 1 and ask("opening") == now | {"sign_in": True}, ask("opening")
    newer.stop()
    assert newer.click().wait(120) == 0 and version() == "90.2.0"
    said("a newer download stops the older MMI and takes over its icon, with the same trades")

    assert ask("opening", "PUT", {"icon": False, "sign_in": False}) and not shown.exists() and not at_sign_in.exists()
    newer.stop()
    newer.start()
    until("its window is free", lambda: newer.runs.poll() is not None, 40)
    assert shown.exists() is not WINDOWS
    said("a removed icon stays away on Windows, and comes back where nothing else opens MMI")
    newer.stop()


def install(copy: Copy, offer, said, trades, folder: Path) -> None:
    """The line to paste, on a computer that has MMI already, and everything that can go wrong with it."""
    program, line = copy.root, Path(__file__).resolve().parent.parent / "frontend" / "site-data" / "install.sh"
    parent = program.parent
    until("its window is free", lambda: copy.runs.poll() is not None, 40)
    assert program == copy.home / program.relative_to(copy.home) != copy.download, program
    (program / ".env").write_text("NOTHING=kept\n")

    def paste(number: str, change=None, wait: bool = True):
        zip_file = folder / "line.zip"
        zip_file.write_bytes(edition(Path(FILE).read_bytes(), number, change))
        env = copy.env | {"MMI_ZIP": zip_file.as_uri(), "TMPDIR": str(folder)}
        with line.open() as text, copy.log.open("a") as log:
            runs = subprocess.Popen(["sh"], stdin=text, stdout=log, stderr=log, env=env, cwd=copy.home)
        return runs.wait(300) if wait else runs

    def whole(number: str) -> bool:
        left = {p.name for p in parent.iterdir()} & {"program.new", "program.old", "installing"}
        kept = (program / ".env").read_text() == "NOTHING=kept\n"
        return version() == number and trades() == 1 and kept and not left and ask("opening")["icon"]

    shutil.rmtree(copy.download)
    copy.download = program
    assert whole("90.0.0")
    said("the downloaded folder can go, and MMI goes on")

    assert paste("90.0.0") == 0 and whole("90.0.0") and "is already installed" in copy.said()
    said("the line opens the MMI that is there")

    before = copy.launchers()
    assert paste("90.1.0") == 0 and whole("90.1.0")
    assert len(copy.launchers()) == 1 and copy.launchers() != before, "the older one still runs"
    assert not list(folder.glob("tmp.*")), "the download was left behind"
    said("the line installs a newer version over an older one that runs, with the same trades and keys")

    assert paste("90.0.0") == 0 and whole("90.1.0")
    said("an older download does not replace a newer MMI")

    copy.stop()
    assert paste("90.2.0", ("backend/app/main.py", "import asyncio\n", "import asyncio\nraise SystemExit(1)\n")) == 1
    assert "is back in its place" in copy.said() and version() is None
    assert copy.click().wait(120) == 0 and whole("90.1.0")
    said("a version that does not start gives way to the one before")

    copy.stop()
    program.rename(parent / "program.old")
    (parent / "installing").mkdir()
    (parent / "installing" / "pid").write_text("999999")
    assert paste("90.1.0") == 0 and whole("90.1.0")
    said("an install that was cut short is put right by the next one")

    copy.stop()
    (program / "backend" / "app" / "main.py").unlink()
    assert paste("90.1.0") == 0 and whole("90.1.0") and "Installing it again" in copy.said()
    said("a damaged copy is repaired by the same version")

    copy.stop()
    two = [paste("90.3.0", wait=False), paste("90.3.0", wait=False)]
    ends = sorted(one.wait(300) for one in two)
    assert ends[0] == 0 and whole("90.3.0"), ends
    assert ends[1] == 0 or "in another window" in copy.said(), ends
    said("two installs at once leave one whole MMI")

    done = subprocess.run([copy.python(), "mmi.py", "install"], cwd=program / "backend", env=copy.env | {"MMI_HOME": str(program), "SHELL": "/bin/sh"})
    command = copy.home / ".local" / "bin" / "mmi"
    assert done.returncode == 0 and command.exists()
    assert ask("opening", "PUT", {"sign_in": True})
    told = ask("remove", "POST")
    assert told and Path(told["data"]) == parent, told
    until("the program is gone", lambda: not program.exists(), 40)
    assert version() is None and not command.exists() and not any(p.exists() for p in copy.places()) and not copy.launchers()
    assert (parent / "portfolio.db").exists() and any((parent / "backups").iterdir())
    said("Remove takes away the program, its icon and the mmi command, and leaves the trades")

    assert paste("90.3.0") == 0 and version() == "90.3.0" and trades() == 1
    said("installed again, it finds the trades")


def full(copy: Copy, offer, said) -> None:
    """From an older release that holds something of everything, with an internet that is there but does not answer."""
    old = version()
    contact = {"name": "Rehearsal", "email": "rehearsal@mmi.invalid"}
    assert ask("contact", "PUT", contact) is not None and ask("status")["contact"] == "app"
    copy.stop()
    fill = [copy.python(), str(Path(__file__).resolve().with_name("full_data.py"))]
    done = subprocess.run(fill, cwd=copy.root / "backend", env=copy.env, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    data = Path(done.stdout.strip())
    assert data.is_relative_to(copy.home), data
    before = saved(data)
    assert len(before) > 20 and all(before.values()), [table for table, rows in before.items() if not rows]
    copy.start()
    trades = ask("portfolio/copy")
    assert version() == old and trades and not lost(before, saved(data)), lost(before, saved(data))
    until("it asks Yahoo in vain", lambda: any("yahoo" in host for host in unanswered), 60)
    said(f"v{old} runs with something in each of its {len(before)} tables, and the internet does not answer")

    offer("90.0.0")
    steps = copy.update(patience=60 if old in WAIT else None)
    took = ", ".join(f"{step} {seconds:.0f}" for step, seconds in steps.items())
    assert version() == "90.0.0" and ask("update")["failed"] is None, ask("update")
    assert steps["trial"] < 100, f"the trial waited for the internet: {took}"  # it is refused after 300
    assert old in WAIT or steps.get("restart", 0) < 60, f"the restart waited for the internet: {took}"
    assert not lost(before, saved(data)), lost(before, saved(data))
    assert ask("portfolio/copy") == trades and ask("status")["contact"] == "app"
    said(f"v{old} updates to this version, and everything is still there (seconds: {took})")

    backup = next(c["name"] for c in ask("backups")["copies"] if "updating MMI" in c["why"] and c["version"] == old)
    assert ask("portfolio/trades/6", "DELETE") is not None and len(lost(before, saved(data))) == 2
    assert ask(f"backups/{backup}/restore", "POST") and not lost(before, saved(data)), lost(before, saved(data))
    said(f"the backup that v{old} made can be put back")

    assert ask("accounts", "POST", {"name": "Added later", "owner": "", "retirement": False})
    later = saved(data)
    copy.stop()
    copy.start()
    assert version() == "90.0.0" and not lost(later, saved(data)), lost(later, saved(data))
    said("closed and started again, everything is still there")

    copy.stop()
    shutil.move(copy.root / "versions" / "90.0.0" / "backend" / "app" / "main.py", copy.home.parent / "lost.py")
    copy.start()
    assert version() == old and ask("update")["failed"] == "90.0.0"
    assert not lost(later, saved(data)), lost(later, saved(data))
    assert ask("portfolio/copy") == trades
    read = [copy.python(), "-c", READ]
    done = subprocess.run(read, cwd=copy.root / "backend", env=copy.env, capture_output=True, text=True, encoding="utf-8")
    assert "Added later" in done.stdout, done.stderr
    said(f"if it breaks later, v{old} runs again, and reads everything, also what was added since")
    assert "sqlite3." not in copy.said(), "the log names a fault in the saved data"


ROLES = {"bad": bad, "good": good, "icon": icon, "install": install}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # the saved data has names that Windows could not print otherwise
    if ROLE is None:
        return every(FILE, sys.argv[2:])
    older = None if ROLE in ROLES else Path(ROLE).read_bytes()
    original = Path(FILE).read_bytes()
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", GITHUB), Answer).serve_forever, daemon=True).start()

    def offer(number: str, change=None, digest: str | None = None) -> None:
        file = edition(original, number, change, 300 if older else 25)
        offered.update(version=number, file=file, digest=digest or hashlib.sha256(file).hexdigest())

    def said(what: str) -> None:
        print(f"ok  {what}", flush=True)

    folder = Path(tempfile.mkdtemp(prefix="mmi-rehearsal-")).resolve()
    copy = Copy(folder, edition(older, None, slowest=300) if older else edition(original, "90.0.0"))
    trade = {"symbol": "AAPL", "day": "2025-03-03", "side": "buy", "shares": 3, "price": 240}
    trades = lambda: (ask("portfolio/copy") or b"").count(b"AAPL")  # noqa: E731
    try:
        if older:
            threading.Thread(target=Server(("127.0.0.1", INTERNET), SlowInternet).serve_forever, daemon=True).start()
            for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
                copy.env |= dict.fromkeys((name, name.lower()), f"http://127.0.0.1:{INTERNET}")
            copy.env |= dict.fromkeys(("NO_PROXY", "no_proxy"), "127.0.0.1,localhost")
            copy.start()
            return full(copy, offer, said)
        copy.start()
        assert version() == "90.0.0" and ask("update")["why_not"] is None, ask("update")
        # Without a price there is nothing to check a trade against, so it is written straight into the file.
        ask("portfolio/trades", "POST", trade)
        assert trades() == 1, "the trade was not saved"
        said("a new user's copy starts, and says that it can update")

        ROLES[ROLE](copy, offer, said, trades, folder)
    except BaseException:
        seen = "\n".join([traceback.format_exc(), copy.said()[-3000:], f"{ask('update')}", f"{copy.state()}", f"{unanswered}"])
        print(seen)
        if os.environ.get("GITHUB_ACTIONS"):  # shown on the page of the run, where the full log needs a sign-in
            print("::error title=Update rehearsal::" + seen.replace("%", "%25").replace("\r", "").replace("\n", "%0A"), flush=True)
        raise
    finally:
        copy.stop()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
