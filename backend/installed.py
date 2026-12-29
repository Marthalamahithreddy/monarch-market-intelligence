"""MMI in its own place: `program`, in the folder that also holds the user's data. "Start MMI.command" puts it there.

Nothing asks the user to keep a downloaded folder then, and a Mac does not ask whether MMI may open their Downloads.
What an earlier copy left elsewhere is led here, and MMI can take itself away again without touching the user's data.
Only Python's own library is used, as in versions.py.

python installed.py --stop                             stop the installed copy, before a newer one takes its place
python installed.py --remove http://127.0.0.1:8000     stop the MMI at this address, and remove the installed copy
"""

import contextlib
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import background
import icon
import launch
import shortcut
import versions

REFUSED = 3  # how --stop ends when MMI goes on, as "Start MMI.command" knows
ALERTS = "com.monarch-market-intelligence.alerts"  # the job that send_alerts.py makes on a Mac


class Cannot(Exception):
    """The message is safe to show. Nothing was changed."""


def data() -> Path:
    """Where the user's data is, also if this copy was told to use another folder."""
    return versions.data_folder(versions.HOME, Path.home(), sys.platform, os.environ)


def place() -> Path:
    """As in "Start MMI.command"."""
    usual = {k: v for k, v in os.environ.items() if k != "MMI_DATA"}
    return versions.data_folder(Path("/nowhere"), Path.home(), sys.platform, usual) / "program"


def here() -> bool:
    if sys.platform == "win32" or place().is_symlink():
        return False
    return place().is_dir() and versions.HOME.resolve() == place().resolve()


# --- Leading here -------------------------------------------------------------------------------------


def _alerts_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{ALERTS}.plist"


def _launchctl(*words: str) -> None:
    subprocess.run(["launchctl", *words], capture_output=True, timeout=30)


def _lead_alerts() -> None:
    """The background check that send_alerts.py set up from a folder the user may delete now."""
    file = _alerts_file()
    if sys.platform != "darwin" or not file.is_file():
        return
    job = plistlib.loads(file.read_bytes())
    script = versions.HOME / "backend" / "send_alerts.py"
    if job["ProgramArguments"][1] == str(script) or not script.is_file():
        return
    job["ProgramArguments"][:2] = [str(versions.python(versions.HOME)), str(script)]
    job["WorkingDirectory"] = str(script.parent)
    file.write_bytes(plistlib.dumps(job))
    _launchctl("bootout", f"gui/{os.getuid()}/{ALERTS}")
    _launchctl("bootstrap", f"gui/{os.getuid()}", str(file))


def lead_here() -> None:
    """The mmi command and the background check, if the user had set them up from another folder."""
    if not here():
        return
    with contextlib.suppress(OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
        _lead_alerts()
    with contextlib.suppress(shortcut.Cannot, OSError):
        ours = shortcut.MADE in shortcut.place().read_text(encoding="utf-8", errors="replace")
        if ours and not shortcut.installed():
            shortcut.add()


# --- Stopping it --------------------------------------------------------------------------------------


def stop() -> str | None:
    """Only the installed copy of this user, and not one that was made with git. Returns what went wrong.

    It has to end before its files change. It would read the new ones, and take itself for the new version.
    """
    for port in launch.PORTS:
        url = f"http://127.0.0.1:{port}"
        if launch.is_mmi(port):
            its = background.ask(url, "opening")
            if its.get("installed") and its.get("data") == str(data()) and (problem := background.stop(url)):
                return problem
    return None


# --- Removing it --------------------------------------------------------------------------------------


def begin_removing(url: str) -> None:
    """In a program of its own, because MMI cannot delete itself while it runs."""
    if not here():
        raise Cannot("This copy is in a folder of yours. Remove its icon, stop MMI, and delete that folder.")
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--remove", url],
        cwd=Path.home(),
        env=versions.environment(MMI_HOME=str(versions.HOME)),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def remove(url: str) -> None:
    if not here() or background.stop(url):
        return
    time.sleep(4)  # it answers no more, but may still be finishing what it was at
    # Another copy, such as one made with git, may have these by now.
    for mine, take_away in (
        (icon.installed, icon.remove),
        (lambda: icon.signs_in() and not icon.place().exists(), lambda: icon.set_sign_in(False)),
        (shortcut.installed, shortcut.remove),
    ):
        with contextlib.suppress(icon.Cannot, shortcut.Cannot, OSError):
            if mine():
                take_away()
    if sys.platform == "darwin" and _alerts_file().is_file():
        _launchctl("bootout", f"gui/{os.getuid()}/{ALERTS}")
        _alerts_file().unlink(missing_ok=True)
    for name in ("mmi.log", "starting.lock"):
        (data() / name).unlink(missing_ok=True)
    # The last thing, because this program's own Python can be in there.
    shutil.rmtree(place(), ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--stop"]:
        if said := stop():
            print(f"  {said}")
            sys.exit(REFUSED)
    elif sys.argv[1:2] == ["--remove"]:
        remove(sys.argv[2])
