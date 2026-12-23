"""A small discipline pack as data (P2-REGISTER S2b): a line and its welds, one property set."""

from __future__ import annotations

from typing import Any

import yaml

NAME = "co.test.pipe"


def pack(version: str = "1.0.0", name: str = NAME) -> dict[str, Any]:
    return {
        "package": name,
        "version": version,
        "kind": "company",
        "title": "Test pipe pack",
        "description": "Item types for the register tests.",
        "psets": {
            "pack_weld": {
                "label": "Weld",
                "description": "Weld data of a register item.",
                "applies_to": ["techreg.Item"],
                "enforcement": "required",
                "adoption": "mandatory",
                "custom_section": {"allowed": False},
                "properties": {
                    "size_in": {
                        "label": "Nominal size",
                        "description": "Nominal size in inches.",
                        "range": "decimal",
                        "required": True,
                    },
                    "welder": {
                        "label": "Welder",
                        "description": "The welder's stamp.",
                        "range": "string",
                    },
                },
            }
        },
        "techreg.item_types": [
            {
                "key": "piping.line",
                "label": "Line",
                "parents": [],
                "numbering": {"rule": "external", "pattern": "line-number"},
                "credit": {"unit": "count"},
                "tag_family": "line",
            },
            {
                "key": "piping.weld",
                "label": "Weld",
                "parents": ["piping.line"],
                "numbering": {"rule": "composed", "local": "weld_no", "field": "allocated"},
                "required_psets": ["pack_weld"],
                "credit": {"unit": "inch-dia", "from": "psets.pack_weld.size_in"},
                "model_map": {"property": "Pset_Test.WeldNumber"},
            },
        ],
    }


def route(route_id: str) -> dict[str, Any]:
    return {
        "id": route_id,
        "version": 1,
        "title": "Test route",
        "applies_to": {"record_type": "techreg.Item"},
        "dial": "controlled",
        "steps": [{"key": "fit", "name": "Fit-up", "instruction": "Fit the joint up."}],
    }


class _Plain(yaml.SafeDumper):
    """A package may not hold an anchor."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def text_of(data: dict[str, Any]) -> str:
    return yaml.dump(data, Dumper=_Plain, sort_keys=False)
