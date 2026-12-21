"""The P2-FORMS driver's clause 1 fixture and the script's privileged-key mode (SITEFORMS-T0d).

The driver is loaded from its file; nothing here runs the demo (the demo is the proof, in the
report). The fixture's form code must not clash with a code the seed has published.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

from dev.seed.demo_project.forms import CODES

ROOT = Path(__file__).resolve().parents[2]
DEMOS = ROOT / "dev" / "demos"
DRIVER = DEMOS / "p2_forms_demo.py"
SCRIPT = DEMOS / "P2-FORMS.sh"


def load_driver(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(DEMOS))
    spec = importlib.util.spec_from_file_location("p2_forms_demo", DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_fixture_form_code_is_not_a_seeded_code(monkeypatch: pytest.MonkeyPatch) -> None:
    driver = load_driver(monkeypatch)
    code = driver.fixture_body()["form_code"]
    assert code not in CODES.values()
    assert code != "toolbox-talk"


def test_the_script_names_the_privileged_key_mode_once() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert len(re.findall(r"\bdriver privileged-key\b", text)) == 1
