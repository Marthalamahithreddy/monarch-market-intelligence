"""Starts MMI and opens it in the browser. "Start MMI" runs this, so that nobody needs to type a command.

uv run python launch.py             start in the background, or open the copy that is already running (background.py)
uv run python launch.py --window    start in this window, and stop when it is closed
uv run python launch.py --check     start, make sure that every part answers, and stop

This program only starts the version to use, which can be an update in a folder of its own. See versions.py.
"""

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import versions

ROOT = Path(__file__).resolve().parent.parent
PORTS = range(8000, 8010)
RESTART, BUSY = 75, 76  # how a version ends to be started again, or because every port is taken
SLOWEST = 300  # seconds an update has to answer before MMI goes back
PATIENCE = 30  # seconds a part may take to answer in a check, on a computer that is busy
# None of these asks the internet for anything, because a slow answer from there says nothing about MMI.
READS = ("portfolio/copy", "alerts/unseen", "reminders", "backups", "update")


def get(url: str, seconds: float = 3) -> bytes | None:
    try:
        # Straight to this computer, whatever proxy the computer uses for the internet.
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=seconds) as answer:
            return answer.read()
    except OSError:
        return None


def is_mmi(port: int) -> bool:
    try:
        return {"feeds", "sec"} <= set(json.loads(get(f"http://127.0.0.1:{port}/api/status") or b"{}"))
    except (ValueError, TypeError):
        return False


def free_port(first: int | None = None) -> socket.socket | None:
    for port in [first, *PORTS] if first in PORTS else PORTS:
        place = socket.socket()
        if sys.platform != "win32":  # there it would let two programs share a port
            place.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            place.bind(("127.0.0.1", port))
            return place
        except OSError:
            place.close()
    return None


def wait(url: str) -> bool:
    for _ in range(240):
        if get(f"{url}/api/status"):
            return True
        time.sleep(0.5)
    return False


def open_when_ready(url: str, again: bool) -> None:
    if not wait(url):
        return
    if os.environ.get("MMI_READY"):
        Path(os.environ["MMI_READY"]).write_text(url)
    if not os.environ.get("MMI_BACKGROUND"):
        print(f"\n  MMI is open in your browser at {url}\n  Keep this window open. Close it to stop MMI.\n", flush=True)
    # After an update, the page that is open finds the new version by itself.
    if not again and not os.environ.get("MMI_QUIET"):
        webbrowser.open(url)
    from app import update

    update.tidy()


def read_everything() -> None:
    """Read what the user saved, table by table. A price alert or a practice rule would ask Yahoo on its own page."""
    from app import (
        accounts,
        arrange,
        goals,
        journal,
        newreports,
        practice,
        pricealerts,
        regular,
        rivals,
        rules,
        screens,
        watchlist,
    )

    for read in (
        accounts.saved,
        arrange.saved,
        goals.saved,
        journal.saved,
        practice.account,
        practice.orders,
        regular.saved,
        rivals.saved,
    ):
        read()
    for read in (newreports.rules, pricealerts.waiting, rules.saved, screens.saved, watchlist.saved):
        read()


def fault(url: str) -> str | None:
    """What does not work in the version that runs at this address."""
    if not wait(url):
        return "it does not answer"
    if b"<div id=" not in (get(url, PATIENCE) or b""):
        return "its pages are missing"
    if silent := [path for path in READS if get(f"{url}/api/{path}", PATIENCE) is None]:
        return f"no answer from {', '.join(silent)}"
    try:
        read_everything()
    except Exception as exc:
        return f"saved data could not be read: {exc!r}"
    return None


def check(url: str, server) -> None:
    """For the automatic tests, and for an update that is tried on a copy of the user's data: every part answers."""
    wrong = fault(url)
    good = wrong is None
    print("Check passed." if good else f"Check failed: {wrong}.", flush=True)
    server.should_exit = True
    if not good:
        os._exit(1)


def stop_with(starter: int) -> None:
    """End when the program that started this one ends, even if it was killed. Its side of the pipe closes then."""
    while os.read(starter, 1):
        pass
    os._exit(0)


def serve(args: argparse.Namespace) -> None:
    """Run this version, in this process."""
    place = free_port(args.port)
    if not place:
        print("MMI could not start, because other programs use ports 8000 to 8009. Restart the computer and try again.")
        sys.exit(BUSY)
    url = f"http://127.0.0.1:{place.getsockname()[1]}"
    print("  Starting Monarch Market Intelligence. The first time takes a minute.", flush=True)

    import uvicorn

    from app import stopping, update
    from app.main import app

    # Without settings of its own, uvicorn writes what goes wrong where MMI does, which leaves out the user's keys.
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", log_config=None, timeout_graceful_shutdown=3))
    again, over = threading.Event(), threading.Event()

    def restart() -> None:
        again.set()
        server.should_exit = True

    def stop() -> None:
        over.set()
        server.should_exit = True

    stopping.stop = stop
    if args.watched:
        update.restart, update.port = restart, place.getsockname()[1]
        threading.Thread(target=stop_with, args=(0,), daemon=True).start()
    job = (check, (url, server)) if args.check else (open_when_ready, (url, args.again))
    threading.Thread(target=job[0], args=job[1], daemon=True).start()

    async def answer() -> None:
        await server.serve(sockets=[place])
        if args.check or again.is_set() or over.is_set():
            # Now. Python would first wait for every download that is still going on, for minutes on a slow internet.
            os._exit(RESTART if again.is_set() else 0)

    asyncio.run(answer(), loop_factory=server.config.get_loop_factory())


def run(root: Path, options: list[str]) -> tuple[int, bool]:
    """Run one version until it ends. Also says whether it ever answered."""
    new = root != versions.HOME
    extra = {"MMI_HOME": str(versions.HOME)}
    if new:
        versions.READY.unlink(missing_ok=True)
        extra["MMI_READY"] = str(versions.READY)
    command = [str(versions.python(root)) if new else sys.executable, "launch.py", "--serve", "--watched", *options]
    env = versions.environment(**extra)
    child = subprocess.Popen(command, cwd=root / "backend", env=env, stdin=subprocess.PIPE)
    try:
        deadline = time.monotonic() + SLOWEST
        while new and "--check" not in options and not versions.READY.exists() and child.poll() is None:
            if time.monotonic() > deadline:
                child.kill()
            time.sleep(0.2)
        return child.wait(), not new or versions.READY.exists()
    except KeyboardInterrupt:
        try:
            child.wait(10)
        except subprocess.TimeoutExpired:
            child.kill()
        return 0, True


def keep_running(options: list[str]) -> int:
    """Run the newest version. Switch when it asks for that, and go back if an update does not start."""
    root, extra = versions.current(), []
    while True:
        try:
            code, answered = run(root, [*options, *extra])
        except OSError as exc:  # its Python is gone, for example
            print(f"  {exc}", flush=True)
            code, answered = 1, False
        if code != RESTART:
            if code in (0, BUSY) or answered or root == versions.HOME:
                return code
            print(f"\n  Version {root.name} did not start, so MMI goes back to the one before.\n", flush=True)
            versions.go_back(root)
        root, port = versions.current(), versions.state()["port"]
        extra = ["--again", *(["--port", str(port)] if port in PORTS else [])] if code == RESTART or extra else []


def in_background() -> int:
    """What a double-click on Start MMI does. The window it opened is no longer needed afterwards."""
    import background
    import icon
    import installed

    url, problem = background.start(say=lambda text: print(f"  {text}", flush=True))
    if problem:
        print(f"\n  MMI could not start. {problem}")
        return 1
    print(f"\n  MMI is open in your browser at {url}")
    if said := icon.on_first_start(only_way=installed.here()):
        print(f"  {said}")
    installed.lead_here()
    print("  You can close this window. To stop MMI, open its Settings, then Starting and stopping.\n", flush=True)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--window", action="store_true")
    for name in ("serve", "watched", "again"):  # how one version is started by another
        parser.add_argument(f"--{name}", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        sys.exit("The web pages are missing from this copy. Download MMI.zip from the project's releases page instead.")
    if args.serve:
        return serve(args)
    if not (args.check or args.window or os.environ.get("MMI_BACKGROUND")):
        sys.exit(in_background())
    running = None if args.check else next((p for p in PORTS if is_mmi(p)), None)
    if running:
        print("MMI is already running. Opening it.")
        webbrowser.open(f"http://127.0.0.1:{running}")
        return
    sys.exit(keep_running(["--check"] if args.check else []))


if __name__ == "__main__":
    main()
