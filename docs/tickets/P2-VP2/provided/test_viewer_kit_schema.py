"""Provided test, P2-VP2 T01a: the bridge message schema and the four sample open packets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, ValidationError
from tl_core.locators.fragment import parse_fragment, print_fragment

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
KIT = ROOT / "docs/reference/viewer-contract"
SCHEMA = json.loads((KIT / "bridge-messages.schema.json").read_text(encoding="utf-8"))
SAMPLES = {
    p.stem: json.loads(p.read_text(encoding="utf-8"))
    for p in sorted((KIT / "samples").glob("*.json"))
}
TYPES = {
    "ready": "viewer-to-page",
    "open": "page-to-viewer",
    "selection-changed": "viewer-to-page",
    "create-from-selection": "viewer-to-page",
    "attach-view": "viewer-to-page",
    "result": "page-to-viewer",
}
BODY = {t: "body_" + t.replace("-", "_") for t in TYPES}
FRAG = "tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@~"
CAMERA = {"view_point": [0, 0, 10], "direction": [0, 0, -1], "up_vector": [0, 1, 0]}
VIEW = {"perspective_camera": {**CAMERA, "field_of_view": 60}, "title": "North wall"}
GOOD = {"tl": 1, "type": "selection-changed", "id": "m1", "json": "{}"}
PNG = {"type": "image/png", "size": 2 * 1024 * 1024}


def check(name: str, value: Any) -> None:
    Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": SCHEMA["$defs"]}).validate(value)


def closed(node: Any) -> bool:
    if isinstance(node, dict):
        if "properties" in node and node.get("additionalProperties") is not False:
            return False
        return all(closed(v) for k, v in node.items() if k != "if")
    return all(closed(v) for v in node) if isinstance(node, list) else True


def test_schema_is_valid_closed_and_names_every_type() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["x-directions"] == TYPES
    assert {"envelope", *BODY.values()} <= set(SCHEMA["$defs"])
    assert closed(SCHEMA["$defs"])


def test_the_four_samples() -> None:
    modes = {n: {s["mode"] for s in p["sources"]} for n, p in SAMPLES.items()}
    assert modes == {
        "signed": {"signed"},
        "external": {"external"},
        "mixed": {"signed", "external"},
        "drawing": {"external"},
    }
    assert SAMPLES["drawing"]["fragment"].startswith("tlf:1/d/")
    assert all(p["fragment"].startswith("tlf:1/m/") for n, p in SAMPLES.items() if n != "drawing")


@pytest.mark.parametrize("name", ["signed", "external", "mixed", "drawing"])
def test_sample_validates_is_canonical_and_wraps(name: str) -> None:
    packet = SAMPLES[name]
    check(BODY["open"], packet)
    assert print_fragment(parse_fragment(packet["fragment"])) == packet["fragment"]
    assert all(s["url"].split("/")[2].endswith(".example") for s in packet["sources"])
    check("envelope", {"tl": 1, "type": "open", "id": "s-" + name, "json": json.dumps(packet)})


@pytest.mark.parametrize(
    "change",
    [{"tl": 2}, {"type": "close"}, {"json": {}}, {"json": "x" * 65537}, {"extra": 1}, {"id": ""}]
    + [{"blob": PNG}],
)
def test_envelope_refuses(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        check("envelope", {**GOOD, **change})


def test_blob_only_on_the_two_hand_over_types() -> None:
    for kind in ("create-from-selection", "attach-view"):
        check("envelope", {**GOOD, "type": kind, "blob": PNG})
    for bad in ({"type": "image/svg+xml", "size": 5}, {**PNG, "size": PNG["size"] + 1}):
        with pytest.raises(ValidationError):
            check("envelope", {**GOOD, "type": "attach-view", "blob": bad})


def test_hand_over_bodies() -> None:
    for kind in ("create-from-selection", "attach-view"):
        check(BODY[kind], {"fragment": FRAG, "viewpoint": VIEW})
    planes = [{"location": [0, 0, 0], "direction": [0, 0, 1]}]
    check(BODY["attach-view"], {"fragment": FRAG, "viewpoint": {**VIEW, "clipping_planes": planes}})
    ortho = {**CAMERA, "view_to_world_scale": 2.5}
    ids = ["2O2Fr$t4X7Zf8NOew3FLOH"]
    refused = [
        {},  # no camera
        {**VIEW, "orthogonal_camera": ortho},  # two cameras
        {**VIEW, "clipping_planes": planes * 7},
        {**VIEW, "components": {"selection": [f"0{i:021d}" for i in range(201)]}},
        {**VIEW, "components": {"selection": ids * 2}},
        {**VIEW, "__proto__": {}},
        {"perspective_camera": {**CAMERA, "field_of_view": 180}},
    ]
    for view in refused:
        with pytest.raises(ValidationError):
            check(BODY["attach-view"], {"fragment": FRAG, "viewpoint": view})


def test_the_other_bodies() -> None:
    check(BODY["ready"], {"viewer_version": "0.1.0", "versions": [1], "verbs": ["open"]})
    check(BODY["selection-changed"], {"fragment": FRAG})
    check(BODY["result"], {"ok": True, "text": "Created."})
    sample = SAMPLES["signed"]
    refused = {
        "ready": {"viewer_version": "1", "versions": [2], "verbs": []},
        "result": {"ok": True, "text": "free text"},
        "selection-changed": {"fragment": "x" * 6001},
        "open": {**sample, "sources": sample["sources"] * 11},
    }
    for kind, body in refused.items():
        with pytest.raises(ValidationError):
            check(BODY[kind], body)
    with pytest.raises(ValidationError):
        check(
            BODY["open"], {**sample, "sources": [{"url": "http://a.example/x", "mode": "signed"}]}
        )
    with pytest.raises(ValidationError):
        check(BODY["open"], {**sample, "label": "x" * 121})
