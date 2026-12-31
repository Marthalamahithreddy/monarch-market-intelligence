"""A small in-memory cache so repeated page views do not hit the data providers again."""

import threading
import time
from collections.abc import Callable
from functools import wraps

_all: list[dict] = []


def clear_all() -> None:
    """Forget every answer, for when a setting changes what the answers should be."""
    for values in _all:
        values.clear()


def ttl_cache(seconds: float, maxsize: int = 128) -> Callable:
    """Cache results per argument set. Concurrent calls for the same key share one fetch.

    Exceptions are not cached, so a failed request can be retried straight away.
    """

    def decorate(fn: Callable) -> Callable:
        values: dict = {}
        locks: dict = {}
        guard = threading.Lock()

        @wraps(fn)
        def wrapper(*args):
            with guard:
                lock = locks.setdefault(args, threading.Lock())
            with lock:
                hit = values.get(args)
                if hit and time.monotonic() - hit[0] < seconds:
                    return hit[1]
                result = fn(*args)
                with guard:
                    values[args] = (time.monotonic(), result)
                    if len(values) > maxsize:
                        values.pop(min(values, key=lambda k: values[k][0]))
                return result

        def known(*args):
            """The answer from before, without asking. None if there is none, or an old one."""
            hit = values.get(args)
            return hit[1] if hit and time.monotonic() - hit[0] < seconds else None

        wrapper.clear = values.clear
        wrapper.known = known
        _all.append(values)
        return wrapper

    return decorate
