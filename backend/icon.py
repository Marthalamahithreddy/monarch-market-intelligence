"""Gives MMI an icon like any other app, and starts it when the user signs in, if they want that.

    a Mac     ~/Applications/MMI.app                      ~/Library/LaunchAgents/<ID>.plist
    Windows   MMI in the Start menu                       MMI in the Startup folder
    Linux     ~/.local/share/applications/mmi.desktop     ~/.config/autostart/mmi.desktop

All of these are small files of this user only, which lead to the folder that was downloaded. They are made here and not
downloaded, so no computer warns about them. Nothing that MMI did not make is changed or deleted. Only Python's own
library is used, as in versions.py.
"""

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import versions

MADE = "Made by MMI (Monarch Market Intelligence)."
ID = "io.github.marthalamahithreddy.mmi"
ABOUT = "Monarch Market Intelligence"
GONE = "MMI is no longer in the folder it was in. Open that folder and double-click Start MMI once."
# macOS asks the user once before a program may read their Desktop, Documents or Downloads folder.
DENIED = (
    "Your Mac does not let MMI open its own folder. Open System Settings, then Privacy & Security, then Files and "
    "Folders, and allow it for MMI."
)
ICONS = Path(__file__).resolve().parent / "app" / "icons"
# The downloaded copy knows which version to run. That one may be newer, so it is asked anew each time.
OPEN = f'''"""{MADE} The icon runs this. It starts the version in use."""

import os
import runpy
import sys
from pathlib import Path

home = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(home / "backend"))
import versions

part = versions.current() / "backend" / "background.py"
if part.is_file():
    os.environ["MMI_HOME"] = str(home)
    del sys.modules["versions"]
else:  # MMI went back to a version from before there was an icon
    part = home / "backend" / "launch.py"
    sys.argv[1:] = []
    os.chdir(part.parent)
sys.path[0] = str(part.parent)
runpy.run_path(str(part), run_name="__main__")
'''
SHORTCUT = (
    "$ErrorActionPreference='Stop';$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:MMI_AT);"
    "$s.TargetPath=$env:MMI_RUN;$s.Arguments=$env:MMI_WITH;$s.WorkingDirectory=$env:MMI_IN;"
    "$s.IconLocation=$env:MMI_ICON;$s.Description=$env:MMI_ABOUT;$s.Save()"
)


class Cannot(Exception):
    """The message is safe to show."""


# --- Where things are ---------------------------------------------------------------------------------


def _folder(name: str, *otherwise: str) -> Path:
    return Path(os.environ.get(name) or Path.home().joinpath(*otherwise))


def place() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Applications" / "MMI.app"
    if sys.platform == "win32":
        return _folder("APPDATA", "AppData", "Roaming") / "Microsoft/Windows/Start Menu/Programs/MMI.lnk"
    return _folder("XDG_DATA_HOME", ".local", "share") / "applications" / "mmi.desktop"


def sign_in_place() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{ID}.plist"
    if sys.platform == "win32":
        return place().parent / "Startup" / "MMI.lnk"
    return _folder("XDG_CONFIG_HOME", ".config") / "autostart" / "mmi.desktop"


def opener() -> Path:
    """In the folder of updates, because the copy that was downloaded may be from before there was an icon."""
    return versions.FOLDER / "open.py"


def picture() -> Path:
    """A copy, because the version that made the icon is deleted some updates later."""
    return versions.FOLDER / ("MMI.ico" if sys.platform == "win32" else "MMI.png")


def python() -> Path:
    own = versions.python(versions.HOME)
    if sys.platform == "win32":
        own = own.with_name("pythonw.exe")  # the one that opens no window
    return own if own.exists() else Path(sys.executable)


# --- What they hold -----------------------------------------------------------------------------------


def _script() -> str:
    def alert(text: str) -> str:
        say = shlex.quote(f'display alert "MMI could not start" message "{text}"')
        return f'  [ "$1" = --quiet ] || osascript -e {say} >/dev/null\n  exit 1\n'

    return (
        f"#!/bin/sh\n# {MADE}\npython={shlex.quote(str(python()))}\nopen={shlex.quote(str(opener()))}\n"
        f'if [ ! -e "$python" ] || [ ! -e "$open" ]; then\n{alert(GONE)}fi\n'
        f'if ! head -c 1 "$open" >/dev/null 2>&1; then\n{alert(DENIED)}fi\n'
        'exec "$python" -I -X utf8 "$open" "$@"\n'
    )


def _info() -> bytes:
    return plistlib.dumps(
        {
            "CFBundleIdentifier": ID,
            "CFBundleName": "MMI",
            "CFBundleDisplayName": "MMI",
            "CFBundleGetInfoString": ABOUT,
            "CFBundleExecutable": "MMI",
            "CFBundleIconFile": "MMI",
            "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": "1.0",
            "CFBundleVersion": "1",
            "LSApplicationCategoryType": "public.app-category.finance",
            "LSMinimumSystemVersion": "11.0",
            "LSUIElement": True,  # it only starts MMI, so it needs no place in the Dock while it runs
            "LSArchitecturePriority": ["arm64"],  # or macOS offers to install Rosetta for a script
        }
    )


def _agent() -> bytes:
    command = ["/usr/bin/open", "-g", str(place()), "--args", "--quiet"]
    about = {"Label": ID, "ProgramArguments": command, "RunAtLoad": True, "AssociatedBundleIdentifiers": [ID]}
    return plistlib.dumps(about)


def _entry(quiet: bool) -> str:
    def quoted(text: str) -> str:
        for sign in ("\\", '"', "`", "$"):
            text = text.replace(sign, "\\" + sign)
        # The file's own rules take away one more layer of backslashes.
        return '"' + text.replace("\\", "\\\\").replace("%", "%%") + '"'

    command = f"{quoted(str(python()))} -I -X utf8 {quoted(str(opener()))}" + (" --quiet" if quiet else "")
    icon = str(picture()).replace("\\", "\\\\")
    return (
        f"[Desktop Entry]\n# {MADE}\nType=Application\nName=MMI\nGenericName={ABOUT}\nComment=Research US stocks\n"
        f"Exec={command}\nIcon={icon}\nTerminal=false\nCategories=Office;Finance;\nKeywords=stocks;portfolio;Monarch;\n"
    )


def _is_ours(path: Path) -> bool:
    try:
        if path.is_symlink():
            return False
        if path.suffix == ".app":
            return plistlib.loads((path / "Contents" / "Info.plist").read_bytes()).get("CFBundleIdentifier") == ID
        found = path.read_bytes()
    except (OSError, ValueError, plistlib.InvalidFileException, AttributeError):
        return False
    # Windows keeps the description of a shortcut in letters of two bytes.
    return any(mark in found for mark in (MADE.encode(), MADE.encode("utf-16-le"), ID.encode()))


def _leads_here(path: Path) -> bool:
    """Not to another copy of MMI, such as one that was downloaded earlier."""
    try:
        if path.suffix == ".app":
            return (path / "Contents" / "MacOS" / "MMI").read_text(encoding="utf-8") == _script()
        if path.suffix == ".lnk":
            return str(opener()).encode("utf-16-le") in path.read_bytes()
        return path.read_bytes() == (_agent() if path.suffix == ".plist" else _entry(path == sign_in_place()).encode())
    except OSError:
        return False


def installed() -> bool:
    return _is_ours(place()) and _leads_here(place()) and opener().is_file()


def signs_in() -> bool:
    return _is_ours(sign_in_place()) and _leads_here(sign_in_place())


# --- Making and removing them -------------------------------------------------------------------------


def _exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _check_free(path: Path) -> None:
    if _exists(path) and not _is_ours(path):
        raise Cannot(f"There is already another {path.name} at {path}, so nothing was changed.")


def _delete(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def _shortcut(path: Path, quiet: bool) -> None:
    about = {
        "MMI_AT": str(path), "MMI_RUN": str(python()), "MMI_IN": str(versions.HOME), "MMI_ABOUT": f"{ABOUT}. {MADE}",
        "MMI_WITH": f'-I -X utf8 "{opener()}"' + (" --quiet" if quiet else ""), "MMI_ICON": f"{picture()},0",
    }  # fmt: skip
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", SHORTCUT],
        env=os.environ | about,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if done.returncode or not _leads_here(path):
        path.unlink(missing_ok=True)
        raise Cannot("Windows could not make the shortcut. You can still open MMI with its Start MMI file.")


def _bundle(path: Path) -> None:
    """Whole, or not at all: it is made beside its place, and then moved there."""
    part = path.with_name(f".{path.name}.partial")
    shutil.rmtree(part, ignore_errors=True)
    inside = part / "Contents"
    for name, content in {
        "Info.plist": _info(),
        "MacOS/MMI": _script().encode(),
        "Resources/MMI.icns": (ICONS / "MMI.icns").read_bytes(),
    }.items():
        (inside / name).parent.mkdir(parents=True, exist_ok=True)
        (inside / name).write_bytes(content)
    for folder in (part, inside, inside / "MacOS", inside / "Resources"):
        folder.chmod(0o755)
    (inside / "MacOS" / "MMI").chmod(0o755)
    if path.exists():
        shutil.rmtree(path)
    part.rename(path)


def _make(path: Path, quiet: bool) -> None:
    _check_free(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".app":
        _bundle(path)
    elif path.suffix == ".lnk":
        _shortcut(path, quiet)
    else:
        path.write_bytes(_agent() if path.suffix == ".plist" else _entry(quiet).encode())
        path.chmod(0o644)


def _tried(what, *args) -> None:
    try:
        what(*args)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Cannot(f"MMI could not change its icon: {getattr(exc, 'strerror', None) or exc}.") from exc


def _add() -> None:
    _check_free(place())
    versions.FOLDER.mkdir(exist_ok=True)
    opener().write_text(OPEN, encoding="utf-8")
    if sys.platform != "darwin":
        picture().write_bytes((ICONS / picture().name).read_bytes())
    _make(place(), False)
    # An icon starts MMI without the settings of a terminal, so updates have to be told where uv is.
    uv = os.environ.get("UV")
    versions.save(icon=True, **({"uv": uv} if uv and Path(uv).is_file() else {}))


def add() -> str:
    _tried(_add)
    return f"Done. {where()}"


def where() -> str:
    if sys.platform == "darwin":
        return "MMI is now in the Applications folder of your home folder. To open it, press ⌘ and Space, and type MMI."
    if sys.platform == "win32":
        return "MMI is now in the Start menu. To open it, press the Windows key and type MMI."
    return "MMI is now among your apps."


def set_sign_in(on: bool) -> str:
    if on:
        if not installed():
            add()
        _tried(_make, sign_in_place(), True)
        return "MMI will start by itself when you sign in."
    if _is_ours(sign_in_place()):
        _tried(_delete, sign_in_place())
    return "MMI will not start by itself any more."


def remove() -> str:
    _check_free(place())
    set_sign_in(False)
    _tried(_delete, place())
    _tried(lambda: versions.save(icon=False))
    return "The icon is gone. MMI itself and your data are as they were."


def on_first_start(only_way: bool = False) -> str | None:
    """Make the icon, unless the user took it away. A new download takes over the icon of an earlier one.

    Without it, there is no way to open a copy that installed itself where nobody looks. Then it comes back.
    """
    unwanted = versions.state().get("icon") is False and not only_way
    if (versions.HOME / ".git").exists() or unwanted or installed():
        return None
    try:
        starts = _is_ours(sign_in_place())
        add()
        if starts:
            set_sign_in(True)
    except Cannot as exc:
        return str(exc)
    return where()


def view() -> dict:
    return {"icon": installed(), "sign_in": signs_in(), "path": str(place())}
