"""dev/pins.sh and dev/pins.list (P2-PROCESS-V3-S1): list parse, one gate call, exit code, headroom.

pins.sh runs in a temporary tree with a stub `dev/gate.sh` and a stub `uv`, so no test runs and no
heavy slot is taken.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def pin_list_paths() -> list[str]:
    out = []
    for raw in (REPO / "dev" / "pins.list").read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def test_every_entry_of_the_pin_list_exists_and_names_a_test_file_or_node() -> None:
    entries = pin_list_paths()
    assert entries, "the pin list is empty"
    assert len(entries) == len(set(entries)), "an entry is listed twice"
    for entry in entries:
        path, _, node = entry.partition("::")
        assert (REPO / path).is_file(), f"{entry}: no such file"
        assert path.endswith(".py") and Path(path).name.startswith("test_"), entry
        if node:
            assert f"def {node}(" in (REPO / path).read_text(encoding="utf-8"), (
                f"{entry}: no such test"
            )


def test_the_pin_list_names_the_five_files_rt1_moved_without_a_piece_gate() -> None:
    entries = " ".join(pin_list_paths())
    for needle in (
        "packages/tl-api/tests/test_api_proposals.py",
        "dev/tests/test_ci_shards.py",
        "packages/tl-tui/tests/test_module_roles_log.py",
        "tests/contract/test_webhook_catalog_contract.py",
        "packages/tl-core/tests/test_hidden_sql_size.py",
    ):
        assert needle in entries, needle


def test_the_pin_list_stays_in_the_ten_minute_budget_by_not_naming_a_whole_suite_directory() -> (
    None
):
    for entry in pin_list_paths():
        assert not (REPO / entry.split("::")[0]).is_dir(), f"{entry}: a directory, not a file"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "dev").mkdir()
    shutil.copy(REPO / "dev" / "pins.sh", tmp_path / "dev" / "pins.sh")
    gate = tmp_path / "dev" / "gate.sh"
    gate.write_text(
        '#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$STUB_OUT"\nexit "${STUB_RC:-0}"\n',
        encoding="utf-8",
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(
        '#!/usr/bin/env bash\necho "hidden-sql headroom: 5 bytes (cap 20000, largest 19995)"\n'
        'echo "WARN headroom 5 < 1500"\n',
        encoding="utf-8",
    )
    for f in (gate, uv):
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    (tmp_path / "dev" / "pins.list").write_text(
        "# a comment\n\n  a/test_one.py  # trailing\nb/test_two.py::test_x\n   \n", encoding="utf-8"
    )
    return tmp_path


def run_pins(tree: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if not k.startswith(("PINS_", "STUB_"))}
    base["PATH"] = f"{tree / 'bin'}{os.pathsep}{base['PATH']}"
    base["STUB_OUT"] = str(tree / "gate-args.txt")
    return subprocess.run(
        ["bash", "dev/pins.sh", *args],
        cwd=tree,
        text=True,
        capture_output=True,
        check=False,
        env={**base, **env},
    )


def test_the_list_is_read_without_comments_blanks_or_spaces(tree: Path) -> None:
    done = run_pins(tree, "--list")
    assert done.returncode == 0
    assert done.stdout.splitlines() == ["a/test_one.py", "b/test_two.py::test_x"]


def test_the_entries_go_to_one_gate_call_and_the_headroom_follows(tree: Path) -> None:
    done = run_pins(tree)
    assert done.returncode == 0
    assert (tree / "gate-args.txt").read_text(encoding="utf-8").split() == [
        "a/test_one.py",
        "b/test_two.py::test_x",
    ]
    lines = done.stdout.splitlines()
    assert lines[0].startswith("pins: 2 entries,") and lines[0].endswith("exit 0")
    assert lines[1].startswith("hidden-sql headroom: 5 bytes")
    assert lines[2] == "WARN headroom 5 < 1500"


def test_a_red_gate_is_the_exit_code_and_the_headroom_is_still_printed(tree: Path) -> None:
    done = run_pins(tree, STUB_RC="1")
    assert done.returncode == 1
    assert "pins: 2 entries," in done.stdout and "exit 1" in done.stdout
    assert "WARN headroom 5 < 1500" in done.stdout


def test_a_warn_never_changes_the_exit_code_and_the_headroom_can_be_left_out(tree: Path) -> None:
    assert run_pins(tree).returncode == 0
    quiet = run_pins(tree, PINS_NO_HEADROOM="1")
    assert quiet.returncode == 0 and "headroom" not in quiet.stdout


def test_a_missing_or_empty_list_and_an_unknown_argument_are_usage_errors(tree: Path) -> None:
    (tree / "dev" / "pins.list").write_text("# nothing\n", encoding="utf-8")
    empty = run_pins(tree)
    assert empty.returncode == 2 and "the list is empty" in empty.stderr
    (tree / "dev" / "pins.list").unlink()
    missing = run_pins(tree)
    assert missing.returncode == 2 and "no list" in missing.stderr
    assert run_pins(tree, "--bogus").returncode == 2
