"""dev/gate.sh per-part ok-keys, live lines and dead-scratch cleanup on a fixture repo (P2-UX2-G1).

The fixture has two parts (tl-a, tl-b), a conftest, a helper module, a schema file, a product file
and docs, and a `uv` stub that runs pytest from the current interpreter.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PASS_TEST = "def test_ok() -> None:\n    pass\n"
UV_STUB = '#!/usr/bin/env bash\n[ "$1" = run ] && shift\nexec "$@"\n'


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


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        self.tmp = tmp_path / "scratch"
        self.tmp.mkdir()
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        for name, body in (("uv", UV_STUB), ("systemd-run", "#!/usr/bin/env bash\nexit 1\n")):
            (bin_dir / name).write_text(body, encoding="utf-8")
            (bin_dir / name).chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TL_", "GIT_"))}
        env["PATH"] = os.pathsep.join([str(bin_dir), str(Path(sys.executable).parent), env["PATH"]])
        env["TL_HEAVY_LOCK_DIR"] = str(tmp_path / "locks")
        env["TMPDIR"] = str(self.tmp)
        env["PYTEST_ADDOPTS"] = ""
        self.env = env
        _git(self.repo, "init", "-q")
        self.write(".gitignore", ".gate/\n__pycache__/\n.pytest_cache/\n")
        for rel in ("dev/gate.sh", "dev/lib/heavy.sh"):
            self.write(rel, (REPO / rel).read_text(encoding="utf-8"))
        self.write("packages/tl-a/tests/test_a.py", PASS_TEST)
        self.write("packages/tl-b/tests/test_b.py", PASS_TEST)
        self.write("packages/tl-b/tests/helper.py", "X = 1\n")
        self.write("packages/tl-a/tests/conftest.py", "")
        self.write("packages/tl-a/src/prod.py", "Y = 1\n")
        self.write("schema/core/s.yaml", "a: 1\n")
        self.write("docs/reports/P/r.md", "r\n")
        self.write("docs/runbooks/rb.md", "r\n")
        self.write(".github/workflows/ci.yml", "a: 1\n")
        self.write("docs/reports/P2-TOOLS/durations-baseline.txt", "a 1\n")
        self.write("docs/tickets/P/STATE.md", "s\n")
        self.write("dev/tools/test_map.py", "Z = 1\n")
        self.write("dev/tools/test_helper.py", "Z = 1\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def gate(self) -> tuple[int, list[str]]:
        proc = subprocess.run(
            ["bash", "dev/gate.sh"],
            cwd=self.repo,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
            check=False,
        )
        return proc.returncode, proc.stdout.splitlines()

    def keys(self) -> dict[str, str]:
        ok = self.repo / ".gate" / "ok" / "sqlite"
        return {p.name: p.read_text(encoding="utf-8") for p in ok.iterdir()}


def _run_and_keys(fx: Fixture, parts: set[str] | None = None) -> dict[str, str]:
    rc, lines = fx.gate()
    assert rc == 0, lines
    keys = fx.keys()
    assert set(keys) == (parts or {"tl-a", "tl-b"})
    return keys


def test_other_parts_test_file_keeps_this_parts_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    before = _run_and_keys(fx)
    fx.write("packages/tl-b/tests/test_b.py", PASS_TEST + "\n# edit\n")
    after = _run_and_keys(fx)
    assert after["tl-a"] == before["tl-a"]
    assert after["tl-b"] != before["tl-b"]


def test_shared_inputs_change_every_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    before = _run_and_keys(fx)
    for rel in (
        "packages/tl-b/tests/helper.py",
        "packages/tl-a/tests/conftest.py",
        "packages/tl-a/src/prod.py",
        "schema/core/s.yaml",
        "docs/runbooks/rb.md",
        ".github/workflows/ci.yml",
        "docs/reports/P2-TOOLS/durations-baseline.txt",
        "dev/tools/test_map.py",  # product code that only looks like a test
        "dev/tools/test_helper.py",
    ):
        fx.write(rel, "# changed\n")
        after = _run_and_keys(fx)
        assert after["tl-a"] != before["tl-a"], rel
        assert after["tl-b"] != before["tl-b"], rel
        before = after


def test_reports_tickets_and_memory_edits_change_no_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    before = _run_and_keys(fx)
    fx.write("docs/reports/P/r.md", "changed\n")
    fx.write("docs/reports/P/new.md", "new\n")
    fx.write("docs/memory/LEARNINGS.md", "m\n")
    _git(fx.repo, "add", "-A")
    _git(fx.repo, "commit", "-q", "-m", "docs")
    assert _run_and_keys(fx) == before
    rc, lines = fx.gate()
    assert rc == 0
    assert "part tl-a: skip (ok)" in lines and "part tl-b: skip (ok)" in lines


def test_ci_durations_edits_change_no_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    before = _run_and_keys(fx)
    fx.write("docs/reports/P/ci-durations.txt", "tl-a 100 h\n")
    _git(fx.repo, "add", "-A")
    _git(fx.repo, "commit", "-q", "-m", "durations")
    assert _run_and_keys(fx) == before
    rc, lines = fx.gate()
    assert rc == 0
    assert "part tl-a: skip (ok)" in lines and "part tl-b: skip (ok)" in lines
    fx.write("docs/reports/P/ci-durations.csv", "part,sec\n")  # not excluded: every key changes
    after = _run_and_keys(fx)
    assert after["tl-a"] != before["tl-a"]
    assert after["tl-b"] != before["tl-b"]


def test_tickets_stay_in_the_key_and_split_directories_share_a_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    for i in range(1, 17):
        fx.write(f"packages/tl-api/tests/test_f{i}.py", PASS_TEST)
    parts = {"tl-a", "tl-b", *(f"tl-api-{i}" for i in range(1, 9))}
    before = _run_and_keys(fx, parts)
    fx.write("docs/tickets/P/STATE.md", "changed\n")  # tickets are read by demos
    after = _run_and_keys(fx, parts)
    assert all(after[k] != before[k] for k in parts)
    before = after
    fx.write("packages/tl-api/tests/test_f16.py", PASS_TEST + "# edit\n")  # last chunk's file
    after = _run_and_keys(fx, parts)
    for (
        k
    ) in parts:  # every chunk of the split directory sees it (sibling imports); other parts do not
        assert (after[k] != before[k]) == k.startswith("tl-api-"), k


def test_no_code_or_test_reads_an_excluded_doc() -> None:
    """Every `docs/...` path literal in code, scripts, tests and CI that names an existing file or
    directory must not hold a file the key leaves out (docs/reports/*/*.md, docs/memory/**).
    Tools that only walk git history or build paths from placeholders are listed."""
    files = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.split("\0")
    tracked = {f for f in files if f}

    def excluded(f: str) -> bool:
        parts = f.split("/")
        if f.startswith("docs/memory/"):
            return True
        if f.startswith("docs/reports/") and len(parts) == 4 and f.endswith(".md"):
            return True
        return False

    gone = sorted(f for f in tracked if excluded(f))
    assert gone, "the exclusion matches nothing: the guard is stale"
    allowed = {  # (reader, literal): reads history or placeholders, not the working tree of a part
        ("dev/perf/ux_bench.py", "docs/reports/perf/P1-UX-perf.md"),  # written, not read
        ("justfile", "docs/reports/perf/P1-UX-perf.md"),  # the same file, named as the bench output
    }
    skipped = {  # git-history tools and the gate itself: they name the dirs only
        "dev/gate.sh",
        "dev/gate-changed.sh",
        "dev/commit-check.sh",
        "dev/review-pack.sh",
        "dev/state.sh",
        "dev/tests/test_commit_check.py",  # paths inside its own fixture repo
    }
    literal = re.compile(r"docs/[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)*")
    readers = [
        f
        for f in sorted(tracked)
        if (f.endswith((".py", ".sh", ".yml")) or f == "justfile")
        and not f.startswith(("docs/", "dev/tests/test_gate_keys.py"))
        and (
            f.startswith(("dev/", ".github/", "tests/", "packages/"))
            or f == "justfile"
            or f == "conftest.py"
        )
    ]
    bad: list[str] = []
    for rd in readers:
        if rd in skipped:
            continue
        text = (REPO / rd).read_text(encoding="utf-8", errors="ignore")
        for lit in set(literal.findall(text)):
            if (rd, lit) in allowed:
                continue
            hit = [g for g in gone if g == lit or g.startswith(lit.rstrip("/") + "/")]
            if hit:
                bad.append(f"{rd}: {lit} -> {hit[0]}")
    assert not bad, "\n".join(bad[:20])


def test_live_lines_and_dead_scratch_cleanup(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    dead = fx.tmp / "pt-gate-2999999999-tl-a"  # no such pid (above any pid_max)
    live = fx.tmp / f"pt-gate-{os.getpid()}-tl-a"  # this test process is alive
    other = fx.tmp / "pytest-of-root"
    for d in (dead, live, other):
        d.mkdir()
        (d / "f").write_text("x", encoding="utf-8")
    rc, lines = fx.gate()
    assert rc == 0, lines
    assert not dead.exists()
    assert live.is_dir() and other.is_dir()
    assert f"gate: removed dead scratch {dead}" in lines
    summary = (fx.repo / ".gate" / "summary-live.txt").read_text(encoding="utf-8").splitlines()
    assert [ln for ln in summary if ln.startswith("part ")] == [
        ln for ln in lines if ln.startswith("part ")
    ]
    assert len([ln for ln in summary if ln.startswith("part tl-a: exit 0")]) == 1
