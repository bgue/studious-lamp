"""The test-suite schema template (root conftest.py, P2-TOOLS-T3): a copy equals a fresh build.

The conftest is loaded by path; its functions run here on a private template directory.
"""

from __future__ import annotations

import importlib.util
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load_conftest() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "tl_root_conftest_under_test", REPO / "conftest.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # the conftest's dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def _conf_module() -> ModuleType:
    return _load_conftest()


@pytest.fixture
def conf(_conf_module: ModuleType, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The conftest; the session's own wrapper is put back after the test replaces it."""
    from tl_adapters.sqlite import uow

    monkeypatch.setattr(uow, "create_schema", uow.create_schema)
    return _conf_module


def _real() -> object:
    from tl_adapters.sqlite import uow

    return getattr(uow.create_schema, "__wrapped__", uow.create_schema)


def _dump(path: Path) -> list[tuple[str, str, str, str | None]]:
    conn = sqlite3.connect(path)
    try:
        rows = conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        )
        return list(rows)
    finally:
        conn.close()


def _wrapped(conf: ModuleType, directory: Path):  # type: ignore[no-untyped-def]
    conf.install_schema_template(directory)
    from tl_adapters.sqlite import uow

    return uow.create_schema


def test_a_copy_has_the_sqlite_master_of_a_fresh_build(conf: ModuleType, tmp_path: Path) -> None:
    wrapped = _wrapped(conf, tmp_path / "tpl")
    fresh, copy = tmp_path / "fresh.db", tmp_path / "copy.db"
    _real()(fresh)  # type: ignore[operator]
    wrapped(copy)
    assert len(list((tmp_path / "tpl").glob("*.db"))) == 1  # the copy came from a template
    assert _dump(copy) == _dump(fresh)
    assert len(_dump(copy)) > 100


def test_a_copy_has_the_sqlite_master_of_a_fresh_ext_demo_build(
    conf: ModuleType, tmp_path: Path
) -> None:
    from tl_core.modules import load_modules, use_modules

    sys.path.insert(0, str(REPO / "tests" / "ext_demo"))
    try:
        from load import ext_demo_spec  # type: ignore[import-not-found]  # pyright: ignore
    finally:
        sys.path.remove(str(REPO / "tests" / "ext_demo"))
    wrapped = _wrapped(conf, tmp_path / "tpl")
    default_copy = tmp_path / "default.db"
    wrapped(default_copy)
    with use_modules([*load_modules(), ext_demo_spec()]):
        fresh, copy = tmp_path / "fresh.db", tmp_path / "copy.db"
        _real()(fresh)  # type: ignore[operator]
        wrapped(copy)
    assert (
        len(list((tmp_path / "tpl").glob("*.db"))) == 2
    )  # a registry that differs keys its own template
    assert _dump(copy) == _dump(fresh)
    assert _dump(copy) != _dump(default_copy)  # and is not the default one


def test_a_write_in_one_copy_is_absent_from_the_next(conf: ModuleType, tmp_path: Path) -> None:
    wrapped = _wrapped(conf, tmp_path / "tpl")
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    wrapped(a)
    conn = sqlite3.connect(a)
    conn.execute("CREATE TABLE marker (x)")
    conn.execute("INSERT INTO marker VALUES (1)")
    conn.commit()
    conn.close()
    wrapped(b)
    assert "marker" not in {row[1] for row in _dump(b)}
    template = next((tmp_path / "tpl").glob("*.db"))
    assert "marker" not in {row[1] for row in _dump(template)}


def test_the_template_is_one_file_in_delete_mode_and_a_copy_leaves_no_side_files(
    conf: ModuleType, tmp_path: Path
) -> None:
    wrapped = _wrapped(conf, tmp_path / "tpl")
    wrapped(tmp_path / "a.db")
    assert sorted(p.suffix for p in (tmp_path / "tpl").iterdir()) == [
        ".db",
        ".lock",
    ]  # no -wal, -shm, partial
    template = next((tmp_path / "tpl").glob("*.db"))
    conn = sqlite3.connect(template)
    assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    conn.close()
    assert sorted(p.name for p in tmp_path.glob("a.db*")) == ["a.db"]
    conn = sqlite3.connect(tmp_path / "a.db")
    assert conn.execute("PRAGMA journal_mode").fetchone() == (
        "wal",
    )  # as the real function leaves it
    conn.close()


def test_only_a_blank_target_without_a_registry_is_copied(conf: ModuleType, tmp_path: Path) -> None:
    from tl_core.projection.defaults import default_registry

    wrapped = _wrapped(conf, tmp_path / "tpl")
    target = tmp_path / "x.db"
    wrapped(target, registry=default_registry())  # a registry given: the real function
    assert not (tmp_path / "tpl").exists() or not list((tmp_path / "tpl").glob("*.db"))
    empty = tmp_path / "empty.db"
    empty.touch()
    wrapped(empty)  # an empty file counts as blank
    assert len(list((tmp_path / "tpl").glob("*.db"))) == 1
    before = _dump(target)
    conn = sqlite3.connect(target)
    conn.execute("CREATE TABLE extra (x)")
    conn.commit()
    conn.close()
    wrapped(target)  # a file with content: the real, idempotent function; the extra table stays
    assert len(_dump(target)) == len(before) + 1
    assert not conf._is_blank(tmp_path / "missing-dir" / "x.db")  # pyright: ignore
    assert not conf._is_blank(tmp_path)  # a directory is not a blank file


def test_ensure_intent_column_still_runs_on_an_old_ledger(conf: ModuleType, tmp_path: Path) -> None:
    wrapped = _wrapped(conf, tmp_path / "tpl")
    old = tmp_path / "old.db"
    _real()(old)  # type: ignore[operator]
    conn = sqlite3.connect(old)
    conn.execute("ALTER TABLE events DROP COLUMN intent")  # a ledger made before ADR-0025
    conn.commit()
    assert "intent" not in {row[1] for row in conn.execute("PRAGMA table_info(events)")}
    conn.close()
    wrapped(old)  # not blank: the real function adds the column
    conn = sqlite3.connect(old)
    assert "intent" in {row[1] for row in conn.execute("PRAGMA table_info(events)")}
    conn.close()


RACER = """
import importlib.util, sys, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("c", sys.argv[1] + "/conftest.py")
c = importlib.util.module_from_spec(spec); sys.modules["c"] = c; spec.loader.exec_module(c)
from tl_adapters.sqlite import uow
real = uow.create_schema
directory, go = Path(sys.argv[2]), Path(sys.argv[3])
key = c._template_key()
(go.parent / f"ready.{__import__('os').getpid()}").touch()
while not go.exists():
    time.sleep(0.005)
print(c._build_template(real, directory, key))
"""


def test_two_processes_racing_the_build_leave_one_valid_template(tmp_path: Path) -> None:
    directory, go = tmp_path / "tpl", tmp_path / "go"
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", RACER, str(REPO), str(directory), str(go)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={**os.environ, "PYTHONPATH": str(REPO)},
        )
        for _ in range(3)
    ]
    deadline = time.monotonic() + 120
    while len(list(tmp_path.glob("ready.*"))) < 3 and time.monotonic() < deadline:
        time.sleep(0.05)  # all three have imported and wait at the gate
    go.touch()
    outs = [p.communicate(timeout=120) for p in procs]
    assert [p.returncode for p in procs] == [0, 0, 0], outs
    assert len({out.strip() for out, _ in outs}) == 1  # all three got the same file
    files = sorted(p.name for p in directory.iterdir())
    assert len([f for f in files if f.endswith(".db")]) == 1, files
    assert not [f for f in files if "partial" in f or f.endswith(("-wal", "-shm"))], files
    template = next(directory.glob("*.db"))
    conn = sqlite3.connect(template)
    assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] > 100
    conn.close()


def test_payload_violation_merges_from_two_processes_add_up(
    conf: ModuleType, tmp_path: Path
) -> None:
    out = tmp_path / ".gate" / "payload-violations.txt"
    out.parent.mkdir()
    script = (
        "import importlib.util, os, sys, time\n"
        "from pathlib import Path\n"
        "spec = importlib.util.spec_from_file_location('c', sys.argv[1] + '/conftest.py')\n"
        "c = importlib.util.module_from_spec(spec); sys.modules['c'] = c\n"
        "spec.loader.exec_module(c)\n"
        "out = Path(sys.argv[2])\n"
        "(out.parent / f'ready.{os.getpid()}').touch()\n"
        "while not (out.parent / 'go').exists():\n"
        "    time.sleep(0.002)\n"
        "for _ in range(150):\n"
        "    c._merge_violations(out, {('E', 'k', 'r'): 1})\n"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(REPO), str(out)],
            env={**os.environ, "PYTHONPATH": str(REPO)},
        )
        for _ in range(3)
    ]
    deadline = time.monotonic() + 120
    while len(list(out.parent.glob("ready.*"))) < 3 and time.monotonic() < deadline:
        time.sleep(0.05)
    (out.parent / "go").touch()
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0]
    assert out.read_text(encoding="utf-8").splitlines()[1] == "E\tk\tr\t450"


def test_the_sigterm_handler_of_the_postgres_fixture_and_the_timeout_alarm_do_not_clash() -> None:
    # pytest-timeout (signal method) arms SIGALRM; pg_base_url takes SIGTERM: two signals,
    # installing the one leaves the other's handler alone.
    import signal

    alarm = signal.getsignal(signal.SIGALRM)
    term = signal.getsignal(signal.SIGTERM)
    assert alarm != term or alarm in (signal.SIG_DFL, signal.SIG_IGN)
    previous = signal.signal(signal.SIGTERM, lambda *_: None)
    try:
        assert signal.getsignal(signal.SIGALRM) == alarm
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_the_key_follows_a_projectors_ddl_and_name(
    conf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.projection.record import RecordProjector

    before = conf._template_key()  # pyright: ignore[reportPrivateUsage]
    assert before == conf._template_key()  # pyright: ignore[reportPrivateUsage]
    original = RecordProjector.ddl
    monkeypatch.setattr(
        RecordProjector, "ddl", lambda self, dialect: [*original(self, dialect), "SELECT 1"]
    )
    assert conf._template_key() != before  # pyright: ignore[reportPrivateUsage]


def test_a_rebound_default_registry_gets_its_own_template(
    conf: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tests rebind ``uow.default_registry`` (s4_world, awp readiness): the key follows."""
    from tl_adapters.sqlite import uow
    from tl_core.projection.defaults import default_registry
    from tl_core.projection.registry import InMemoryRegistry

    wrapped = _wrapped(conf, tmp_path / "tpl")
    wrapped(tmp_path / "default.db")
    monkeypatch.setattr(
        uow, "default_registry", lambda: InMemoryRegistry(default_registry().all()[:-1])
    )
    fresh, copy = tmp_path / "fresh.db", tmp_path / "copy.db"
    _real()(fresh)  # type: ignore[operator]
    wrapped(copy)
    assert len(list((tmp_path / "tpl").glob("*.db"))) == 2
    assert _dump(copy) == _dump(fresh)
    assert _dump(copy) != _dump(tmp_path / "default.db")


def test_the_key_follows_registry_order_and_the_build_path_source(
    conf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_adapters.sqlite import ledger, uow
    from tl_core.projection.defaults import default_registry
    from tl_core.projection.registry import InMemoryRegistry

    key = conf._template_key  # pyright: ignore[reportPrivateUsage]
    before = key()
    with monkeypatch.context() as m:
        m.setattr(uow, "default_registry", lambda: InMemoryRegistry(default_registry().all()[::-1]))
        assert key() != before  # same projectors, other order: other DDL order
    with monkeypatch.context() as m:

        def ensure_intent_column(self: object) -> None:
            return None

        m.setattr(ledger.SqliteLedger, "ensure_intent_column", ensure_intent_column)
        assert key() != before  # the Python the build runs is part of the key
    assert key() == before


def test_a_vanished_template_falls_back_to_the_real_function(
    conf: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrapped = _wrapped(conf, tmp_path / "tpl")
    monkeypatch.setattr(conf, "_build_template", lambda *a, **k: tmp_path / "tpl" / "swept.db")
    target = tmp_path / "x.db"
    wrapped(target)  # the template was swept between the exists check and the copy
    assert len(_dump(target)) > 100


class _Item:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.marks: list[str] = []
        self.fixturenames: tuple[str, ...] = ()

    def add_marker(self, mark: object) -> None:
        self.marks.append(f"{getattr(mark, 'name', '')}{getattr(mark, 'args', '')}")

    def get_closest_marker(self, name: str) -> object | None:
        return None


class _Config:
    def getoption(self, name: str) -> str:
        return "bench"  # keep the bench items: only the markers are looked at

    hook = None


def test_perf_and_bench_are_exempt_from_the_per_test_timeout(conf: ModuleType) -> None:
    items = [
        _Item(REPO / "tests" / "perf" / "test_a.py"),
        _Item(REPO / "tests" / "bench" / "test_b.py"),
        _Item(REPO / "tests" / "services" / "test_c.py"),
    ]
    conf.pytest_collection_modifyitems(_Config(), items)
    assert [("timeout(0,)" in i.marks) for i in items] == [True, True, False]
