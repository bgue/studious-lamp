"""The pin manifest counts what the schema declares, read without the code it is judged against."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from tl_core.settings.registry import definitions
from tl_testkit import schema_facts

REPO = Path(__file__).resolve().parents[2]
FACTS = REPO / "packages" / "tl-testkit" / "src" / "tl_testkit" / "schema_facts.py"


def test_schema_facts_imports_no_generator() -> None:
    imported: set[str] = set()
    for node in ast.walk(ast.parse(FACTS.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.update(f"{node.module}.{a.name}" for a in node.names)
    assert {name for name in imported if name.startswith("tl_")} == {
        "tl_schema.resources.schema_root"
    }


def test_the_settings_pin_is_the_yaml_count_and_the_registry_holds_those_keys() -> None:
    keys = schema_facts.setting_keys()
    assert len(keys) >= 90  # floor: an empty parse must not agree
    assert sorted(keys) == sorted(definitions())
    manifest = json.loads((REPO / "tests" / "pins" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["settings_keys"] == len(keys)
