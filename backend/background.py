"""Starts MMI without a window, opens it in the browser, and stops it. The icon, Start MMI and `mmi start` all use it.

python background.py             start MMI, or open the one that is running
python background.py --quiet     the same without opening the browser, for when the user signs in

MMI then runs on its own, so closing the browser or the terminal window does not end it. What it says goes into the
file mmi.log beside the user's data. The copy that was downloaded still starts the version to use and goes back if an
update fails, as described in versions.py. Only Python's own library is used, because this runs before anything else.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import launch
import versions

LONGEST = 700  # seconds. An update that does not answer gets 300, and then the version before it starts
STOPPING = 20  # seconds
PORTS_TAKEN = "Other programs use ports 8000 to 8009. Restart the computer and try again."


def folder() -> Path:
    out = versions.data_folder(versions.HOME, Path.home(), sys.platform, os.environ)
    out.mkdir(parents=True, exist_ok=True)
    return out


def log_file() -> Path:
    return folder() / "mmi.log"


def running() -> str | None:
    """The address of the MMI that runs on this computer. All ports at once, because Windows is slow to say no."""
    with ThreadPoolExecutor(len(launch.PORTS)) as pool:
        found = zip(launch.PORTS, pool.map(launch.is_mmi, launch.PORTS), strict=True)
        return next((f"http://127.0.0.1:{port}" for port, yes in found if yes), None)


def ask(url: str, path: str) -> dict:
    try:
        found = json.loads(launch.get(f"{url}/api/{path}") or b"{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def is_older(url: str) -> bool:
    """Whether the MMI at this address is older than the one that would start now."""
    theirs, mine = ask(url, "newer").get("version"), versions.of(versions.current())
    known = isinstance(theirs, str) and versions.NUMBER.fullmatch(theirs) and mine
    return bool(known and versions.parts(theirs) < versions.parts(mine))


def stop(url: str) -> str | None:
    """Ask it to stop, and wait until it has. Returns what went wrong."""
    old = "It was started in a window, or by an older version. Close that window to stop it."
    request = urllib.request.Request(f"{url}/api/stop", method="POST")
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10):
            pass
    except urllib.error.HTTPError as exc:
        said = None
        with contextlib.suppress(ValueError, AttributeError):
            said = json.load(exc).get("detail")
        return said if isinstance(said, str) and exc.code == 409 else old
    except OSError:
        pass  # it may have stopped before its answer was out
    end = time.monotonic() + STOPPING
    while time.monotonic() < end:
        if launch.get(f"{url}/api/status") is None:
            return None
        time.sleep(0.2)
    return "MMI did not stop in time. Try again in a moment."


@contextlib.contextmanager
def alone():
    """One start at a time, so that a second click on the icon waits for the first and does not start another MMI.

    The computer lets go of the lock by itself if this program ends in any way.
    """
    with (folder() / "starting.lock").open("a+b") as file:
        if sys.platform == "win32":
            import msvcrt

            file.seek(0)
            while True:
                try:
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.3)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def begin(quiet: bool) -> subprocess.Popen:
    """The copy that was downloaded, in the background and out of reach of the window or icon that started it."""
    env = versions.environment(MMI_BACKGROUND="1", **({"MMI_QUIET": "1"} if quiet else {}))
    for name in ("MMI_HOME", "MMI_READY", *(() if quiet else ("MMI_QUIET",))):
        env.pop(name, None)
    own = versions.python(versions.HOME)
    command = [str(own if own.exists() else sys.executable), "launch.py"]
    place = versions.HOME / "backend"
    path = log_file()
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)  # it only tells about this start
    out = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    options = {"cwd": place, "env": env, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": subprocess.STDOUT}
    try:
        if sys.platform != "win32":
            return subprocess.Popen(command, start_new_session=True, **options)
        # A console that nobody sees, which the versions it starts then share.
        hidden = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            return subprocess.Popen(command, creationflags=hidden | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
        except OSError:  # the program that started this one keeps all of its own together
            return subprocess.Popen(command, creationflags=hidden, **options)
    finally:
        os.close(out)


def why(code: int) -> str:
    """Why it ended before it answered, for the user."""
    if code == launch.BUSY:
        return PORTS_TAKEN
    try:
        lines = log_file().read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        lines = []
    last = next((line.strip() for line in reversed(lines) if line.strip()), "It gave no reason.")
    return f"{last[:300]}\n\nMore is in {log_file()}"


def start(quiet: bool = False, say=lambda text: None) -> tuple[str | None, str | None]:
    """The address MMI is open at, and what went wrong if it is not."""
    with alone():
        url = running()
        if url and is_older(url):
            say("An older MMI is running. Stopping it first.")
            if stop(url) is None:
                url = running()
            else:
                say("It could not be stopped. Close its window, and then start this one again.")
        if url:
            if not quiet:
                webbrowser.open(url)
            return url, None
        say("Starting Monarch Market Intelligence. The first time takes a minute.")
        child = begin(quiet)
        end = time.monotonic() + LONGEST
        while time.monotonic() < end:
            if url := running():
                return url, None  # it opens the browser itself
            if (code := child.poll()) is not None:
                return None, why(code)
            time.sleep(0.4)
        return None, f"MMI is taking very long to start. What it says is in {log_file()}"


def tell(problem: str) -> None:
    """In a small window, because the icon has no other place to say something."""
    title = "MMI could not start"
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, problem, title, 0x10)
        return
    script = ["on run argv", "display alert (item 1 of argv) message (item 2 of argv)", "end run"]
    ways = {
        "osascript": [*(part for line in script for part in ("-e", line)), title, problem],
        "zenity": ["--error", "--no-markup", f"--title={title}", f"--text={problem}"],
        "notify-send": [title, problem],
    }
    for name, options in ways.items():
        if program := shutil.which(name):
            subprocess.run([program, *options], capture_output=True)
            return


def main() -> None:
    quiet = "--quiet" in sys.argv[1:]
    try:
        _, problem = start(quiet)
    except OSError as exc:
        problem = str(exc)
    if problem:
        if not quiet:
            tell(problem)
        sys.exit(1)


if __name__ == "__main__":
    main()
