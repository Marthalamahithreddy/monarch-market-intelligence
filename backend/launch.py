"""Starts MMI and opens it in the browser. "Start MMI" runs this, so that nobody needs to type a command.

uv run python launch.py             start, or open the copy that is already running
uv run python launch.py --check     start, make sure that every part answers, and stop
"""

import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTS = range(8000, 8010)


def get(url: str) -> bytes | None:
    try:
        # Straight to this computer, whatever proxy the computer uses for the internet.
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=3) as answer:
            return answer.read()
    except OSError:
        return None


def is_mmi(port: int) -> bool:
    try:
        return {"feeds", "sec"} <= set(json.loads(get(f"http://127.0.0.1:{port}/api/status") or b"{}"))
    except (ValueError, TypeError):
        return False


def free_port() -> socket.socket | None:
    for port in PORTS:
        place = socket.socket()
        if sys.platform != "win32":  # there it would let two programs share a port
            place.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            place.bind(("127.0.0.1", port))
            return place
        except OSError:
            place.close()
    return None


def open_when_ready(url: str) -> None:
    for _ in range(240):
        if get(f"{url}/api/status"):
            print(
                f"\n  MMI is open in your browser at {url}\n  Keep this window open. Close it to stop MMI.\n",
                flush=True,
            )
            webbrowser.open(url)
            return
        time.sleep(0.5)


def check(url: str, server) -> None:
    """For the automatic tests on Mac and Windows: the page and the API both answer."""
    for _ in range(240):
        if get(f"{url}/api/status"):
            break
        time.sleep(0.5)
    good = b"<div id=" in (get(url) or b"") and is_mmi(int(url.rsplit(":", 1)[1]))
    print("Check passed." if good else "Check failed.", flush=True)
    server.should_exit = True
    if not good:
        os._exit(1)


def main() -> None:
    checking = "--check" in sys.argv
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        sys.exit("The web pages are missing from this copy. Download MMI.zip from the project's releases page instead.")
    running = None if checking else next((p for p in PORTS if is_mmi(p)), None)
    if running:
        print("MMI is already running. Opening it.")
        webbrowser.open(f"http://127.0.0.1:{running}")
        return
    place = free_port()
    if not place:
        sys.exit(
            "MMI could not start, because other programs use ports 8000 to 8009. Restart the computer and try again."
        )
    url = f"http://127.0.0.1:{place.getsockname()[1]}"
    print("  Starting Monarch Market Intelligence. The first time takes a minute.", flush=True)

    import uvicorn

    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    threading.Thread(
        target=check if checking else open_when_ready, args=(url, server) if checking else (url,), daemon=True
    ).start()
    server.run(sockets=[place])


if __name__ == "__main__":
    main()
