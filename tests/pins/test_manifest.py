"""The manifest holds names and integers only (live counts are checked by `just gen --check`)."""

from __future__ import annotations

import json

import pytest

from tests.pins import MANIFEST, pin

NAMES = ("settings_keys", "workspace_members")


def test_manifest_names_and_integer_values() -> None:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert sorted(data) == sorted(NAMES)
    assert all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in data.values())


def test_pin_reads_a_name_and_refuses_an_unknown_one() -> None:
    assert pin("settings_keys") == json.loads(MANIFEST.read_text(encoding="utf-8"))["settings_keys"]
    with pytest.raises(KeyError, match="just gen"):
        pin("no_such_pin")
