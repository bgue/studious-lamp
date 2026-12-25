"""``show`` prints a record's computed tables (P2-REGISTER T05)."""

from __future__ import annotations

import json

import pytest
from tl_cli import kit_group
from tl_core.kit.reads import KitDetail, KitSection
from tl_core.kit.registry import Register, find_register

SECTIONS = (
    KitSection("a", "Progress", "A note.", ("Step", "Confirmed"), (("Fit-up", "1 of 2"),)),
    KitSection("b", "Plan", "", ("Step",), (("Visual",),)),
)


def register() -> Register:
    found = find_register("scaffolds")
    assert found is not None
    return found


def shown(
    capsys: pytest.CaptureFixture[str], sections: tuple[KitSection, ...], as_json: bool
) -> str:
    row = {c.name: None for c in register().record.columns}
    detail = KitDetail(
        row={**row, "key": "K-1", "version": 1},
        children={"inspections": []},
        sections=sections,
    )
    kit_group._show(register().record, detail, as_json)  # pyright: ignore[reportPrivateUsage]
    return capsys.readouterr().out


def test_the_text_has_heading_note_and_table_after_the_children(
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = shown(capsys, (), False)
    out = shown(capsys, SECTIONS, False)
    assert out.startswith(before)
    assert out.removeprefix(before).split("\n") == [
        "",
        "Progress",
        "  A note.",
        "Step    Confirmed",
        "Fit-up  1 of 2",
        "",
        "Plan",
        "Step",
        "Visual",
        "",
    ]


def test_json_names_the_tables_only_when_there_are_some(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert set(json.loads(shown(capsys, (), True))) == {"row", "children"}
    found = json.loads(shown(capsys, SECTIONS, True))
    assert set(found) == {"row", "children", "sections"}
    assert [s["name"] for s in found["sections"]] == ["a", "b"]
    assert found["sections"][0]["rows"] == [["Fit-up", "1 of 2"]]
