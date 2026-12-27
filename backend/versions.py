"""Which version of MMI to run. An update goes into a folder of its own beside the first one, and nothing is replaced:

    Monarch Market Intelligence/          the version that was downloaded, which also starts the others
        versions/current.json             the version to run instead
        versions/2.1.0/                   a whole copy, with its own packages

So switching and going back only change one small file. The first version keeps starting all later ones until the user
downloads MMI again, so what is written here has to keep working: the names above, `launch.py --serve`, and its codes.
Only Python's own library is used, because this runs before anything else.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path

HOME = Path(os.environ.get("MMI_HOME") or Path(__file__).resolve().parent.parent)
FOLDER = HOME / "versions"
CURRENT = FOLDER / "current.json"
READY = FOLDER / "ready"  # a version writes this once it answers
NUMBER = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")


def data_folder(root: Path, home: Path, platform: str, env: Mapping[str, str]) -> Path:
    """Where trades and notes are kept: outside a downloaded copy, so that a newer one can replace it."""
    if env.get("MMI_DATA"):
        return Path(env["MMI_DATA"])
    if (root / "data").is_dir() or (root / ".git").exists():
        return root / "data"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "MMI"
    if platform == "win32":
        return Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / "MMI"
    return Path(env.get("XDG_DATA_HOME") or home / ".local" / "share") / "mmi"


def parts(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def of(root: Path) -> str | None:
    """The version of a copy, or None if it is not a whole one."""
    try:
        found = tomllib.loads((root / "backend" / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    whole = (root / "backend" / "launch.py").is_file() and (root / "frontend" / "dist" / "index.html").is_file()
    return found if whole and isinstance(found, str) and NUMBER.fullmatch(found) else None


def python(root: Path) -> Path:
    return root / "backend" / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def state() -> dict:
    """`version` to run, the one `before` it, the `port` it had, and the last one that `failed` to start."""
    try:
        found = json.loads(CURRENT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = None
    return {"version": None, "before": None, "port": None, "failed": None} | (found if isinstance(found, dict) else {})


def save(**new) -> None:
    FOLDER.mkdir(exist_ok=True)
    part = CURRENT.with_suffix(".partial")
    part.write_text(json.dumps(state() | new), encoding="utf-8")
    part.replace(CURRENT)


def folder(version: str | None) -> Path | None:
    """Where a version is, if it is whole and newer than the one that was downloaded."""
    if not isinstance(version, str) or not NUMBER.fullmatch(version):
        return None
    root, first = FOLDER / version, of(HOME)
    good = of(root) == version and python(root).exists() and first and parts(version) > parts(first)
    return root if good else None


def current() -> Path:
    return folder(state()["version"]) or HOME


def go_back(failed: Path) -> None:
    """To the version before, or the one that was downloaded."""
    before = state()["before"]
    save(version=before if folder(before) and FOLDER / before != failed else None, before=None, failed=failed.name)


def tidy(keep: Path) -> None:
    """Delete updates that are neither running nor the one to go back to."""
    before = state()["before"]
    for path in FOLDER.iterdir() if FOLDER.is_dir() else ():
        if NUMBER.fullmatch(path.name) and path.is_dir() and not path.is_symlink():
            if path != keep and path.name != before:
                shutil.rmtree(path, ignore_errors=True)


def environment(**new: str) -> dict[str, str]:
    """For a program of another version: without the packages of this one."""
    out = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT")}
    out.pop("UV_PROJECT_ENVIRONMENT", None)
    return out | {"PYTHONUTF8": "1"} | new


def hand_over(script: str) -> None:
    """Let the version in use run this script instead, if that is another one."""
    here, root = Path(script).resolve().parent.parent, current()
    if os.environ.get("MMI_HOME") or here != HOME or root == HOME:
        return
    command = [str(python(root)), str(root / "backend" / Path(script).name), *sys.argv[1:]]
    sys.exit(subprocess.run(command, cwd=root / "backend", env=environment(MMI_HOME=str(HOME))).returncode)
