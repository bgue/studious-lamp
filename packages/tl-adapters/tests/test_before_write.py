"""What a process must do before its first write runs ahead of the lock (P2-TOOLS-CL1).

Runs on the adapters named by ``--adapters`` (SQLite by default; ``just gate-pg`` adds Postgres).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, event
from tl_adapters import before_write
from tl_adapters.db import DbTarget, make_engine, read_tx, write_tx


@pytest.fixture(autouse=True)
def nothing_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    # the registry is the process's: each test starts as a new process does
    monkeypatch.setattr(before_write, "_registered", [])
    monkeypatch.setattr(before_write, "_pending", [])


@pytest.fixture
def log() -> list[str]:
    return []


@pytest.fixture
def engine(new_db: Callable[[], DbTarget], log: list[str]) -> Iterator[Engine]:
    """An engine that logs a connection taken from the pool and every statement."""
    found = make_engine(new_db())
    event.listen(found, "checkout", lambda *args: log.append("checkout"))
    event.listen(found, "before_cursor_execute", lambda *args: log.append("statement"))
    yield found
    found.dispose()


def write(engine: Engine) -> None:
    with write_tx(engine) as conn:
        conn.exec_driver_sql("SELECT 1")


def test_it_runs_once_before_the_first_write_and_not_for_a_read(
    engine: Engine, log: list[str]
) -> None:
    def prepare() -> None:
        log.append("run")

    before_write.before_write(prepare)
    before_write.before_write(prepare)  # a second registration in one process adds nothing
    with read_tx(engine) as conn:
        conn.exec_driver_sql("SELECT 1")
    assert "run" not in log
    log.clear()
    write(engine)
    # before the connection is taken, so before BEGIN and the lock
    assert log[:2] == ["run", "checkout"] and "statement" in log
    write(engine)
    before_write.before_write(prepare)  # nor does one after it has run
    write(engine)
    assert log.count("run") == 1


def test_a_function_that_raises_reaches_the_caller_and_runs_again(
    engine: Engine, log: list[str]
) -> None:
    def prepare() -> None:
        log.append("run")
        if log.count("run") == 1:
            raise OSError("not this time")

    before_write.before_write(prepare)
    with pytest.raises(OSError, match="not this time"):
        write(engine)
    assert log == ["run"]  # no connection, no statement, no lock
    write(engine)
    write(engine)
    assert log.count("run") == 2


def test_two_threads_that_write_at_once_run_it_once_and_neither_starts_early(
    engine: Engine, log: list[str]
) -> None:
    entered, release = threading.Event(), threading.Event()

    def prepare() -> None:
        log.append("run")
        entered.set()
        assert release.wait(10)
        log.append("ran")

    before_write.before_write(prepare)
    first = threading.Thread(target=write, args=(engine,))
    second = threading.Thread(target=write, args=(engine,))
    first.start()
    assert entered.wait(10)
    second.start()
    second.join(0.5)  # long enough to run ahead, were it not held
    assert second.is_alive() and log == ["run"]
    release.set()
    first.join(20)
    second.join(20)
    assert not first.is_alive() and not second.is_alive()
    assert log[:2] == ["run", "ran"] and log.count("run") == 1 and log.count("checkout") == 2
