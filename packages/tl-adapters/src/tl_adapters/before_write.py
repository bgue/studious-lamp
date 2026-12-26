"""What this process must do once before its first write, outside the ledger lock.

A slow first-use import inside a write transaction keeps every other writer waiting. A process
that imports lazily registers the import here; both adapters' ``write_tx`` run it before they take
a connection. A process that registers nothing is not affected.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

_lock = threading.Lock()
_registered: list[Callable[[], None]] = []
_pending: list[Callable[[], None]] = []


def before_write(run: Callable[[], None]) -> None:
    """Have ``run`` called before the next write transaction, once in the life of the process.

    Registering the same function again does nothing. ``run`` must not itself write.
    """
    with _lock:
        if run not in _registered:
            _registered.append(run)
            _pending.append(run)


def run_before_write() -> None:
    """Call what is registered and not yet done; return when all of it is done.

    A function stays pending until it returns, so a second thread waits for it, and one that
    raises is tried again by the next write.
    """
    if not _pending:
        return
    with _lock:
        while _pending:
            _pending[0]()
            del _pending[0]
