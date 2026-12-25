"""Sends watchlist alerts when the app is closed.

uv run python send_alerts.py             check once, and send anything new
uv run python send_alerts.py --test      send a test message
uv run python send_alerts.py --install   check every 15 minutes in the background (macOS)
uv run python send_alerts.py --uninstall stop the background checks
"""

import argparse
import logging
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

import versions

if __name__ == "__main__":
    versions.hand_over(__file__)  # after an update, its own copy of this script does the work

from app import alerts, feeds  # noqa: E402

LABEL = "com.monarch-market-intelligence.alerts"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
FEED = "Background alert check"
SETUP = "No alert channel is set up. Add the Telegram or email settings from .env.example to .env."


def job() -> dict:
    # The copy that was downloaded, which hands over to an update. Updates come and go.
    first = versions.HOME.resolve()
    script, own = first / "backend" / "send_alerts.py", versions.python(first)
    return {
        "Label": LABEL,
        "ProgramArguments": [str(own) if own.exists() else sys.executable, str(script), "--background"],
        "WorkingDirectory": str(script.parent),
        "StartInterval": 15 * 60,
        "RunAtLoad": True,
        "StandardOutPath": str(Path.home() / "Library" / "Logs" / "mmi-alerts.log"),
        "StandardErrorPath": str(Path.home() / "Library" / "Logs" / "mmi-alerts.log"),
    }


def last_check() -> str | None:
    return next((f["ok_at"] for f in feeds.status() if f["name"] == FEED), None)


def uninstall() -> None:
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    PLIST.unlink(missing_ok=True)


def install() -> None:
    if sys.platform != "darwin":
        sys.exit("This installs a macOS job. Elsewhere, run this script every 15 minutes with cron.")
    if not alerts.channels():
        sys.exit(SETUP)
    before = last_check()
    uninstall()
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(job()))
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST)], check=True)
    print("Installed. Waiting for the first check. If macOS asks for access to the folder, allow it.")
    for _ in range(90):
        time.sleep(1)
        if last_check() != before:
            print("Working. It checks every 15 minutes while this Mac is on and awake.")
            return
    print("The first check has not finished. Look in ~/Library/Logs/mmi-alerts.log for the reason.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    choice = parser.add_mutually_exclusive_group()
    for name in ("test", "install", "uninstall", "background"):
        choice.add_argument(f"--{name}", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.uninstall:
        uninstall()
        print("Background checks are off.")
        return
    if args.install:
        return install()
    if not alerts.channels():
        sys.exit(SETUP)
    if args.test:
        for name, send in alerts.channels().items():
            try:
                send("MMI: test alert", "Your Monarch Market Intelligence alerts are set up.")
                print(f"{name}: sent")
            except alerts.DeliveryFailed as exc:
                print(f"{name}: {exc}")
        return
    results = alerts.run()
    for name, result in results.items():
        print(f"{name}: {result}")
    if args.background:
        feeds.worked(FEED)
    if any(r.startswith("failed") for r in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
