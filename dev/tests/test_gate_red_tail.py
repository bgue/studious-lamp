"""dev/gate-red-tail.sh prints a red part's log tail, a timeout dump's stacks and its diag file."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def run_tail(root: Path, part: str) -> str:
    (root / "dev").mkdir(exist_ok=True)
    shutil.copy(REPO / "dev" / "gate-red-tail.sh", root / "dev" / "gate-red-tail.sh")
    done = subprocess.run(
        ["bash", str(root / "dev" / "gate-red-tail.sh"), part],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return done.stdout


def test_a_timeout_dump_far_above_the_log_end_is_printed_with_the_diag_lines(
    tmp_path: Path,
) -> None:
    gate = tmp_path / ".gate"
    gate.mkdir()
    body = ["noise"] * 50
    body += [
        "~~~~~~~~~~ Stack of worker-thread (1234) ~~~~~~~~~~",
        "  File x.py, line 1, in _populate_api_route_state",
    ]
    body += ["filler"] * 300 + ["tail line"]
    (gate / "p.log").write_text("\n".join(body) + "\n", encoding="utf-8")
    (gate / "p.diag").write_text(
        "== 10:00:00 free -m before part p\n"
        "10:00:30 sample avail_mb=900 swap_free_mb=0 load1=3.5 top_rss_mb=python:2000 \n"
        "10:01:00 gw1 file test_a.py threads=1  rss_mb=300 objs=5 avail_mb=950 load1=2.0\n",
        encoding="utf-8",
    )  # fmt: skip
    out = run_tail(tmp_path, "p")
    assert "_populate_api_route_state" in out  # not in the last 80 lines, still printed
    assert "tail line" in out and "file test_a.py" in out
    assert "\n900 3.5\n" in out  # lowest available memory of the samples


def test_a_part_without_a_dump_or_diag_prints_only_its_tail(tmp_path: Path) -> None:
    (tmp_path / ".gate").mkdir()
    (tmp_path / ".gate" / "q.log").write_text("only\n", encoding="utf-8")
    out = run_tail(tmp_path, "q")
    assert "only" in out and "Stack of" not in out


def test_at_most_three_dumps_of_at_most_400_lines_each(tmp_path: Path) -> None:
    gate = tmp_path / ".gate"
    gate.mkdir()
    lines: list[str] = []
    for k in range(5):  # five dumps 500 lines apart; the first has two thread stacks close together
        lines.append(f"~~~~~~ Stack of dump{k}-a (1) ~~~~~~")
        lines += [f"body{k}"] * 20
        if k == 0:
            lines.append("~~~~~~ Stack of dump0-b (2) ~~~~~~")
        lines += [f"pad{k}"] * 480
    (gate / "r.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = run_tail(tmp_path, "r")
    assert out.count("--- dump at log line") == 3  # dump0-b is within 400 lines of dump0-a
    assert "dump2-a" in out and "dump3-a" not in out
    assert (
        out.count("pad0") + out.count("body0") <= 400 + 80
    )  # one dump is 400 lines, plus the tail
