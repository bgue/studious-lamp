"""No text a person reads holds the code name (plan check F15): they take LABEL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from tl_mod_techreg import errors, names
from tl_mod_techreg.commands import CreateItem
from tl_schema.generated.type_labels import TYPE_LABELS

REPO = Path(__file__).resolve().parents[4]
CODE_NAME = "techreg"


def _walk(node: Any) -> list[str]:
    """Every text of a JSON schema value that a person could read."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():  # pyright: ignore[reportUnknownVariableType]
            if key in ("description", "title") and isinstance(value, str):
                found.append(value)
            found.extend(_walk(value))
    elif isinstance(node, list):
        for value in node:  # pyright: ignore[reportUnknownVariableType]
            found.extend(_walk(value))
    return found


def test_the_label_is_the_one_constant_and_holds_no_code_name() -> None:
    assert names.LABEL == "Technical register"
    assert CODE_NAME not in names.LABEL.lower()


def test_no_error_text_holds_the_code_name() -> None:
    texts = {k: v for k, v in vars(errors).items() if k.startswith("MSG_")}
    assert len(texts) >= 10
    for name, text in texts.items():
        assert CODE_NAME not in text.lower(), name


def test_the_command_help_holds_no_code_name() -> None:
    texts = _walk(CreateItem.model_json_schema())
    assert any("register item" in t for t in texts)
    assert [t for t in texts if CODE_NAME in t.lower()] == []
    assert CODE_NAME not in (CreateItem.__doc__ or "").lower()


def test_the_item_type_label_and_the_workflow_labels_hold_no_code_name() -> None:
    assert TYPE_LABELS["techreg.Item"] == "Register item"
    workflow = yaml.safe_load(
        (REPO / "schema/fixtures/workflows/techreg-item.yaml").read_text("utf-8")
    )
    labels = [t["label"] for t in workflow["transitions"]]
    assert labels and all(CODE_NAME not in label.lower() for label in labels)
