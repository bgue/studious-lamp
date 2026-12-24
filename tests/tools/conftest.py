"""The demo project, built once per source state and handed to each test as a copy (P2-CI-SP3).

``demo_world`` stands in for ``subprocess.run`` on a ``python -m dev.seed.demo_project`` command
with ``--db`` and ``--objects``. The first call for a key runs the generator into
``.gate/demo-world/<key>/``; later calls copy that entry to the paths the command names (the
database by SQLite's backup API, every uploaded file copied), so no test sees the stored files.

The key covers every source the generator can read, the other arguments, every ``TL_*`` variable
of the build, the installed distributions and the day. An entry is published by one rename after
its checks, is read-only, carries a manifest of file hashes, and every entry a session used is
checked again when the session ends. ``TL_TEST_WORLD_CACHE=0`` turns the cache off.

A test that compares two builds keeps its second build a real ``subprocess.run``.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIRNAME = "demo-world"
MAX_AGE_S = 86400.0
MANIFEST = "manifest.json"
RESULT = "result.json"
DB_NAME = "demo.db"
OBJECTS = "objects"
#: Knobs of the test run that the generator never reads. They differ from part to part, so the
#: build does not get them (and they are therefore not in the key). Every other ``TL_*`` is both.
_HARNESS_PREFIXES = ("TL_GATE_", "TL_TEST_", "TL_HEAVY_")
_HARNESS_NAMES = ("TL_SESSION_FILE",)
#: Everything the generator can read, relative to the repository root.
_SOURCE_PATHS = (
    "packages",
    "schema",
    "dev/__init__.py",
    "dev/seed",
    "uv.lock",
    "pyproject.toml",
    "tests/tools/conftest.py",
)
_SKIP_DIRS = ("__pycache__", "node_modules", ".ruff_cache", ".pytest_cache")

Run = Callable[..., "subprocess.CompletedProcess[str]"]


class StoredEntryChangedError(AssertionError):
    """A stored entry that this session used no longer matches its manifest."""


def _is_package_tests(relative: tuple[str, ...]) -> bool:
    """``packages/<p>/tests`` or ``packages/tl-modules/<m>/tests``: the generator reads neither."""
    if relative[0] != "packages" or relative[-1] != "tests":
        return False
    return len(relative) == 3 or (len(relative) == 4 and relative[1] == "tl-modules")


def source_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for name in _SOURCE_PATHS:
        top = root / name
        if top.is_file():
            found.append(top)
            continue
        for here, dirs, files in os.walk(top, followlinks=True):
            parts = Path(here).relative_to(root).parts
            dirs[:] = [
                d for d in dirs if d not in _SKIP_DIRS and not _is_package_tests((*parts, d))
            ]
            found.extend(Path(here) / f for f in files if not f.endswith(".pyc"))
    return sorted(found)


def source_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in source_files(root):
        data = path.read_bytes()
        digest.update(f"{path.relative_to(root).as_posix()}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def build_env(env: Mapping[str, str]) -> dict[str, str]:
    return {
        name: value
        for name, value in env.items()
        if not name.startswith(_HARNESS_PREFIXES) and name not in _HARNESS_NAMES
    }


def split_command(cmd: Sequence[str]) -> tuple[Path, Path, list[str]] | None:
    """``--db``, ``--objects`` and the other words; None: not a command the cache takes."""
    rest: list[str] = []
    named: dict[str, str] = {}
    words = iter(cmd)
    for word in words:
        if word in ("--db", "--objects"):
            value = next(words, None)
            if value is None or word in named:
                return None
            named[word] = value
        else:
            rest.append(word)
    if set(named) != {"--db", "--objects"} or "dev.seed.demo_project" not in rest:
        return None
    return Path(named["--db"]), Path(named["--objects"]), rest


def _is_fresh(db: Path, objects: Path) -> bool:
    """A target that holds something is the generator's to refuse or extend, not ours."""
    if not (db.is_absolute() and objects.is_absolute()):
        return False
    if any(Path(f"{db}{side}").exists() for side in ("", "-wal", "-shm", "-journal")):
        return False
    return not objects.exists() or (objects.is_dir() and not any(objects.iterdir()))


def _file_hashes(entry: Path) -> dict[str, str]:
    return {
        path.relative_to(entry).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(entry.rglob("*"))
        if path.is_file() and path != entry / MANIFEST
    }


def entry_is_intact(entry: Path) -> bool:
    try:
        stored = json.loads((entry / MANIFEST).read_text(encoding="utf-8"))
        return stored == _file_hashes(entry)
    except (OSError, ValueError):
        return False


def _remove(tree: Path) -> None:
    """Delete a tree that may be read-only."""
    if not tree.exists():
        return
    for here, _, _ in os.walk(tree):
        os.chmod(here, 0o755)
    shutil.rmtree(tree, ignore_errors=True)


def _make_read_only(entry: Path) -> None:
    for path in sorted(entry.rglob("*"), reverse=True):
        path.chmod(0o555 if path.is_dir() else 0o444)


class DemoWorldCache:
    def __init__(self, directory: Path, *, root: Path = ROOT, run: Run = subprocess.run) -> None:
        self.directory = directory
        self.root = root
        self.build = run
        self.used: set[Path] = set()
        self._swept = False

    # --- the key ------------------------------------------------------------------------------

    def key(self, rest: Sequence[str], env: Mapping[str, str]) -> str:
        """``env`` is the environment of the build (see ``build_env``)."""
        facts = {
            "args": list(rest),
            "env": {
                k: v for k, v in env.items() if k.startswith("TL_") or k in ("PYTHONPATH", "TZ")
            },
            "sources": source_hash(self.root),
            "python": sys.version,
            "sqlite": sqlite3.sqlite_version,
            "installed": sorted(
                {f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions()}
            ),
            # sections stamp some rows with the wall clock: never reuse another day's project
            "day": [date.today().isoformat(), datetime.now(UTC).date().isoformat()],
        }
        return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()[:32]

    # --- the call, in place of subprocess.run ---------------------------------------------------

    def __call__(self, cmd: Sequence[str], **options: Any) -> subprocess.CompletedProcess[str]:
        env = dict(options.get("env") or os.environ)
        parsed = split_command(cmd)
        if (
            parsed is None
            or os.environ.get("TL_TEST_WORLD_CACHE") == "0"
            or not _is_fresh(parsed[0], parsed[1])
        ):
            return self.build(cmd, **options)
        db, objects, rest = parsed
        child = build_env(env)
        key = self.key(rest, child)
        self.directory.mkdir(parents=True, exist_ok=True)
        if not self._swept:
            self._swept = True
            self.sweep()
        entry = self.directory / key
        with open(self.directory / f"{key}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if entry.exists() and not entry_is_intact(entry):
                if entry in self.used:
                    raise StoredEntryChangedError(f"stored demo project changed: {entry}")
                _remove(entry)
            if not entry.exists():
                failed = self._build(entry, rest, child, options)
                if failed is not None:  # not stored: run it where the test asked, unchanged
                    return failed if failed.returncode else self.build(cmd, **options)
            self.used.add(entry)
            return self._hand_out(entry, cmd, db, objects)

    def _build(
        self, entry: Path, rest: list[str], env: dict[str, str], options: dict[str, Any]
    ) -> subprocess.CompletedProcess[str] | None:
        """Fill ``entry``; None when done. The caller holds the lock of the key."""
        for left in self.directory.glob(f"{entry.name}.*.partial"):
            _remove(left)  # a killed build of this key: its builder no longer holds the lock
        partial = self.directory / f"{entry.name}.{os.getpid()}.partial"
        partial.mkdir()
        try:
            db, objects = partial / DB_NAME, partial / OBJECTS
            # a child of the build never sees the developer's `tl login` file (conftest.py)
            env = {**env, "TL_SESSION_FILE": str(partial.with_suffix(".session"))}
            done = self.build(
                [*rest, "--db", str(db), "--objects", str(objects)], **{**options, "env": env}
            )
            if done.returncode != 0:
                return done
            known = {DB_NAME, f"{DB_NAME}-wal", f"{DB_NAME}-shm", OBJECTS}
            if not db.is_file() or {p.name for p in partial.iterdir()} - known:
                return done  # it wrote something the copy would not carry
            conn = sqlite3.connect(db)
            try:
                sound = conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                conn.execute("PRAGMA journal_mode=DELETE")  # one file, readable without a -shm
            finally:
                conn.close()
            if not sound or self.key(rest, build_env(options.get("env") or os.environ)) != (
                entry.name
            ):
                return done  # broken, or a source changed while it was built
            (partial / RESULT).write_text(
                json.dumps({"stdout": done.stdout, "stderr": done.stderr}), encoding="utf-8"
            )
            (partial / MANIFEST).write_text(json.dumps(_file_hashes(partial)), encoding="utf-8")
            _make_read_only(partial)
            os.rename(partial, entry)  # atomic: a reader sees a whole entry or none
            entry.chmod(0o555)
            return None
        finally:
            _remove(partial)

    def _hand_out(
        self, entry: Path, cmd: Sequence[str], db: Path, objects: Path
    ) -> subprocess.CompletedProcess[str]:
        result = json.loads((entry / RESULT).read_text(encoding="utf-8"))
        db.parent.mkdir(parents=True, exist_ok=True)
        source = sqlite3.connect(f"file:{entry / DB_NAME}?mode=ro&immutable=1", uri=True)
        try:
            dest = sqlite3.connect(db)
            try:
                source.backup(dest)
                dest.execute("PRAGMA journal_mode=WAL")  # the state the generator leaves
            finally:
                dest.close()
        finally:
            source.close()
        stored = entry / OBJECTS
        if stored.is_dir():
            objects.mkdir(parents=True, exist_ok=True)
            for path in sorted(stored.rglob("*")):  # a directory sorts before what it holds
                target = objects / path.relative_to(stored)
                if path.is_dir():
                    target.mkdir(exist_ok=True)
                else:
                    shutil.copyfile(path, target)  # contents only: the copy is writable
        return subprocess.CompletedProcess(list(cmd), 0, result["stdout"], result["stderr"])

    # --- housekeeping ---------------------------------------------------------------------------

    def sweep(self) -> None:
        """Remove entries and leftovers older than a day that no one is using."""
        cutoff = time.time() - MAX_AGE_S
        for path in list(self.directory.iterdir()):
            if not path.is_dir() or path.stat().st_mtime >= cutoff:
                continue
            key = path.name.split(".")[0]
            with open(self.directory / f"{key}.lock", "w") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    continue
                _remove(path)

    def verify(self) -> None:
        """Every entry this session used still matches; a changed one is removed and reported."""
        changed = [entry for entry in sorted(self.used) if not entry_is_intact(entry)]
        for entry in changed:
            _remove(entry)
        if changed:
            raise StoredEntryChangedError(f"stored demo project changed: {changed}")


@pytest.fixture(scope="session")
def demo_world() -> Iterator[DemoWorldCache]:
    cache = DemoWorldCache(ROOT / ".gate" / CACHE_DIRNAME)
    yield cache
    cache.verify()
