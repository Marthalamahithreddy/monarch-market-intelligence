"""Puts a newer MMI beside this one when the user asks for it, and starts it. Nothing here is replaced or deleted.

The new version is only switched to after the user's data was backed up, the download matched the fingerprint that
GitHub gives, its packages were set up, and it started and read a copy of the user's data. If it still does not start,
launch.py goes back to this one.
"""

import hashlib
import io
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import requests

import versions

from . import backup
from .config import ROOT

log = logging.getLogger(__name__)
LATEST = "https://api.github.com/repos/Marthalamahithreddy/monarch-market-intelligence/releases/latest"
FILE = "MMI.zip"
INSIDE = "Monarch Market Intelligence"  # the one folder in the download
BIGGEST = 50_000_000  # bytes, packed and unpacked
MOST = 5_000  # files
ROOM = 800_000_000  # bytes that must be free
SECRETS = ("SEC_IDENTITY", "ALERT_EMAIL", "ALPHA_VANTAGE_KEY", "SMTP_", "TELEGRAM_")
STEPS = ("backup", "download", "packages", "trial", "restart")

restart: Callable[[], None] | None = None  # set by launch.py, which can start another version
port: int | None = None
_lock = threading.Lock()
_folders = threading.Lock()  # held while versions are added or deleted
_now: dict = {"step": None, "problem": None}


class CannotUpdate(Exception):
    """The message is safe to show. Nothing was changed."""


def _uv() -> str | None:
    """uv tells the programs it runs where it is."""
    own = versions.HOME / ".tools" / ("uv.exe" if sys.platform == "win32" else "uv")
    for given in (os.environ.get("UV"), versions.state().get("uv")):  # the icon remembers it, see icon.py
        if isinstance(given, str) and Path(given).is_file():
            return given
    return str(own) if own.is_file() else shutil.which("uv")


def why_not() -> str | None:
    """Why this copy cannot update itself. None if it can."""
    if (versions.HOME / ".git").exists():
        return "This copy was made with git, so update it with git pull."
    if restart is None:
        return "Start MMI with its Start MMI file to update from here."
    if not os.access(versions.HOME, os.W_OK):
        return "MMI may not write in its own folder. Move the folder to your home folder, or download the new version."
    if not _uv():
        return "uv, the tool that sets up MMI, was not found. Download the new version instead."
    return None


def going() -> bool:
    return _lock.locked()


def view() -> dict:
    return {**_now, "why_not": why_not(), "failed": versions.state()["failed"]}


# --- The steps ----------------------------------------------------------------------------------------


def _release() -> tuple[str, str, str]:
    """The newest version, where its file is and the file's SHA-256."""
    try:
        answer = requests.get(LATEST, timeout=20, headers={"User-Agent": "MMI"})
        answer.raise_for_status()
        found = answer.json()
        version = found["tag_name"].removeprefix("v")
        (file,) = (a for a in found["assets"] if a["name"] == FILE)
        url, (kind, digest) = file["browser_download_url"], file["digest"].split(":")
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CannotUpdate("GitHub did not give the new version. Try again later.") from exc
    if not versions.NUMBER.fullmatch(version) or kind != "sha256" or len(digest) != 64:
        raise CannotUpdate("GitHub's answer was not as expected. Download the new version from its page instead.")
    if versions.parts(version) <= versions.parts(backup.version()):
        raise CannotUpdate("You already have the newest version.")
    return version, url, digest


def _download(url: str, digest: str) -> bytes:
    out = bytearray()
    try:
        with requests.get(url, timeout=30, stream=True, headers={"User-Agent": "MMI"}) as answer:
            answer.raise_for_status()
            for piece in answer.iter_content(65536):
                out += piece
                if len(out) > BIGGEST:
                    raise CannotUpdate("The download is larger than it should be.")
    except requests.RequestException as exc:
        raise CannotUpdate("The download failed. Check your internet connection and try again.") from exc
    if hashlib.sha256(out).hexdigest() != digest:
        raise CannotUpdate("The download was damaged on its way. Try again.")
    return bytes(out)


def _unpack(content: bytes, version: str) -> Path:
    """Into its own folder. A file that would land anywhere else is refused before anything is written."""
    wrong = CannotUpdate("The download is not a whole copy of MMI.")
    root = versions.FOLDER / version
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            if len(files) > MOST or sum(i.file_size for i in files) > BIGGEST:
                raise wrong
            for i in files:
                parts = PurePosixPath(i.filename).parts
                strange = "\\" in i.filename or ":" in i.filename or stat.S_ISLNK(i.external_attr >> 16)
                if len(parts) < 2 or parts[0] != INSIDE or ".." in parts or strange:
                    raise wrong
            shutil.rmtree(root, ignore_errors=True)  # what an update that was cut short left
            for i in files:
                to = root.joinpath(*PurePosixPath(i.filename).parts[1:])
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(z.read(i))
    except (zipfile.BadZipFile, ValueError, RuntimeError) as exc:
        raise wrong from exc
    if versions.of(root) != version:
        raise wrong
    return root


def _uv_folders(uv: str) -> dict[str, str]:
    """The uv that Start MMI got keeps everything in MMI's own folder. See there."""
    own = versions.HOME / ".tools"
    if Path(uv).parent != own or not (own / "python").is_dir():
        return {}
    return {"UV_CACHE_DIR": str(own / "cache"), "UV_PYTHON_INSTALL_DIR": str(own / "python")}


def _run(command: list[str], root: Path, env: dict[str, str], seconds: int, problem: str) -> None:
    # An input of its own: launch.py is reading MMI's, and on Windows a program that shares it hangs at its start.
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run(
            command,
            cwd=root / "backend",
            env=env,
            timeout=seconds,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            **quiet,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("%s %s", problem, exc)
        raise CannotUpdate(problem) from exc
    if done.returncode:
        log.warning("%s\n%s", problem, (done.stdout + done.stderr)[-3000:])
        raise CannotUpdate(problem)


def _without_secrets(**new: str) -> dict[str, str]:
    """The trial must not send alerts or use anyone's keys."""
    return {k: v for k, v in versions.environment(**new).items() if not k.startswith(SECRETS)}


def _packages(root: Path) -> None:
    problem = "The new version's packages could not be set up. Check your internet connection and try again."
    uv = _uv() or "uv"
    _run([uv, "sync", "--locked", "--no-dev"], root, _without_secrets(**_uv_folders(uv)), 1200, problem)


def _trial(root: Path) -> None:
    """Start the new version on a copy of the user's data, in a folder that is deleted afterwards."""
    with tempfile.TemporaryDirectory(prefix="mmi-trial-", ignore_cleanup_errors=True) as folder:
        for name, data in backup.snapshot().items():
            (Path(folder) / name).write_bytes(data)
        env = _without_secrets(MMI_DATA=folder, MMI_HOME=folder)
        env.pop("MMI_READY", None)
        problem = "The new version did not start on this computer, so you keep this one."
        _run([str(versions.python(root)), "launch.py", "--serve", "--check"], root, env, 300, problem)


def _update() -> None:
    version, url, digest = _release()
    if shutil.disk_usage(versions.HOME).free < ROOM:
        raise CannotUpdate("There is too little free space on this computer. An update needs 800 MB for a moment.")
    _now["step"] = "backup"
    backup.before("updating MMI")
    _now["step"] = "download"
    root = _unpack(_download(url, digest), version)
    try:
        _now["step"] = "packages"
        _packages(root)
        _now["step"] = "trial"
        _trial(root)
    except CannotUpdate:
        shutil.rmtree(root, ignore_errors=True)
        raise
    _now["step"] = "restart"
    mine = None if versions.HOME == ROOT else backup.version()
    versions.save(version=version, before=mine, port=port, failed=None)
    restart()


def _work() -> None:
    try:
        with _folders:  # waits until old versions are deleted
            _update()
    except (CannotUpdate, backup.BackupFailed) as exc:
        _now.update(step=None, problem=str(exc))
    except Exception:
        log.warning("The update failed", exc_info=True)
        _now.update(step=None, problem="The update failed, and nothing was changed. Try again later.")
    finally:
        _lock.release()


def tidy() -> None:
    """Delete old versions, except while an update adds one. Then the next start does it."""
    if _folders.acquire(blocking=False):
        try:
            versions.tidy(ROOT)
        finally:
            _folders.release()


def start() -> None:
    """In the background, one at a time. `view` says how far it is."""
    if reason := why_not():
        raise CannotUpdate(reason)
    if not _lock.acquire(blocking=False):
        return
    _now.update(step="download", problem=None)
    threading.Thread(target=_work, daemon=True).start()
