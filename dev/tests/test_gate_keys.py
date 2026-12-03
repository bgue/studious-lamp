"""dev/gate.sh per-part ok-keys, live lines and dead-scratch cleanup on a fixture repo (P2-UX2-G1).

The fixture has two parts (tl-a, tl-b), a conftest, a helper module, a schema file, a product file
and docs, and a `uv` stub that runs pytest from the current interpreter.
"""

from __future__ import annotations

import os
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


def _run_and_keys(fx: Fixture) -> dict[str, str]:
    rc, lines = fx.gate()
    assert rc == 0, lines
    keys = fx.keys()
    assert set(keys) == {"tl-a", "tl-b"}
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
    ):
        fx.write(rel, "# changed\n")
        after = _run_and_keys(fx)
        assert after["tl-a"] != before["tl-a"], rel
        assert after["tl-b"] != before["tl-b"], rel
        before = after


def test_reports_tickets_memory_and_ci_edits_change_no_key(tmp_path: Path) -> None:
    fx = Fixture(tmp_path)
    before = _run_and_keys(fx)
    fx.write("docs/reports/P/r.md", "changed\n")
    fx.write("docs/reports/P/new.md", "new\n")
    fx.write("docs/tickets/P/T1.md", "t\n")
    fx.write("docs/memory/LEARNINGS.md", "m\n")
    fx.write(".github/workflows/ci.yml", "a: 2\n")
    _git(fx.repo, "add", "-A")
    _git(fx.repo, "commit", "-q", "-m", "docs")
    assert _run_and_keys(fx) == before
    rc, lines = fx.gate()
    assert rc == 0
    assert "part tl-a: skip (ok)" in lines and "part tl-b: skip (ok)" in lines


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
