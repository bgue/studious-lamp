"""dev/check-pins.sh refuses an added `len(<registry>) == N` pin (N >= 10) outside tests/pins/."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GIT = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "dev").mkdir()
    shutil.copy(REPO / "dev" / "check-pins.sh", tmp_path / "dev" / "check-pins.sh")
    (tmp_path / "tests" / "pins").mkdir(parents=True)
    (tmp_path / "tests" / "pins" / "allow.txt").write_text("", encoding="utf-8")
    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "test_old.py").write_text(
        "assert " + pin_expr("registry", 53) + "\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run([*GIT, "commit", "-qm", "base"], cwd=tmp_path, check=True)
    return tmp_path


def pin_expr(name: str, n: int) -> str:
    return f"len({name}) {chr(61) * 2} {n}"


def run(repo: Path, **env: str) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if k not in ("CI", "PIN_BASE")}
    return subprocess.run(
        ["bash", "dev/check-pins.sh"],
        cwd=repo,
        text=True,
        capture_output=True,
        check=False,
        env={**base, **env},
    )


def write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_an_existing_pin_is_not_refused(repo: Path) -> None:
    assert run(repo).returncode == 0


def test_an_added_registry_pin_in_a_new_file_is_refused(repo: Path) -> None:
    write(
        repo,
        "t/test_new.py",
        "def test_x():\n    assert " + pin_expr("settings_registry", 54) + "\n",
    )
    result = run(repo)
    assert result.returncode == 1 and "test_new.py" in result.stderr


def test_an_added_pin_in_a_tracked_file_is_refused(repo: Path) -> None:
    write(
        repo,
        "t/test_old.py",
        "assert " + pin_expr("registry", 53) + "\nassert " + pin_expr("select_options", 16) + "\n",
    )
    assert run(repo).returncode == 1


def test_small_counts_status_code_walk_files_and_pins_dir_pass(repo: Path) -> None:
    write(
        repo,
        "t/test_a.py",
        "assert "
        + pin_expr("registry", 9)
        + "\nassert r.status_code == 200 and "
        + pin_expr("keys", 20)
        + "\n",
    )
    write(repo, "t/test_confidentiality_walk.py", "assert " + pin_expr("registry", 40) + "\n")
    write(repo, "tests/pins/test_more.py", "assert " + pin_expr("registry", 40) + "\n")
    write(repo, "t/test_b.py", "assert " + pin_expr("rows", 40) + "\n")  # not registry-ish
    assert run(repo).returncode == 0


def test_the_allow_list_admits_a_listed_line(repo: Path) -> None:
    write(repo, "t/test_new.py", "    assert " + pin_expr("registry", 54) + "\n")
    assert run(repo).returncode == 1
    write(
        repo,
        "tests/pins/allow.txt",
        "assert " + pin_expr("registry", 54) + "  # fixture file of 54 rows\n",
    )
    assert run(repo).returncode == 0


@pytest.mark.parametrize(
    "text",
    ["assert len(definitions()) " + "== 54\n", "assert len(list(settings.keys())) " + "== 54\n"],
)
def test_a_call_form_pin_is_refused(repo: Path, text: str) -> None:
    write(repo, "t/test_new.py", text)
    assert run(repo).returncode == 1


def test_a_status_code_line_still_passes(repo: Path) -> None:
    write(repo, "t/test_new.py", "assert response.status_code " + "== 200\n")
    assert run(repo).returncode == 0


def test_in_ci_a_base_that_is_head_fails_loudly(repo: Path) -> None:
    """A shallow CI checkout resolves the base to HEAD, and the guard would read an empty diff."""
    done = run(repo, CI="true")
    assert done.returncode == 2
    assert "no base distinct from HEAD" in done.stderr


def test_in_ci_an_explicit_base_is_used_and_head_may_be_chosen_on_purpose(repo: Path) -> None:
    write(repo, "t/test_new.py", "assert " + pin_expr("registry", 60) + "\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", "add a pin"], cwd=repo, check=True)
    base = subprocess.run(
        ["git", "rev-parse", "HEAD~"], cwd=repo, text=True, capture_output=True, check=True
    ).stdout.strip()
    assert run(repo, CI="true", PIN_BASE=base).returncode == 1  # the added pin is seen
    assert run(repo, CI="true", PIN_BASE="HEAD").returncode == 0
