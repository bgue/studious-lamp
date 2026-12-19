"""The P2-FIELD demo script's text and its driver dispatcher (P2-FIELD-T01).

No test runs the demo; the clause modules come in T12 to T14. The script is read, not run. The
driver is loaded from its file and exercised with injected imports; no test pins a real clause red.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dev" / "demos" / "P2-FIELD.sh"
DRIVER = ROOT / "dev" / "demos" / "p2_field_demo.py"

DRIVER_CALLS = (
    "p2_field_demo.py bind",
    "p2_field_demo.py notice",
    "p2_field_demo.py stop",
    "p2_field_demo.py halt",
    "p2_field_demo.py thread",
    "p2_field_demo.py relay",
    "p2_field_demo.py hidden",
    "p2_field_demo.py quiet",
    "p2_field_demo.py caps",
    "p2_field_demo.py feed",
)

CLAUSE_NAMES = (
    "bind",
    "notice",
    "stop",
    "halt",
    "thread",
    "relay",
    "hidden",
    "quiet",
    "caps",
    "feed",
)


def _load_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("p2_field_demo_under_test", DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _raiser(name: str) -> Any:
    raise ModuleNotFoundError(f"No module named {name!r}", name=name)


def test_the_script_is_executable() -> None:
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    assert SCRIPT.stat().st_mode & 0o777 == 0o755


def test_the_script_starts_with_strict_mode_after_the_header_comment() -> None:
    lines = [line for line in SCRIPT.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines[0].startswith("#!/usr/bin/env bash")
    code = [line for line in lines[1:] if not line.lstrip().startswith("#")]
    assert code[0] == "set -euo pipefail"
    assert all(line.startswith("#") for line in lines[1 : lines.index("set -euo pipefail")])


def test_the_script_names_the_ten_driver_calls_of_the_clause_table() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for call in DRIVER_CALLS:
        assert call in text, call


def test_clauses_default_to_all_ten() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"' in text


def test_backends_default_to_sqlite_and_postgres() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}" in text


def test_the_fake_channel_flag_is_exported() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "export TL_CHANNEL_FAKES=1" in text


def test_the_script_passes_bash_syntax_check() -> None:
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)


def test_list_prints_the_ten_names_in_order() -> None:
    proc = subprocess.run(
        [sys.executable, str(DRIVER), "--list"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.splitlines() == list(CLAUSE_NAMES)


def test_an_unknown_name_exits_2_with_unknown_clause() -> None:
    proc = subprocess.run(
        [sys.executable, str(DRIVER), "nope"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "unknown clause" in proc.stderr


def test_a_missing_driver_module_is_red(capsys: pytest.CaptureFixture[str]) -> None:
    driver = _load_driver()
    assert driver.run("bind", import_module=_raiser) == 1
    assert "RED bind" in capsys.readouterr().err


def test_a_present_clause_prints_its_result(capsys: pytest.CaptureFixture[str]) -> None:
    driver = _load_driver()
    fake = ModuleType("p2_field_demo_a")
    fake.CLAUSES = {"bind": lambda: "x"}  # type: ignore[attr-defined]

    def fake_import(name: str) -> Any:
        assert name == "p2_field_demo_a"
        return fake

    assert driver.run("bind", import_module=fake_import) == 0
    assert "RESULT x" in capsys.readouterr().out
