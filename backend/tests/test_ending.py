"""How a version ends: at once, also while it still waits for an answer from the internet."""

import os
import subprocess
import sys

import pytest

import launch

# What `launch.py --serve` runs, with a download that takes far too long. The web pages may be missing.
SLOW = """
import argparse, sys, threading, time
from app import main
import launch

async def slow_job():
    await main.asyncio.to_thread(time.sleep, 60)

main.load_names = slow_job
for name in ("every_15_minutes", "watch_prices", "keep_reports_ready", "look_for_newer"):
    setattr(main, name, main.save_space)
launch.webbrowser.open = print
launch.PORTS = range(8160, 8170)
if "--watched" in sys.argv:
    def restart_soon():
        from app import update
        while update.restart is None:
            time.sleep(0.1)
        launch.wait(f"http://127.0.0.1:{update.port}")
        update.restart()
    threading.Thread(target=restart_soon, daemon=True).start()
launch.fault = lambda url: None if launch.wait(url) else "it does not answer"
check, watched = ("--" + name in sys.argv for name in ("check", "watched"))
launch.serve(argparse.Namespace(check=check, watched=watched, again=True, port=None))
"""


@pytest.mark.parametrize(("how", "code"), [("--check", 0), ("--watched", launch.RESTART)])
def test_a_slow_internet_does_not_hold_up_the_end(tmp_path, how, code):
    """An update waited for this for minutes, in its trial and again when the new version should start."""
    secret = ("TELEGRAM", "SMTP", "ALERT", "ALPHA", "SEC_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(secret)}
    env |= {"MMI_DATA": str(tmp_path), "MMI_HOME": str(tmp_path), "PYTHONPATH": str(launch.ROOT / "backend")}
    command = [sys.executable, "-c", SLOW, how]
    with subprocess.Popen(command, cwd=tmp_path, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as runs:
        try:
            assert runs.wait(30) == code
        finally:
            runs.kill()
