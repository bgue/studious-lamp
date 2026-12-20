"""dev/ci-durations.sh: part lines to "<part> <sec>" rows, the seed, usage (P2-CI-T3a).

A fake `gh` on PATH answers from a directory of canned files; no network is used.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "dev" / "ci-durations.sh"

FAKE_GH = """#!/usr/bin/env bash
echo "$*" >>"$FAKE_GH_DIR/calls.txt"
if [ -n "${FAKE_GH_FAIL:-}" ]; then echo "HTTP 401: Bad credentials" >&2; exit 1; fi
if [ "$1" = run ] && [ "$2" = download ]; then
  dest=""
  while [ $# -gt 0 ]; do
    case "$1" in -D) dest="$2"; shift ;; esac
    shift
  done
  cp -r "$FAKE_GH_DIR/art/." "$dest/"
  exit 0
fi
if [ "$1" = api ]; then
  case "$2" in
    */actions/runs/*/jobs) cat "$FAKE_GH_DIR/job-ids.txt" ;;
    */actions/jobs/*/logs)
      id="${2#*/actions/jobs/}"; id="${id%/logs}"
      cat "$FAKE_GH_DIR/job-$id.log" ;;
    *) echo "fake gh: unexpected api path $2" >&2; exit 1 ;;
  esac
  exit 0
fi
echo "fake gh: unexpected call $*" >&2
exit 1
"""

LIST_PARTS = "#!/usr/bin/env bash\nprintf '%s\\n' tl-a tl-b tl-c tl-d tl-e tl-f\n"


class Env:
    def __init__(self, tmp_path: Path) -> None:
        self.dir = tmp_path / "fake"
        self.dir.mkdir()
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(0o755)
        parts = self.dir / "parts.sh"
        parts.write_text(LIST_PARTS, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("TL_CI_", "FAKE_GH"))}
        env["PATH"] = os.pathsep.join(
            [str(self.bin), str(Path(sys.executable).parent), env["PATH"]]
        )
        env["FAKE_GH_DIR"] = str(self.dir)
        env["TL_CI_PARTS_CMD"] = f"bash {parts}"
        self.env = env

    def run(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            input=stdin,
            capture_output=True,
            text=True,
            env=self.env,
            check=False,
        )


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


TEXT = "\n".join(
    [
        "part tl-a: exit 1, 1 failed, 5 passed in 10.00s",  # red: not a row
        "part tl-b: skip (ok)",  # skipped: not a row
        "part 1: exit 0, 3 passed in 4.00s",  # all-digit name: not a row
        "2026-12-09T12:16:24.1606394Z part tl-c: exit 0, 241 passed in 356.33s (0:05:56)",
        "part tl-c: exit 0, 1 passed in 100.20s",  # duplicate: the larger (356) is kept
        "part tl-d: exit 0, 806 passed in 1559.70s (0:25:59)",
        "some other line with the word part in it",
    ]
)


def test_text_rules_and_duplicate(tmp_path: Path) -> None:
    env = Env(tmp_path)
    src = _write(tmp_path / "gate.txt", TEXT + "\n")
    proc = env.run("--text", str(src))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tl-c 356\ntl-d 1560\n"


def test_text_from_stdin(tmp_path: Path) -> None:
    env = Env(tmp_path)
    proc = env.run("--text", "-", stdin="part tl-x: exit 0, 2 passed in 1.49s\n")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tl-x 1\n"


def test_text_without_part_line_is_a_finding(tmp_path: Path) -> None:
    env = Env(tmp_path)
    src = _write(tmp_path / "none.txt", "part tl-a: skip (ok)\n")
    proc = env.run("--text", str(src))
    assert proc.returncode == 1
    assert "no part line" in proc.stderr


def test_logs_through_fake_gh(tmp_path: Path) -> None:
    env = Env(tmp_path)
    _write(env.dir / "job-ids.txt", "101\n102\n")
    _write(
        env.dir / "job-101.log",
        "2026-12-09T12:16:24Z part tl-a: exit 0, 9 passed in 60.40s (0:01:00)\n",
    )
    _write(
        env.dir / "job-102.log",
        "part tl-b: exit 0, 1 passed in 61.00s\npart tl-a: exit 0, 1 passed in 5.00s\n",
    )
    proc = env.run("--logs", "48298690606")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tl-a 60\ntl-b 61\n"
    calls = (env.dir / "calls.txt").read_text(encoding="utf-8")
    assert "api repos/bgue/studious-lamp/actions/runs/48298690606/jobs" in calls
    assert "api repos/bgue/studious-lamp/actions/jobs/101/logs" in calls


def test_logs_repo_env_overrides(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.env["TL_CI_REPO"] = "example/other"
    _write(env.dir / "job-ids.txt", "7\n")
    _write(env.dir / "job-7.log", "part tl-c: exit 0, 2 passed in 3.00s\n")
    proc = env.run("--logs", "5")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tl-c 3\n"
    assert "api repos/example/other/actions/runs/5/jobs" in (env.dir / "calls.txt").read_text(
        encoding="utf-8"
    )


def test_run_through_fake_gh_two_shards(tmp_path: Path) -> None:
    env = Env(tmp_path)
    _write(
        env.dir / "art" / "summary-live-shard-1" / "summary-live.txt",
        "part tl-a: exit 0, 1 passed in 20.00s\n",
    )
    _write(
        env.dir / "art" / "summary-live-shard-2" / "summary-live.txt",
        "part tl-a: exit 0, 1 passed in 30.00s\npart tl-b: exit 0, 1 passed in 7.00s\n",
    )
    proc = env.run("--run", "77")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "tl-a 30\ntl-b 7\n"
    assert "run download 77" in (env.dir / "calls.txt").read_text(encoding="utf-8")


def test_gh_failure_is_a_finding(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.env["FAKE_GH_FAIL"] = "1"
    _write(env.dir / "job-ids.txt", "101\n")
    proc = env.run("--logs", "48298690606")
    assert proc.returncode == 1
    assert "gh api: the jobs of run 48298690606 failed" in proc.stderr


def test_usage_errors_exit_2(tmp_path: Path) -> None:
    env = Env(tmp_path)
    assert env.run().returncode == 2
    assert env.run("--bogus").returncode == 2
    assert env.run("--text").returncode == 2
    assert env.run("--logs", "abc").returncode == 2
    assert env.run("--seed", "only-one").returncode == 2


def test_seed_hosted_wins_estimate_uses_median_ratio(tmp_path: Path) -> None:
    env = Env(tmp_path)
    hosted = _write(
        tmp_path / "hosted.txt",
        "tl-a 100\ntl-b 200\ntl-e 900\ntl-old 50\n",  # tl-old is not in the parts list
    )
    local = _write(
        tmp_path / "local.txt",
        "tl-a 100\ntl-b 100\ntl-e 100\ntl-c 30\ntl-f 7\ntl-zz 9\n",  # tl-zz: not in the list
    )
    # ratios over tl-a, tl-b, tl-e: 1.0, 2.0, 9.0; median 2.00 (the mean would be 4.00)
    env.env["TL_CI_SOURCE"] = "run 48298690606 (9 Dec) + local 15 Dec"
    proc = env.run("--seed", str(hosted), str(local))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == (
        "# ci-durations: <part> <seconds> <h measured | e estimate>\n"
        "# source: run 48298690606 (9 Dec) + local 15 Dec\n"
        "# ratio: 2.00\n"
        "tl-a 100 h\n"
        "tl-b 200 h\n"
        "tl-c 60 e\n"
        "tl-e 900 h\n"
        "tl-f 14 e\n"
    )


def test_seed_estimate_without_overlap_is_a_finding(tmp_path: Path) -> None:
    env = Env(tmp_path)
    hosted = _write(tmp_path / "hosted.txt", "tl-a 100\n")
    local = _write(tmp_path / "local.txt", "tl-c 30\n")
    proc = env.run("--seed", str(hosted), str(local))
    assert proc.returncode == 1
    assert "no ratio" in proc.stderr
