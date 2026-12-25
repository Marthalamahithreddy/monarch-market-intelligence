"""Rehearses updates on throwaway copies: python .github/try-update.py [MMI.zip]

It starts a downloaded copy the way a user does, with an empty home folder, and lets it update from a pretend GitHub on
this computer: to good versions, a damaged file, and versions that do not start. Nothing outside a temporary folder is
used, apart from uv's store of packages. Works on a Mac, Linux and Windows.

Its two halves, updates that fail and updates that work, run side by side, each with its own copy and ports.
"""

import hashlib
import http.server
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

WINDOWS = sys.platform == "win32"
FOLDER = "Monarch Market Intelligence"
HALF = sys.argv[2] if len(sys.argv) > 2 else None
PORTS = range(8050, 8060) if HALF == "good" else range(8040, 8050)
GITHUB = 8061 if HALF == "good" else 8060
offered: dict = {}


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


def edition(original: bytes, version: str, change: tuple[str, str, str] | None = None) -> bytes:
    """The same download under another version number, asking the pretend GitHub, and with one thing changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        mine = re.search(r'(?m)^version = "(.+)"', old.read(f"{FOLDER}/backend/pyproject.toml").decode())[1]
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
                    ("SLOWEST = 300", "SLOWEST = 25"),
                ],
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
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=20) as answer:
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
        self.home, self.root, self.log = folder / "home", folder / FOLDER, folder / "log.txt"
        self.home.mkdir()
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            z.extractall(folder)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MMI_", "VIRTUAL_ENV", "TELEGRAM", "SMTP", "SEC_"))}
        store = lambda what: subprocess.run(["uv", *what], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
        env |= {"HOME": str(self.home), "LOCALAPPDATA": str(self.home), "UV_CACHE_DIR": store(["cache", "dir"])}
        self.env = env | {"UV_PYTHON_INSTALL_DIR": store(["python", "dir"]), "NO_COLOR": "1"}
        self.runs = None

    def start(self) -> None:
        script = ["cmd", "/c", str(self.root / "Start MMI.cmd")] if WINDOWS else ["sh", str(self.root / "Start MMI.command")]
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        with self.log.open("a") as log:
            self.runs = subprocess.Popen(script, env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **group)
        until("MMI answers", version)

    def stop(self) -> None:
        """As when the window is closed."""
        if self.runs and self.runs.poll() is None:
            if WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.runs.pid)], capture_output=True)
            else:
                os.killpg(self.runs.pid, signal.SIGHUP)
            self.runs.wait(20)
        until("MMI has stopped", lambda: version() is None, 20)

    def state(self) -> dict:
        path = self.root / "versions" / "current.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def folders(self) -> set[str]:
        return {p.name for p in (self.root / "versions").glob("*.*.*") if p.is_dir()}

    def update(self) -> list[str]:
        """Press Update, and wait until it is over. Returns the steps it said it was at."""
        assert ask("update", "POST") is not None
        seen, began = [], version()

        def over():
            now = ask("update")
            if now and now["step"] and now["step"] not in seen:
                seen.append(now["step"])
            return now and now["step"] is None and (now["problem"] or now["failed"] or version() != began)

        until("the update is over", over, 400)
        return seen


def both(file: str) -> None:
    halves = [subprocess.Popen([sys.executable, __file__, file, half]) for half in ("bad", "good")]
    if any([half.wait() for half in halves]):
        sys.exit("A rehearsal failed.")
    print("Every rehearsal passed.")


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

    script = [str(copy.root / "backend" / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")), "send_alerts.py"]
    done = subprocess.run(script, cwd=copy.root / "backend", env=copy.env, capture_output=True, text=True, timeout=90)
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
        pids = subprocess.run(["pgrep", "-f", f"{copy.root}|launch.py --serve --watched"], capture_output=True, text=True)
        starter = [p for p in pids.stdout.split() if "--serve" not in subprocess.run(
            ["ps", "-o", "command=", "-p", p], capture_output=True, text=True).stdout and "launch.py" in subprocess.run(
            ["ps", "-o", "command=", "-p", p], capture_output=True, text=True).stdout
            and os.getpgid(int(p)) == copy.runs.pid]
        for p in starter:
            os.kill(int(p), signal.SIGKILL)
        assert starter
        until("the version ends with its starter", lambda: version() is None, 15)
        said("if the starter is killed, nothing is left running")


def main() -> None:
    file = sys.argv[1] if len(sys.argv) > 1 else "MMI.zip"
    if HALF is None:
        return both(file)
    original = Path(file).read_bytes()
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", GITHUB), Answer).serve_forever, daemon=True).start()

    def offer(number: str, change=None, digest: str | None = None) -> None:
        file = edition(original, number, change)
        offered.update(version=number, file=file, digest=digest or hashlib.sha256(file).hexdigest())

    def said(what: str) -> None:
        print(f"ok  {what}", flush=True)

    folder = Path(tempfile.mkdtemp(prefix="mmi-rehearsal-")).resolve()
    copy = Copy(folder, edition(original, "90.0.0"))
    trade = {"symbol": "AAPL", "day": "2025-03-03", "side": "buy", "shares": 3, "price": 240}
    trades = lambda: (ask("portfolio/copy") or b"").count(b"AAPL")  # noqa: E731
    try:
        copy.start()
        assert version() == "90.0.0" and ask("update")["why_not"] is None, ask("update")
        # Without a price there is nothing to check a trade against, so it is written straight into the file.
        ask("portfolio/trades", "POST", trade)
        assert trades() == 1, "the trade was not saved"
        said("a new user's copy starts, and says that it can update")

        (bad if HALF == "bad" else good)(copy, offer, said, trades, folder)
    except BaseException:
        seen = "\n".join([traceback.format_exc(), copy.log.read_text(errors="replace")[-3000:], f"{ask('update')}", f"{copy.state()}"])
        print(seen)
        if os.environ.get("GITHUB_ACTIONS"):  # shown on the page of the run, where the full log needs a sign-in
            print("::error title=Update rehearsal::" + seen.replace("%", "%25").replace("\r", "").replace("\n", "%0A"), flush=True)
        raise
    finally:
        copy.stop()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
