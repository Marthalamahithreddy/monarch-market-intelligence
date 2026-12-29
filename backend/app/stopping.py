"""Stops MMI when the user asks for it. With no window to close, this is the only way that needs no knowledge."""

import threading
from collections.abc import Callable

from . import update

MOMENT = 0.3  # seconds, in which the page gets its answer
stop: Callable[[], None] | None = None  # set by launch.py


class CannotStop(Exception):
    """The message is safe to show. MMI goes on."""


def allowed() -> None:
    if stop is None:
        raise CannotStop("This MMI was started with a command. Stop it in the window where that was typed.")
    if update.going():
        raise CannotStop("MMI is updating itself. Wait until that is done, and then stop it.")


def soon() -> None:
    allowed()
    threading.Timer(MOMENT, stop).start()
