"""How much room the saved SEC files take. Only copies of what the SEC can send again are ever deleted here."""

import logging
import os
import stat
import threading
import time
from pathlib import Path

from .config import DATA

log = logging.getLogger(__name__)
FOLDER = DATA / "edgar" / "_tcache"  # edgartools makes it, and nothing of the user's is in it
LIMIT = 300_000_000  # bytes
LOG_LIMIT = 2_000_000  # bytes
BUSY = 60  # seconds in which a file may still be in use
_lock = threading.Lock()


def _files() -> list[tuple[float, int, list[Path]]]:
    """(last written, bytes, paths) for each saved answer. Its notes and its lock are files beside it."""
    found: dict[Path, list] = {}
    for path in FOLDER.glob("*/*"):
        try:
            about = path.lstat()
        except OSError:
            continue  # gone since
        main = path.with_suffix("") if path.suffix in (".meta", ".lock", ".tmp") else path
        entry = found.setdefault(main, [0.0, 0, []])
        entry[0], entry[1] = max(entry[0], about.st_mtime), entry[1] + about.st_size
        entry[2].append(path)
    # The answer goes before its notes, because an answer without them could not be read.
    return [(t, size, sorted(paths, key=lambda p: len(p.name))) for t, size, paths in found.values()]


def used() -> int:
    return sum(size for _, size, _ in _files())


def trim(limit: int = LIMIT) -> int:
    """Delete the oldest files until the rest fit in `limit`. Returns the bytes freed."""
    with _lock:
        files = sorted(_files())
        total = sum(size for _, size, _ in files)
        freed = 0
        for written, size, paths in files:
            if total - freed <= limit or written > time.time() - BUSY:
                break
            try:
                for path in paths:
                    path.unlink(missing_ok=True)
            except OSError:  # Windows does not delete a file that is open
                log.info("%s is in use and stays for now", paths[0].name)
                continue
            freed += size
        return freed


def trim_log() -> None:
    """Without a window, what MMI says goes into a file, see background.py. Once that is long, it starts anew."""
    if not os.environ.get("MMI_BACKGROUND"):
        return
    about = os.fstat(1)
    if stat.S_ISREG(about.st_mode) and about.st_size > LOG_LIMIT:
        os.ftruncate(1, 0)
        os.lseek(1, 0, os.SEEK_SET)
