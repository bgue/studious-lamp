"""The P2-SITEFORMS demo script's text, its driver dispatcher and its helper module (SITEFORMS-T0).

No test runs the demo; the clause modules come in later units. The script is read, not run. The
driver is loaded from its file and exercised with injected imports; no test pins a real clause red.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEMOS = ROOT / "dev" / "demos"
SCRIPT = DEMOS / "P2-SITEFORMS.sh"
DRIVER = DEMOS / "p2_siteforms_demo.py"
WORLD = DEMOS / "p2_siteforms_world.py"

DRIVER_CALLS = (
    "p2_siteforms_demo.py define",
    "p2_siteforms_demo.py kinds",
    "p2_siteforms_demo.py distribute",
    "p2_siteforms_demo.py lookup",
    "p2_siteforms_demo.py permit",
    "p2_siteforms_demo.py confirm",
    "p2_siteforms_demo.py stop",
    "p2_siteforms_demo.py hidden",
    "p2_siteforms_demo.py webonly",
    "p2_siteforms_demo.py cost",
)

CLAUSE_NAMES = (
    "define",
    "kinds",
    "distribute",
    "lookup",
    "permit",
    "confirm",
    "stop",
    "hidden",
    "webonly",
    "cost",
)

CLAUSE_MODULE_NAMES = (
    "p2_siteforms_c01_define",
    "p2_siteforms_c02_kinds",
    "p2_siteforms_c03_distribute",
    "p2_siteforms_c04_lookup",
    "p2_siteforms_c05_permit",
    "p2_siteforms_c06_confirm",
    "p2_siteforms_c07_stop",
    "p2_siteforms_c08_hidden",
    "p2_siteforms_c09_webonly",
    "p2_siteforms_c10_cost",
)


def _exec(spec: ModuleSpec | None) -> ModuleType:
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_driver() -> ModuleType:
    return _exec(importlib.util.spec_from_file_location("p2_siteforms_demo_under_test", DRIVER))


def _load_world(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    # The world imports its siblings by bare name, as the drivers do when run from dev/demos.
    monkeypatch.syspath_prepend(str(DEMOS))
    return _exec(importlib.util.spec_from_file_location("p2_siteforms_world_under_test", WORLD))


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


def test_the_script_names_the_ten_driver_calls_in_order() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    positions = []
    for call in DRIVER_CALLS:
        assert text.count(call) == 1, call
        positions.append(text.index(call))
    assert positions == sorted(positions)


def test_clauses_default_to_all_ten() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert 'CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"' in text


def test_backends_default_to_sqlite_and_postgres() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}" in text


def test_the_fake_channel_flag_is_exported() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "export TL_CHANNEL_FAKES=1" in text


def test_the_siteforms_section_is_listed_once_in_sections() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    sections_line = next(line for line in text.splitlines() if line.startswith("SECTIONS="))
    assert sections_line.count("siteforms") == 1
    assert sections_line.endswith(',siteforms"')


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
    assert driver.run("define", import_module=_raiser) == 1
    assert "RED define" in capsys.readouterr().err


def test_a_present_clause_prints_its_result(capsys: pytest.CaptureFixture[str]) -> None:
    driver = _load_driver()
    fake = ModuleType("p2_siteforms_c01_define")
    fake.CLAUSES = {"define": lambda: "x"}  # type: ignore[attr-defined]

    def fake_import(name: str) -> Any:
        assert name == "p2_siteforms_c01_define"
        return fake

    assert driver.run("define", import_module=fake_import) == 0
    assert "RESULT x" in capsys.readouterr().out


def test_the_clause_modules_are_the_ten_named_units() -> None:
    driver = _load_driver()
    assert tuple(driver.CLAUSE_MODULES[name] for name in CLAUSE_NAMES) == CLAUSE_MODULE_NAMES


def test_the_world_module_loads_with_its_constants(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _load_world(monkeypatch)
    assert world.PROJECT == "P200"
    assert world.SCOPE == "project:P200"
    assert world.ZONE == "America/Toronto"
    assert world.PASSWORD_ENV == "P2_SITEFORMS_PASSWORD"
    assert set(world.PEOPLE) == {
        "author",
        "controller",
        "sms_foreman",
        "web_foreman",
        "chat_worker",
        "approver",
        "authority",
    }
    assert len(world.FORM_CODES) == 5
    assert world.PEOPLE["author"] == "jdoe"
    assert world.PEOPLE["controller"] == "lhartmann"


def test_the_world_defines_no_name_twice() -> None:
    tree = ast.parse(WORLD.read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names += [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.append(node.name)
    assert len(names) == len(set(names)), names


def test_the_script_exports_every_name_the_world_reads() -> None:
    # The P2-FIELD world every driver builds reads these names from the environment (T0c).
    world = (DEMOS / "p2_field_world.py").read_text(encoding="utf-8")
    names = re.findall(r'os\.environ\["P2_FIELD_([A-Z_]+)"\]', world)
    assert names, "p2_field_world.py reads no P2_FIELD_ names"
    text = SCRIPT.read_text(encoding="utf-8")
    for name in sorted(set(names)):
        assert f"export P2_FIELD_{name}=" in text, name


def test_no_driver_publishes_a_company_template_as_the_controller() -> None:
    # The controller holds forms.distribute on P200 only; a company template is published by the
    # administrator (T0c).
    for driver in sorted(DEMOS.glob("p2_siteforms_c*.py")):
        text = driver.read_text(encoding="utf-8")
        assert 'controller.ok("PublishFormTemplate"' not in text, driver.name
        assert 'controller.command("PublishFormTemplate"' not in text, driver.name
    for driver in ("p2_siteforms_c01_define.py", "p2_siteforms_c09_webonly.py"):
        text = (DEMOS / driver).read_text(encoding="utf-8")
        assert 'PEOPLE["authority"]' in text, driver
