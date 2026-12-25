"""``required_values`` of an item type and lint T009 (P2-REGISTER S4a, D31)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from tl_schema.lint import lint_documents
from tl_schema.packages import MAX_ITEM_TYPE_PSETS, PackageDoc

#: A marker no fixed text holds.
TYPED = "zzqx"
MESSAGE = (
    "item types: a required value is not a property of a set of this package "
    "that applies to the item"
)


def _data(required: list[str] | None) -> dict[str, Any]:
    weld: dict[str, Any] = {
        "key": "piping.weld",
        "label": "Weld",
        "numbering": {"rule": "external"},
        "credit": {"unit": "count"},
    }
    if required is not None:
        weld["required_values"] = required
    return {
        "package": "co.test.values",
        "version": "1.0.0",
        "kind": "company",
        "title": "Values",
        "description": "One item type with required values.",
        "psets": {
            "weld": {
                "label": "Weld",
                "description": "Weld data.",
                "applies_to": ["techreg.Item"],
                "enforcement": "advisory",
                "adoption": "mandatory",
                "custom_section": {"allowed": False},
                "properties": {
                    "size_in": {"label": "Size", "description": "Size.", "range": "decimal"}
                },
            }
        },
        "techreg.item_types": [weld],
    }


def _found(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    issues = lint_documents([PackageDoc.model_validate(data)])
    return [(i.rule, i.path, i.message) for i in issues if i.rule.startswith("T")]


def test_a_package_without_the_list_has_an_empty_one_and_no_issue() -> None:
    data = _data(None)
    assert PackageDoc.model_validate(data).item_types[0].required_values == []
    assert _found(data) == []


def test_a_property_of_a_set_of_the_package_passes() -> None:
    assert _found(_data(["weld.size_in"])) == []


@pytest.mark.parametrize(
    "name",
    [f"weld.{TYPED}", f"{TYPED}.size_in", TYPED, "weld", "psets.weld.size_in", "weld."],
)
def test_a_name_that_is_no_property_is_t009_without_the_typed_text(name: str) -> None:
    found = _found(_data([name]))
    assert found == [("T009", "techreg.item_types.0.required_values", MESSAGE)]


def test_a_set_that_does_not_apply_to_the_item_is_t009() -> None:
    data = _data(["weld.size_in"])
    data["psets"]["weld"]["applies_to"] = ["core.Record"]
    assert [rule for rule, _, _ in _found(data) if rule == "T009"] == ["T009"]


def test_the_list_is_bounded_as_required_psets_is() -> None:
    PackageDoc.model_validate(_data(["weld.size_in"] * MAX_ITEM_TYPE_PSETS))
    with pytest.raises(ValidationError):
        PackageDoc.model_validate(_data(["weld.size_in"] * (MAX_ITEM_TYPE_PSETS + 1)))
