"""dev/gate.sh parts, ok-keys and heavy slots on a fixture repo in tmp_path (P2-TOOLS-T1).

The fixture has three tiny test directories and a `uv` stub that runs pytest from the current
interpreter. The locks live in tmp_path. Nothing here touches the real suite or the real slots.
"""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PASS_TEST = "def test_ok() -> None:\n    pass\n"
FAIL_TEST = "def test_bad() -> None:\n    assert False\n"
UV_STUB = '#!/usr/bin/env bash\n[ "$1" = run ] && shift\nexec "$@"\n'
PARTS = ["tl-a", "tl-b", "tests-c"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=f",
            "-c",
            "user.email=f@x.invalid",
            *args,
        ],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        self.locks = tmp_path / "locks"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "uv").write_text(UV_STUB, encoding="utf-8")
        (bin_dir / "uv").chmod(0o755)
        (bin_dir / "systemd-run").write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
        (bin_dir / "systemd-run").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TL_", "GIT_"))}
        env["PATH"] = os.pathsep.join([str(bin_dir), str(Path(sys.executable).parent), env["PATH"]])
        env["TL_HEAVY_LOCK_DIR"] = str(self.locks)
        env["PYTEST_ADDOPTS"] = ""
        self.env = env
        _git(self.repo, "init", "-q")
        _write(self.repo, ".gitignore", ".gate/\n__pycache__/\n.pytest_cache/\n")
        for rel in ("dev/gate.sh", "dev/lib/heavy.sh"):
            _write(self.repo, rel, (REPO / rel).read_text(encoding="utf-8"))
        _write(self.repo, "packages/tl-a/tests/test_a.py", PASS_TEST)
        _write(self.repo, "packages/tl-b/tests/test_b.py", PASS_TEST)
        _write(self.repo, "tests/c/test_c.py", PASS_TEST)
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")

    def start(self, *args: str, **env: str) -> subprocess.Popen[str]:
        return subprocess.Popen(
            ["bash", "dev/gate.sh", *args],
            cwd=self.repo,
            env={**self.env, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def run(self, *args: str, **env: str) -> tuple[int, list[str]]:
        proc = self.start(*args, **env)
        out, _ = proc.communicate(timeout=120)
        return proc.returncode, out.splitlines()


def _skipped(lines: list[str]) -> list[str]:
    return [ln.split()[1].rstrip(":") for ln in lines if ln.endswith("skip (ok)")]


def test_list_parts_pinned(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    rc, lines = fx.run("--list-parts")
    assert rc == 0
    assert lines == PARTS
    assert not (fx.repo / ".gate").exists()


def test_api_and_cli_split_into_file_chunks(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    for i in range(1, 17):
        _write(fx.repo, f"packages/tl-api/tests/test_f{i}.py", PASS_TEST)
        _write(fx.repo, f"packages/tl-cli/tests/test_f{i}.py", PASS_TEST)
    rc, lines = fx.run("--list-parts")
    assert rc == 0
    assert lines == [
        "tl-a", *[f"tl-api-{i}" for i in range(1, 9)],
        "tl-b", *[f"tl-cli-{i}" for i in range(1, 9)], "tests-c",
    ]  # fmt: skip
    rc, lines = fx.run("--part", "tl-api-1", "--fresh")
    assert rc == 0
    log = (fx.repo / ".gate" / "tl-api-1.log").read_text(encoding="utf-8")
    assert "2 passed" in log  # 16 files in 8 chunks: 2 each


def test_skip_on_rerun(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    rc, lines = fx.run()
    assert rc == 0 and lines[-1] == "gate: PASS"
    assert _skipped(lines) == []
    for part in PARTS:
        assert (fx.repo / ".gate" / "ok" / "sqlite" / part).is_file()
        assert (fx.repo / ".gate" / "durations" / f"{part}.txt").is_file()
    rc, lines = fx.run()
    assert rc == 0 and lines[-1] == "gate: PASS"
    assert _skipped(lines) == PARTS
    assert "part tl-a: skip (ok)" in lines


def test_resume_after_kill_runs_only_missing_part(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    (fx.repo / ".gate" / "ok" / "sqlite" / "tests-c").unlink()
    rc, lines = fx.run()
    assert rc == 0
    assert _skipped(lines) == ["tl-a", "tl-b"]
    assert any(ln.startswith("part tests-c: exit 0") for ln in lines)


def test_changed_tracked_file_invalidates(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    _write(fx.repo, "packages/tl-a/tests/test_a.py", PASS_TEST + "\n# edit\n")
    rc, lines = fx.run()
    # a test file re-runs only its own part (per-part keys, P2-UX2-G1: see test_gate_keys.py)
    assert rc == 0 and _skipped(lines) == ["tl-b", "tests-c"]


def test_new_untracked_file_invalidates(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    _write(fx.repo, "scratch.txt", "new\n")
    rc, lines = fx.run()
    assert rc == 0 and _skipped(lines) == []
    # an ignored file does not
    _write(fx.repo, ".gate/noise.txt", "x\n")
    assert _skipped(fx.run()[1]) == PARTS


def test_commit_invalidates(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    _git(fx.repo, "commit", "-q", "--allow-empty", "-m", "empty")
    # same tree: the key is the tree, not the commit, so the parts still skip
    assert _skipped(fx.run()[1]) == PARTS


def test_env_mode_and_args_invalidate(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    assert _skipped(fx.run("--part", "tl-a")[1]) == ["tl-a"]
    assert _skipped(fx.run("--part", "tl-a", TL_TEST_ADAPTERS="sqlite")[1]) == []
    assert _skipped(fx.run("--part", "tl-a", TL_PERF="1")[1]) == []
    assert _skipped(fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-n 0")[1]) == []
    # each variant above overwrote the key; run the base again, then a different extra arg
    assert fx.run("--part", "tl-a")[0] == 0
    assert _skipped(fx.run("--part", "tl-a")[1]) == ["tl-a"]
    assert _skipped(fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-x")[1]) == []
    assert _skipped(fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-x")[1]) == ["tl-a"]
    assert _skipped(fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-x --maxfail=2")[1]) == []


def test_postgres_and_sqlite_keys_are_separate(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    bin_dir = tmp_path / "bin"
    (bin_dir / "pg_isready").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (bin_dir / "pg_isready").chmod(0o755)
    assert fx.run("--part", "tl-a")[0] == 0
    rc, _ = fx.run("--part", "tl-a", "--postgres")
    # --adapters is a repo conftest option: the bare fixture refuses it, a red part with no key
    assert rc != 0
    assert not (fx.repo / ".gate" / "ok" / "postgres" / "tl-a").exists()
    assert (fx.repo / ".gate" / "ok" / "sqlite" / "tl-a").is_file()
    _write(
        fx.repo,
        "conftest.py",
        'def pytest_addoption(parser):\n    parser.addoption("--adapters")\n',
    )
    assert fx.run("--part", "tl-a")[0] == 0
    assert fx.run("--part", "tl-a", "--postgres")[0] == 0
    assert (fx.repo / ".gate" / "ok" / "postgres" / "tl-a").is_file()
    assert _skipped(fx.run("--part", "tl-a")[1]) == ["tl-a"]
    assert _skipped(fx.run("--part", "tl-a", "--postgres")[1]) == ["tl-a"]


def test_failing_part_leaves_no_key_and_keeps_log(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(fx.repo, "packages/tl-b/tests/test_b.py", FAIL_TEST)
    rc, lines = fx.run()
    assert rc == 1 and lines[-1] == "gate: FAIL"
    assert any(ln.startswith("FAILED ") and "test_bad" in ln for ln in lines)
    ok = fx.repo / ".gate" / "ok" / "sqlite"
    assert (ok / "tl-a").is_file() and (ok / "tests-c").is_file()
    assert not (ok / "tl-b").exists()
    assert "test_bad" in (fx.repo / ".gate" / "tl-b.log").read_text(encoding="utf-8")
    # fix it: only the red part runs again
    _write(fx.repo, "packages/tl-b/tests/test_b.py", PASS_TEST)
    rc, lines = fx.run()
    assert rc == 0  # the edit changed the tree, so every part reruns
    _write(fx.repo, "packages/tl-b/tests/test_b.py", FAIL_TEST)
    assert fx.run("--part", "tl-b")[0] == 1
    assert not (ok / "tl-b").exists()


def test_fresh_clears_keys(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run()[0] == 0
    rc, lines = fx.run("--fresh")
    assert rc == 0 and _skipped(lines) == []


def test_paths_run_writes_no_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    rc, lines = fx.run("tests/c")
    assert rc == 0
    assert lines[0].startswith("part 1: exit 0, 1 passed")
    assert lines[-1] == "gate: PASS"
    assert not (fx.repo / ".gate" / "ok").exists()


def test_memory_kill_is_environment_not_failure(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "def test_m() -> None:\n    import os\n    os.kill(os.getpid(), 9)\n",
    )
    rc, lines = fx.run("--part", "tl-a")
    assert rc == 4
    assert "part tl-a: exit 137 (memory)" in lines
    assert any(ln.startswith("ge:") for ln in lines)
    assert lines[-1] == "gate: FAIL"
    assert not (fx.repo / ".gate" / "ok" / "sqlite" / "tl-a").exists()


def test_held_heavy_slots_make_a_run_wait(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    fx.locks.mkdir()
    held = []
    for name in ("tl-heavy.lock", "tl-heavy.2.lock"):
        fd = os.open(fx.locks / name, os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        held.append(fd)
    proc = fx.start("--part", "tl-a")
    try:
        time.sleep(1.5)
        assert proc.poll() is None, "ran while both slots were held"
    finally:
        for fd in held:
            os.close(fd)
    out, _ = proc.communicate(timeout=60)
    assert proc.returncode == 0, out
    assert not (fx.locks / "tl-heavy.3.lock").exists()


@pytest.mark.parametrize("freed", [0, 1])
def test_a_waiting_run_takes_whichever_slot_frees_first(tmp_path: Path, freed: int) -> None:
    fx = Fixture(tmp_path)
    fx.locks.mkdir()
    fds = []
    for name in ("tl-heavy.lock", "tl-heavy.2.lock"):
        fds.append(os.open(fx.locks / name, os.O_RDWR | os.O_CREAT))
        fcntl.flock(fds[-1], fcntl.LOCK_EX)
    proc = fx.start("--part", "tl-a")
    try:
        time.sleep(3)
        assert proc.poll() is None, "ran while both slots were held"
        os.close(fds.pop(freed))  # the other slot stays held
        out, _ = proc.communicate(timeout=60)
        assert proc.returncode == 0, out
        assert not (fx.locks / "tl-heavy.3.lock").exists()
    finally:
        for fd in fds:
            os.close(fd)
        if proc.poll() is None:
            proc.kill()


def test_one_free_slot_runs_at_once(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    fx.locks.mkdir()
    fd = os.open(fx.locks / "tl-heavy.lock", os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        rc, _ = fx.run("--part", "tl-a")
        assert rc == 0
    finally:
        os.close(fd)


def test_locked_caller_takes_no_slot(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    rc, _ = fx.run("--part", "tl-a", TL_GATE_LOCKED="1")
    assert rc == 0
    assert not fx.locks.exists()


def test_any_tl_variable_invalidates(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    assert fx.run("--part", "tl-a")[0] == 0
    assert _skipped(fx.run("--part", "tl-a")[1]) == ["tl-a"]
    assert _skipped(fx.run("--part", "tl-a", TL_PAYLOAD_VALIDATION="off")[1]) == []
    assert _skipped(fx.run("--part", "tl-a", TL_PAYLOAD_VALIDATION="off")[1]) == ["tl-a"]
    assert (
        _skipped(fx.run("--part", "tl-a", TL_PAYLOAD_VALIDATION="off", TL_S3_SECRET="a")[1]) == []
    )
    assert (
        _skipped(fx.run("--part", "tl-a", TL_PAYLOAD_VALIDATION="off", TL_S3_SECRET="b")[1]) == []
    )
    # the gate's own knobs are not part of the key
    run = fx.run("--part", "tl-a", TL_PAYLOAD_VALIDATION="off", TL_S3_SECRET="b", TL_GATE_MEM="3G")
    assert _skipped(run[1]) == ["tl-a"]


def test_no_memory_cap_is_loud(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _, lines = fx.run("--part", "tl-a")
    assert lines[-2:] == ["gate: no memory cap (systemd-run unavailable)", "gate: PASS"]


def test_test_raising_memory_error_is_a_test_failure(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo, "packages/tl-a/tests/test_a.py", "def test_m() -> None:\n    raise MemoryError\n"
    )
    rc, lines = fx.run("--part", "tl-a")
    assert rc == 1
    assert not any(ln.startswith("ge:") for ln in lines)


def _logging_uv(fx: Fixture, tmp_path: Path) -> Path:
    """A uv stub that records each pytest command line, then runs it."""
    log = tmp_path / "uv-args.txt"
    stub = (
        '#!/usr/bin/env bash\n[ "$1" = run ] && shift\n'
        f'echo "$*" >>"{log}"\n'
        # the stub's pytest has no syrupy: drop the one flag under test before running
        'args=(); for a in "$@"; do [ "$a" = --snapshot-warn-unused ] || args+=("$a"); done\n'
        'exec "${args[@]}"\n'
    )
    (tmp_path / "bin" / "uv").write_text(stub, encoding="utf-8")
    return log


def test_chunked_parts_warn_on_unused_snapshots_and_unchunked_runs_do_not(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    for i in range(1, 5):
        _write(fx.repo, f"packages/tl-tui/tests/test_f{i}.py", PASS_TEST)
    log = _logging_uv(fx, tmp_path)
    assert fx.run("--part", "tl-tui-1", "--fresh")[0] == 0
    assert fx.run("--part", "tl-a", "--fresh")[0] == 0
    assert fx.run("packages/tl-tui/tests", "--fresh")[0] == 0
    chunked, whole, paths = log.read_text(encoding="utf-8").splitlines()
    assert "--snapshot-warn-unused" in chunked
    assert "--snapshot-warn-unused" not in whole
    assert "--snapshot-warn-unused" not in paths


# --- P2-TOOLS-T3: xdist workers, `--dist loadfile`, the outer and the per-test timeout --------

WORKER_TEST = (
    "import os\n"
    "import pytest\n\n"
    "@pytest.mark.parametrize('n', [1, 2, 3])\n"
    "def test_w(n: int) -> None:\n"
    "    with open(os.environ['TL_WORKER_LOG'], 'a') as out:\n"
    "        w = os.environ.get('PYTEST_XDIST_WORKER', 'none')\n"
    "        out.write(f\"{__file__.rsplit('/', 1)[-1]} {w}\\n\")\n"
)


def _worker_fixture(tmp_path: Path) -> tuple[Fixture, Path]:
    fx = Fixture(tmp_path)
    for i in range(1, 17):
        _write(fx.repo, f"packages/tl-api/tests/test_f{i}.py", WORKER_TEST)
        _write(fx.repo, f"packages/tl-cli/tests/test_f{i}.py", WORKER_TEST)
    _write(fx.repo, "packages/tl-a/tests/test_a.py", WORKER_TEST)
    return fx, tmp_path / "workers.log"


def _by_file(log: Path) -> dict[str, set[str]]:
    seen: dict[str, set[str]] = {}
    for line in log.read_text(encoding="utf-8").splitlines():
        name, worker = line.split()
        seen.setdefault(name, set()).add(worker)
    return seen


def test_xdist_parts_use_workers_and_loadfile_keeps_a_file_on_one_worker(tmp_path: Path) -> None:
    fx, log = _worker_fixture(tmp_path)
    rc, lines = fx.run("--part", "tl-api-1", "--fresh", TL_WORKER_LOG=str(log), TL_GATE_XDIST="2")
    assert rc == 0, lines
    seen = _by_file(log)
    assert set(seen) == {"test_f1.py", "test_f10.py"}  # the 16 files, 8 chunks, in name order
    for name, workers in seen.items():
        assert len(workers) == 1, f"{name} was split across workers {workers}"  # --dist loadfile
        assert workers <= {"gw0", "gw1"}


def test_other_directories_and_one_worker_run_serially(tmp_path: Path) -> None:
    fx, log = _worker_fixture(tmp_path)
    rc, _ = fx.run("--part", "tl-a", "--fresh", TL_WORKER_LOG=str(log), TL_GATE_XDIST="2")
    assert rc == 0
    assert _by_file(log) == {"test_a.py": {"none"}}
    log.unlink()
    rc, _ = fx.run("--part", "tl-cli-1", "--fresh", TL_WORKER_LOG=str(log), TL_GATE_XDIST="1")
    assert rc == 0
    assert set().union(*_by_file(log).values()) == {"none"}


def test_the_second_slot_taken_means_one_worker_unless_set(tmp_path: Path) -> None:
    fx, log = _worker_fixture(tmp_path)
    fx.locks.mkdir()
    fd = os.open(fx.locks / "tl-heavy.2.lock", os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        rc, _ = fx.run("--part", "tl-api-1", "--fresh", TL_WORKER_LOG=str(log))
        assert rc == 0
        assert set().union(*_by_file(log).values()) == {"none"}  # the other slot is busy: serial
        log.unlink()
        rc, _ = fx.run("--part", "tl-api-1", "--fresh", TL_WORKER_LOG=str(log), TL_GATE_XDIST="2")
        assert rc == 0
        assert set().union(*_by_file(log).values()) <= {"gw0", "gw1"}  # an explicit value wins
    finally:
        os.close(fd)
    log.unlink()
    rc, _ = fx.run("--part", "tl-api-1", "--fresh", TL_WORKER_LOG=str(log))
    assert rc == 0
    assert set().union(*_by_file(log).values()) <= {"gw0", "gw1"}  # both slots free: the default, 2


def test_the_worker_count_does_not_change_the_ok_key(tmp_path: Path) -> None:
    fx, log = _worker_fixture(tmp_path)
    rc, _ = fx.run("--part", "tl-api-1", "--fresh", TL_WORKER_LOG=str(log), TL_GATE_XDIST="2")
    assert rc == 0
    rc, lines = fx.run("--part", "tl-api-1", TL_WORKER_LOG=str(log), TL_GATE_XDIST="1")
    assert rc == 0
    assert "part tl-api-1: skip (ok)" in lines


def test_a_sleeping_test_fails_alone_and_the_part_summary_still_prints(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import time\n\ndef test_sleeps() -> None:\n    time.sleep(30)\n\n"
        "def test_after() -> None:\n    pass\n",
    )
    started = time.monotonic()
    rc, lines = fx.run(
        "--part", "tl-a", "--fresh", TL_GATE_PYTEST_ARGS="-o timeout=1 -o timeout_method=signal"
    )
    assert time.monotonic() - started < 25
    assert rc == 1
    assert any(ln.startswith("part tl-a: exit 1, 1 failed, 1 passed in ") for ln in lines), lines
    assert any("test_sleeps" in ln and "Timeout" in ln for ln in lines), lines
    assert "gate: FAIL" in lines


def test_the_outer_timeout_ends_a_part_a_blocked_thread_would_hang(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import threading, time\n\ndef test_blocks() -> None:\n"
        "    threading.Thread(target=time.sleep, args=(120,)).start()\n",
    )
    _write(fx.repo, "packages/tl-b/tests/test_b.py", PASS_TEST)
    started = time.monotonic()
    rc, lines = fx.run("--fresh", TL_GATE_PART_CAP="4")
    assert time.monotonic() - started < 60
    assert rc == 1
    assert any(ln.startswith("part tl-a: exit 124, (part timeout after 4s)") for ln in lines), lines
    assert any(ln.startswith("part tl-b: exit 0") for ln in lines), lines  # later parts still run


def test_a_part_cap_with_crashed_workers_in_the_log_is_red_not_memory(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import os, threading, time\n\ndef test_blocks() -> None:\n"
        "    os.write(2, b\"worker 'gw0' crashed\\nnode down: Not properly terminated\\n\")\n"
        "    threading.Thread(target=time.sleep, args=(120,)).start()\n",
    )
    rc, lines = fx.run("--part", "tl-a", "--fresh", TL_GATE_PART_CAP="4", TL_GATE_PYTEST_ARGS="-s")
    assert "worker 'gw0' crashed" in (fx.repo / ".gate" / "tl-a.log").read_text(encoding="utf-8")
    assert rc == 1, lines  # a test verdict, not 4 (environment)
    assert not any(ln.startswith("ge:") for ln in lines), lines
    assert any("(part timeout after 4s)" in ln for ln in lines), lines
    assert "gate: FAIL" in lines


_FAILED_AND_CRASHED = (
    "import os\n\ndef test_bad() -> None:\n"
    '    os.write(2, b"[gw0] node down: Not properly terminated\\n")\n'
    "    os.write(2, b\"worker 'gw0' crashed\\n\")\n"
    "    assert False\n"
)


def test_a_crashed_worker_next_to_a_real_failure_is_a_test_verdict(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(fx.repo, "packages/tl-a/tests/test_a.py", _FAILED_AND_CRASHED)
    rc, lines = fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-s")
    assert "worker 'gw0' crashed" in (fx.repo / ".gate" / "tl-a.log").read_text(encoding="utf-8")
    assert rc == 1, lines
    assert not any(ln.startswith("ge:") for ln in lines), lines
    assert not any("(memory)" in ln for ln in lines), lines


def test_a_crashed_worker_with_no_test_verdict_is_still_environment(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import os\n\ndef test_x() -> None:\n"
        "    os.write(2, b\"worker 'gw0' crashed\\nnode down: Not properly terminated\\n\")\n"
        "    os._exit(3)\n",
    )
    rc, lines = fx.run("--part", "tl-a", TL_GATE_PYTEST_ARGS="-s")
    assert rc == 4, lines
    assert any(ln.startswith("ge:") for ln in lines), lines


def test_a_segfault_is_a_crash_not_memory(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import os, signal\n\ndef test_s() -> None:\n    os.kill(os.getpid(), signal.SIGSEGV)\n",
    )
    rc, lines = fx.run("--part", "tl-a")
    assert rc == 1, lines
    assert "part tl-a: exit 139, (crash) " in "\n".join(lines) or any(
        "(crash)" in ln for ln in lines
    )
    assert not any(ln.startswith("ge:") for ln in lines), lines
    assert not any("(memory)" in ln for ln in lines), lines


def test_the_basetemp_and_index_copy_honour_tmpdir(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    tmp = tmp_path / "mytmp"
    tmp.mkdir()
    _write(
        fx.repo,
        "packages/tl-a/tests/test_a.py",
        "import sys\n\ndef test_t(tmp_path) -> None:\n    sys.stderr.write(f'BT={tmp_path}\\n')\n",
    )
    rc, _ = fx.run("--part", "tl-a", TMPDIR=str(tmp), TL_GATE_PYTEST_ARGS="-s")
    assert rc == 0
    assert f"BT={tmp}/pt-gate-" in (fx.repo / ".gate" / "tl-a.log").read_text(encoding="utf-8")
    assert list(tmp.glob("tl-gate-index.*")) == []  # the index copy is removed
