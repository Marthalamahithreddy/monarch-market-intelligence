"""Makes `mmi` work in every terminal window, and takes that away again.

It adds one small file that runs mmi.py of the version in use: ~/.local/bin/mmi, or mmi.cmd in a folder that Windows
already looks in. If the terminal does not look in ~/.local/bin yet, it also adds one line to the shell's own settings.
Nothing is changed that MMI did not write. Only Python's own library is used, as in versions.py.
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import versions

MADE = "Made by MMI (Monarch Market Intelligence)."
LINE = 'export PATH="$HOME/.local/bin:$PATH"  # added by MMI, so that mmi works'
# The downloaded copy knows which version to run. That one may be newer, so it is asked anew each time.
RUN = (
    "import os,runpy,sys;h=sys.argv.pop(1);sys.path.insert(0,h);import versions;"
    "b=versions.current()/'backend';f=b/'mmi.py';"
    "f.is_file() or sys.exit('This version of MMI has no terminal command.');"
    "os.environ['MMI_HOME']=str(versions.HOME);del sys.modules['versions'];sys.path[0]=str(b);sys.argv[0]='mmi';"
    "runpy.run_path(str(f),run_name='__main__')"
)
GONE = "MMI is no longer in the folder it was in. Start MMI, and set this up again under Settings, Terminal."


class Cannot(Exception):
    """The message is safe to show. Nothing was changed."""


def python() -> Path:
    own = versions.python(versions.HOME)
    return own if own.exists() else Path(sys.executable)


def place() -> Path:
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(local) / "Microsoft" / "WindowsApps" / "mmi.cmd"
    return Path.home() / ".local" / "bin" / "mmi"


def text() -> str:
    """-I keeps whatever lies in the folder where someone types mmi out of the program."""
    own, home = str(python()), str(versions.HOME / "backend")
    if sys.platform == "win32":
        own, home = own.replace("%", "%%"), home.replace("%", "%%")
        run = f'"{own}" -I -X utf8 -c "{RUN}" "{home}" %*'
        lines = ["@echo off", f"rem {MADE}", f'if not exist "{own}" echo {GONE} & exit /b 1']
        lines += ['if /i "%~1"=="uninstall" goto remove', f"{run} & exit /b"]
        # This deletes the file. A goto without a name makes Windows stop reading it first, and still finish the line.
        lines += [":remove", f"(goto) 2>nul & {run}"]
        return "".join(f"{line}\r\n" for line in lines)
    check = f'if [ ! -x "$python" ]; then echo {shlex.quote(GONE)} >&2; exit 1; fi'
    run = f'exec "$python" -I -X utf8 -c {shlex.quote(RUN)} {shlex.quote(home)} "$@"'
    return f"#!/bin/sh\n# {MADE}\npython={shlex.quote(own)}\n{check}\n{run}\n"


def _there() -> str | None:
    path = place()
    try:
        return path.read_bytes().decode(errors="replace")
    except FileNotFoundError:
        return "" if path.is_symlink() else None  # a link that leads nowhere is still someone's
    except OSError:
        return ""


def installed() -> bool:
    """For this copy of MMI. One that an older copy left behind is set up anew."""
    return _there() == text()


def shell_file() -> Path | None:
    """Where the user's shell keeps its settings. None for one that MMI does not know."""
    name = Path(os.environ.get("SHELL") or ("zsh" if sys.platform == "darwin" else "bash")).name
    if name == "zsh":
        return Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"
    if name == "bash":
        return Path.home() / (".bash_profile" if sys.platform == "darwin" else ".bashrc")
    return None


def found() -> bool:
    """Whether a new terminal window finds the command. The shell itself is asked, because only it knows.

    A new window of the Mac's Terminal signs in, and one on Linux does not.
    """
    if sys.platform == "win32":
        folders = [os.path.normcase(f.rstrip("\\")) for f in os.environ.get("PATH", "").split(os.pathsep)]
        return os.path.normcase(str(place().parent)) in folders
    # From an empty start, as a new window has it. In a session of its own, it cannot take over this one's terminal.
    env = {k: v for k, v in os.environ.items() if v and k in ("HOME", "USER", "LOGNAME", "SHELL", "ZDOTDIR", "LANG")}
    env |= {"TERM": "dumb", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    shell = os.environ.get("SHELL") or ("/bin/zsh" if sys.platform == "darwin" else "/bin/bash")
    try:
        said = subprocess.run(
            [shell, "-lic" if sys.platform == "darwin" else "-ic", "command -v mmi"],
            env=env,
            cwd=Path.home(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            start_new_session=True,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return str(place()) in said.splitlines()


def add() -> str:
    """Put the command in place, and say what was done."""
    path, there = place(), _there()
    if there is not None and MADE not in there:
        raise Cannot(f"There is already another program called mmi at {path}, so nothing was changed.")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Windows reads a .cmd file in its own old alphabet, not in UTF-8.
        path.write_bytes(text().encode("oem" if sys.platform == "win32" else "utf-8"))
        path.chmod(0o755)
    except UnicodeEncodeError as exc:
        raise Cannot("The name of MMI's folder has letters that Windows cannot use here. Move it elsewhere.") from exc
    except OSError as exc:
        raise Cannot(f"MMI could not write {path}: {exc.strerror}.") from exc
    done = f"Done. Open a new terminal window and type mmi. The command is at {path}."
    if found():
        return done
    file = shell_file()
    if sys.platform == "win32" or file is None:
        return f"The command is at {path}, but your terminal does not look there yet. Add {path.parent} to your PATH."
    try:
        now = file.read_text(encoding="utf-8") if file.exists() else ""
        if LINE in now:
            return done
        with file.open("a", encoding="utf-8") as f:
            f.write(("\n" if now and not now.endswith("\n") else "") + LINE + "\n")
    except (OSError, ValueError) as exc:
        raise Cannot(f"The command is at {path}, but {file} could not be changed. Add this line to it: {LINE}") from exc
    return f"{done} MMI also added one line to {file}, so that your terminal finds it."


def remove() -> str:
    there = _there()
    if there is None:
        return "There is no mmi command to remove."
    if MADE not in there:
        raise Cannot(f"The mmi at {place()} is another program, so nothing was changed.")
    file = shell_file()
    try:
        if file and sys.platform != "win32" and file.exists():
            now = file.read_bytes()
            without = b"".join(x for x in now.splitlines(keepends=True) if x.strip() != LINE.encode())
            if without != now:
                file.write_bytes(without)
        place().unlink()
    except OSError as exc:
        raise Cannot(f"MMI could not remove the command: {exc.strerror}.") from exc
    return "The mmi command is gone. MMI itself and your data are as they were."


def view() -> dict:
    file = shell_file()
    return {"installed": installed(), "path": str(place()), "file": str(file) if file else None}
