"""``demo_world``: the demo project built once per key and handed out as a copy (P2-CI-SP3).

Most tests use a small builder in place of the generator, on a cache directory and a source tree of
their own. One compares a hit of the real generator with a fresh build.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import textwrap
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

spec = importlib.util.spec_from_file_location("demo_world_conftest", HERE / "conftest.py")
assert spec is not None and spec.loader is not None
dw: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dw)


def make_tree(root: Path) -> Path:
    for name in (
        "packages/tl-a/src/tl_a/rules.py",
        "packages/tl-a/tests/test_a.py",
        "packages/tl-modules/m/src/m/data.yaml",
        "packages/tl-modules/m/tests/test_m.py",
        "schema/core/core.yaml",
        "dev/seed/demo_project/data/items.csv",
        "uv.lock",
        "pyproject.toml",
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(f"{name}\n", encoding="utf-8")
    return root


class Builder:
    """Writes a two-row database and two files where ``--db`` and ``--objects`` say."""

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(self, cmd: Sequence[str], **options: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(cmd), dict(options.get("env") or {})))
        db = Path(cmd[cmd.index("--db") + 1])
        objects = Path(cmd[cmd.index("--objects") + 1])
        conn = sqlite3.connect(db)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS t (x TEXT)")
        conn.execute("INSERT INTO t VALUES ('one'), (hex(randomblob(8)))")
        conn.commit()
        conn.close()
        (objects / "ab" / "cd").mkdir(parents=True)
        (objects / "ab" / "cd" / "blob").write_bytes(os.urandom(16))
        (objects / "key.pem").write_bytes(b"key")
        return subprocess.CompletedProcess(list(cmd), self.returncode, "out\n", "err\n")


class Bed:
    def __init__(self, tmp_path: Path, returncode: int = 0) -> None:
        self.tmp = tmp_path
        self.root = make_tree(tmp_path / "root")
        self.builder = Builder(returncode)
        self.cache = dw.DemoWorldCache(tmp_path / "cache", root=self.root, run=self.builder)
        self.count = 0

    def run(
        self, *extra: str, env: dict[str, str] | None = None
    ) -> tuple[Path, Path, subprocess.CompletedProcess[str]]:
        self.count += 1
        db = self.tmp / f"out{self.count}" / "t.db"
        objects = self.tmp / f"out{self.count}" / "objects"
        db.parent.mkdir()
        cmd = [sys.executable, "-m", "dev.seed.demo_project", "--db", str(db)]
        cmd += ["--objects", str(objects), *extra]
        done = self.cache(cmd, env={"TL_ENV": "dev", **(env or {})}, capture_output=True)
        return db, objects, done

    def entries(self) -> list[Path]:
        return sorted(p for p in (self.tmp / "cache").iterdir() if p.is_dir())


def content(db: Path, objects: Path) -> tuple[list[str], dict[str, bytes]]:
    conn = sqlite3.connect(db)
    try:
        dump = list(conn.iterdump())
    finally:
        conn.close()
    files = {
        p.relative_to(objects).as_posix(): p.read_bytes() for p in objects.rglob("*") if p.is_file()
    }
    return dump, files


def test_a_hit_is_what_was_built_and_is_built_once(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    first = bed.run("--sections", "core")
    second = bed.run("--sections", "core")
    assert len(bed.builder.calls) == 1
    (entry,) = bed.entries()
    stored = content(entry / "demo.db", entry / "objects")
    assert set(stored[1]) == {"ab/cd/blob", "key.pem"}
    for db, objects, done in (first, second):
        assert content(db, objects) == stored
        assert (done.returncode, done.stdout, done.stderr) == (0, "out\n", "err\n")
        assert str(db) in done.args
    conn = sqlite3.connect(second[0])
    assert conn.execute("PRAGMA journal_mode").fetchone() == ("wal",)  # as the generator leaves it
    conn.close()


def test_two_tests_do_not_see_each_others_rows_or_files(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    db, objects, _ = bed.run()
    before = content(db, objects)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO t VALUES ('mine')")
    conn.commit()
    conn.close()
    (objects / "key.pem").write_bytes(b"changed")
    other, other_objects, _ = bed.run()
    assert content(other, other_objects) == before
    bed.cache.verify()


@pytest.mark.parametrize(
    "changed",
    [
        "packages/tl-a/src/tl_a/rules.py",
        "packages/tl-modules/m/src/m/data.yaml",
        "schema/core/core.yaml",
        "dev/seed/demo_project/data/items.csv",
        "uv.lock",
        "packages/tl-a/src/tl_a/new_file.sql",
    ],
)
def test_a_changed_source_misses(tmp_path: Path, changed: str) -> None:
    bed = Bed(tmp_path)
    bed.run()
    (bed.root / changed).write_text("other\n", encoding="utf-8")
    bed.run()
    assert len(bed.builder.calls) == 2


def test_package_tests_and_bytecode_are_not_sources(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run()
    for name in ("packages/tl-a/tests/test_a.py", "packages/tl-modules/m/tests/test_m.py"):
        (bed.root / name).write_text("other\n", encoding="utf-8")
    (bed.root / "packages/tl-a/src/tl_a/rules.pyc").write_bytes(b"x")
    bed.run()
    assert len(bed.builder.calls) == 1


def test_a_changed_argument_or_tl_value_misses(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run("--sections", "core")
    bed.run("--sections", "core,awp")
    bed.run("--sections", "core", "--seed", "7")
    bed.run("--sections", "core", env={"TL_OBJECT_SECRET": "a"})
    bed.run("--sections", "core", env={"TL_OBJECT_SECRET": "b"})
    bed.run("--sections", "core", env={"TL_ENV": "test"})
    assert len(bed.builder.calls) == 6


def test_the_harness_variables_do_not_reach_the_build_or_the_key(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    for part in ("one", "two"):
        bed.run(
            env={
                "TL_GATE_DIAG": part,
                "TL_TEST_ADAPTERS": part,
                "TL_HEAVY_LOCK_DIR": part,
                "TL_SESSION_FILE": part,
            }
        )
    ((_, env),) = bed.builder.calls
    assert not [k for k in env if k.startswith(("TL_GATE_", "TL_TEST_", "TL_HEAVY_"))]
    assert env["TL_SESSION_FILE"] not in ("one", "two")


def test_another_day_misses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bed = Bed(tmp_path)
    bed.run()

    class Tomorrow(dw.date):  # type: ignore[misc, name-defined]
        @classmethod
        def today(cls) -> Any:
            return dw.date.fromordinal(1)

    monkeypatch.setattr(dw, "date", Tomorrow)
    bed.run()
    assert len(bed.builder.calls) == 2


def test_a_source_changed_during_the_build_is_not_stored(tmp_path: Path) -> None:
    bed = Bed(tmp_path)

    def build(cmd: Sequence[str], **options: Any) -> subprocess.CompletedProcess[str]:
        (bed.root / "uv.lock").write_text(f"{len(bed.builder.calls)}\n", encoding="utf-8")
        return bed.builder(cmd, **options)

    bed.cache.build = build
    db, _, done = bed.run()
    assert done.returncode == 0 and db.is_file()
    assert bed.entries() == []


def test_a_failed_build_leaves_nothing(tmp_path: Path) -> None:
    bed = Bed(tmp_path, returncode=1)
    _, _, done = bed.run()
    assert (done.returncode, done.stderr) == (1, "err\n")
    bed.run()
    assert len(bed.builder.calls) == 2
    assert bed.entries() == []


def test_a_target_that_holds_something_goes_to_the_generator(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    db, objects, _ = bed.run()
    cmd = ["-m", "dev.seed.demo_project", "--db", str(db), "--objects", str(objects) + "2"]
    bed.cache(cmd, env={}, capture_output=True)
    assert bed.builder.calls[-1][0] == cmd


def test_the_switch_turns_the_cache_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_TEST_WORLD_CACHE", "0")
    bed = Bed(tmp_path)
    bed.run()
    bed.run()
    assert len(bed.builder.calls) == 2
    assert not (tmp_path / "cache").exists()


def _tamper(entry: Path, name: str) -> None:
    target = entry / name
    target.chmod(0o644)
    with target.open("ab") as handle:
        handle.write(b"x")


@pytest.mark.parametrize("name", ["demo.db", "objects/ab/cd/blob", "result.json"])
def test_a_write_to_the_stored_entry_is_caught_at_the_end(tmp_path: Path, name: str) -> None:
    bed = Bed(tmp_path)
    bed.run()
    (entry,) = bed.entries()
    assert entry.stat().st_mode & 0o222 == 0 and (entry / name).stat().st_mode & 0o222 == 0
    bed.cache.verify()
    _tamper(entry, name)
    with pytest.raises(dw.StoredEntryChangedError):
        bed.cache.verify()
    assert bed.entries() == []


def test_a_file_added_to_the_stored_entry_is_caught(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run()
    (entry,) = bed.entries()
    (entry / "objects").chmod(0o755)
    (entry / "objects" / "extra").write_bytes(b"x")
    with pytest.raises(dw.StoredEntryChangedError):
        bed.cache.verify()


def test_a_used_entry_that_changed_is_not_handed_out(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run()
    (entry,) = bed.entries()
    _tamper(entry, "demo.db")
    with pytest.raises(dw.StoredEntryChangedError):
        bed.run()


def test_an_unused_entry_that_changed_is_built_again(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run()
    (entry,) = bed.entries()
    _tamper(entry, "demo.db")
    later = dw.DemoWorldCache(tmp_path / "cache", root=bed.root, run=bed.builder)
    bed.cache = later
    bed.run()
    assert len(bed.builder.calls) == 2
    later.verify()


def test_the_session_fixture_fails_on_a_changed_entry(tmp_path: Path) -> None:
    fixture = dw.demo_world.__wrapped__()
    cache = next(fixture)
    cache.used.add(tmp_path / "gone")
    with pytest.raises(dw.StoredEntryChangedError):
        next(fixture)


def test_old_entries_and_leftovers_are_swept(tmp_path: Path) -> None:
    bed = Bed(tmp_path)
    bed.run("--sections", "old")
    (old,) = bed.entries()
    leftover = tmp_path / "cache" / "dead.1.partial"
    leftover.mkdir()
    two_days_ago = time.time() - 2 * dw.MAX_AGE_S
    for path in (old, leftover):
        os.utime(path, (two_days_ago, two_days_ago))
    bed.cache = dw.DemoWorldCache(tmp_path / "cache", root=bed.root, run=bed.builder)
    bed.run("--sections", "new")
    assert not old.exists() and not leftover.exists()
    assert len(bed.entries()) == 1


#: A second process on the same cache: its builder is slow, logs each build and can die mid-way.
CHILD = """
import importlib.util, os, signal, subprocess, sys, time
here, test_file, tmp, mode = sys.argv[1:]
spec = importlib.util.spec_from_file_location("child_tests", test_file)
tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tests)
tmp = __import__("pathlib").Path(tmp)
builder = tests.Builder()


def build(cmd, **options):
    done = builder(cmd, **options)
    with open(tmp / "builds.log", "a") as log:
        log.write(f"{os.getpid()}\\n")
    if mode == "die":
        os.kill(os.getpid(), signal.SIGKILL)
    time.sleep(2)
    return done


cache = tests.dw.DemoWorldCache(tmp / "cache", root=tmp / "root", run=build)
out = tmp / f"child-{os.getpid()}"
out.mkdir()
cache(
    ["-m", "dev.seed.demo_project", "--db", str(out / "t.db"), "--objects", str(out / "o")],
    env={"TL_ENV": "dev"}, capture_output=True,
)
cache.verify()
"""


def child(tmp_path: Path, mode: str) -> subprocess.Popen[bytes]:
    script = tmp_path / "child.py"
    script.write_text(textwrap.dedent(CHILD), encoding="utf-8")
    return subprocess.Popen(
        [sys.executable, str(script), str(HERE), str(Path(__file__)), str(tmp_path), mode]
    )


def test_two_processes_build_once(tmp_path: Path) -> None:
    make_tree(tmp_path / "root")
    both = [child(tmp_path, "live"), child(tmp_path, "live")]
    assert [p.wait(timeout=120) for p in both] == [0, 0]
    assert len((tmp_path / "builds.log").read_text().split()) == 1
    assert len(list(tmp_path.glob("child-*/t.db"))) == 2


def test_a_killed_build_is_not_used(tmp_path: Path) -> None:
    make_tree(tmp_path / "root")
    assert child(tmp_path, "die").wait(timeout=120) == -signal.SIGKILL
    left = [p.name for p in (tmp_path / "cache").iterdir() if p.is_dir()]
    assert left and all(name.endswith(".partial") for name in left)
    assert child(tmp_path, "live").wait(timeout=120) == 0
    assert len((tmp_path / "builds.log").read_text().split()) == 2
    (entry,) = [p for p in (tmp_path / "cache").iterdir() if p.is_dir()]
    assert not entry.name.endswith(".partial")
    assert json.loads((entry / "manifest.json").read_text())


#: What differs between two real builds of one seed: ids, times and salted or random digests.
MACHINE = re.compile(
    r"scrypt\$[^\"']+|\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)?"
    r"|[0-9A-HJKMNP-TV-Z]{26}|[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}"
    r"|[0-9a-f]{32,}"
)


def tables(db: Path) -> dict[str, tuple[str, list[str]]]:
    conn = sqlite3.connect(db)
    try:
        found = conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'").fetchall()
        return {
            name: (
                str(sql),
                sorted(
                    MACHINE.sub("*", repr(row))
                    for row in conn.execute(f'SELECT * FROM "{name}"')  # noqa: S608
                ),
            )
            for name, sql in found
        }
    finally:
        conn.close()


def test_a_hit_equals_a_fresh_build_of_the_generator(
    tmp_path: Path, demo_world: Callable[..., subprocess.CompletedProcess[str]]
) -> None:
    env = {**os.environ, "TL_ENV": "dev", "PYTHONPATH": str(ROOT)}

    def generate(name: str, run: Callable[..., subprocess.CompletedProcess[str]]) -> Path:
        cmd = [sys.executable, "-m", "dev.seed.demo_project", "--sections", "core"]
        cmd += ["--db", str(tmp_path / f"{name}.db"), "--objects", str(tmp_path / f"o-{name}")]
        done = run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=240)
        assert done.returncode == 0, done.stderr[-2000:]
        return tmp_path / f"{name}.db"

    generate("first", demo_world)  # builds, unless this key is already stored
    hit = tables(generate("hit", demo_world))
    fresh = tables(generate("fresh", subprocess.run))
    assert hit.keys() == fresh.keys()
    assert sum(len(rows) for _, rows in hit.values()) > 20
    for name in hit:
        assert hit[name] == fresh[name], name

    def files(name: str) -> list[str]:
        top = tmp_path / f"o-{name}"
        return sorted(MACHINE.sub("*", p.relative_to(top).as_posix()) for p in top.rglob("*"))

    assert files("hit") == files("fresh")
