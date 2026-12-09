"""Provided test, P2-VP2 T01c: the bridge message schema (twelve types, version 1), the four sample
open packets and one sample body for each other type (ADR-0033 decision 5)."""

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
BODIES = {
    p.stem: json.loads(p.read_text(encoding="utf-8"))
    for p in sorted((KIT / "samples/bodies").glob("*.json"))
}
TYPES = {
    "ready": "viewer-to-page",
    "hello": "page-to-viewer",
    "open": "page-to-viewer",
    "show": "page-to-viewer",
    "clear": "page-to-viewer",
    "close": "page-to-viewer",
    "result": "page-to-viewer",
    "selection-changed": "viewer-to-page",
    "create-from-selection": "viewer-to-page",
    "attach-view": "viewer-to-page",
    "navigate": "viewer-to-page",
    "need-packet": "viewer-to-page",
}
BODY = {t: "body_" + t.replace("-", "_") for t in TYPES}
HAND_OVER = ("create-from-selection", "attach-view")
VERBS = ["open", "show", "selection-changed", "create-from-selection", "attach-view"]
VERBS += ["navigate", "need-packet"]
DOC = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
FRAG = f"tlf:1/m/{DOC}@~"
CAMERA = {"view_point": [0, 0, 10], "direction": [0, 0, -1], "up_vector": [0, 1, 0]}
VIEW = {"perspective_camera": {**CAMERA, "field_of_view": 60}, "title": "North wall"}
GOOD = {"tl": 1, "type": "selection-changed", "id": "m1", "json": "{}"}
PNG = {"type": "image/png", "size": 2 * 1024 * 1024}


def check(name: str, value: Any) -> None:
    Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": SCHEMA["$defs"]}).validate(value)


def refused(name: str, value: Any) -> None:
    with pytest.raises(ValidationError):
        check(name, value)


def ids(count: int) -> str:
    return ".".join(f"0{i:021d}" for i in range(count))


def closed(node: Any) -> bool:
    if isinstance(node, dict):
        if "properties" in node and node.get("additionalProperties") is not False:
            return False
        return all(closed(v) for k, v in node.items() if k != "if")
    return all(closed(v) for v in node) if isinstance(node, list) else True


def test_schema_is_valid_closed_and_names_every_type() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    assert SCHEMA["x-directions"] == TYPES and len(TYPES) == 12
    assert set(SCHEMA["$defs"]["envelope"]["properties"]["type"]["enum"]) == set(TYPES)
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
    # every packet has capabilities; ttl_seconds exactly when a source is signed; one lists navigate
    assert all("capabilities" in p for p in SAMPLES.values())
    assert {n: "ttl_seconds" in p for n, p in SAMPLES.items()} == {
        n: "signed" in m for n, m in modes.items()
    }
    assert [n for n, p in SAMPLES.items() if p["capabilities"] == ["navigate"]] == ["mixed"]


@pytest.mark.parametrize("name", ["signed", "external", "mixed", "drawing"])
def test_sample_validates_is_canonical_and_wraps(name: str) -> None:
    packet = SAMPLES[name]
    check(BODY["open"], packet)
    assert print_fragment(parse_fragment(packet["fragment"])) == packet["fragment"]
    assert all(s["url"].split("/")[2].endswith(".example") for s in packet["sources"])
    check("envelope", {"tl": 1, "type": "open", "id": "s-" + name, "json": json.dumps(packet)})


def test_one_sample_body_for_each_other_type() -> None:
    assert set(BODIES) == set(TYPES) - {"open"}
    for kind, body in BODIES.items():
        check(BODY[kind], body)
        envelope = {"tl": 1, "type": kind, "id": "b-" + kind, "json": json.dumps(body)}
        check("envelope", {**envelope, **({"blob": PNG} if kind in HAND_OVER else {})})
        if "fragment" in body:
            assert print_fragment(parse_fragment(body["fragment"])) == body["fragment"]
    assert BODIES["ready"]["verbs"] == VERBS and BODIES["result"]["text"] == "Shown on the page."
    assert BODIES["hello"]["capabilities"] == ["navigate"]


@pytest.mark.parametrize(
    "change",
    [{"tl": 2}, {"type": "bogus"}, {"json": {}}, {"json": "x" * 65537}, {"extra": 1}, {"id": ""}]
    + [{"blob": PNG}],
)
def test_envelope_refuses(change: dict[str, Any]) -> None:
    refused("envelope", {**GOOD, **change})


def test_blob_only_on_the_two_hand_over_types() -> None:
    for kind in HAND_OVER:
        check("envelope", {**GOOD, "type": kind, "blob": PNG})
    for kind in set(TYPES) - set(HAND_OVER):
        refused("envelope", {**GOOD, "type": kind, "blob": PNG})
    for bad in ({"type": "image/svg+xml", "size": 5}, {**PNG, "size": PNG["size"] + 1}):
        refused("envelope", {**GOOD, "type": "attach-view", "blob": bad})


def test_hand_over_bodies() -> None:
    for kind in HAND_OVER:
        check(BODY[kind], {"fragment": FRAG, "viewpoint": VIEW})
    planes = [{"location": [0, 0, 0], "direction": [0, 0, 1]}]
    check(BODY["attach-view"], {"fragment": FRAG, "viewpoint": {**VIEW, "clipping_planes": planes}})
    ortho = {**CAMERA, "view_to_world_scale": 2.5}
    one = ["2O2Fr$t4X7Zf8NOew3FLOH"]
    bad_views = [
        {},  # no camera
        {**VIEW, "orthogonal_camera": ortho},  # two cameras
        {**VIEW, "clipping_planes": planes * 7},
        {**VIEW, "components": {"selection": [f"0{i:021d}" for i in range(201)]}},
        {**VIEW, "components": {"selection": one * 2}},
        {**VIEW, "__proto__": {}},
        {"perspective_camera": {**CAMERA, "field_of_view": 180}},
    ]
    for view in bad_views:
        refused(BODY["attach-view"], {"fragment": FRAG, "viewpoint": view})


def test_ready_and_hello() -> None:
    check(BODY["ready"], {"viewer_version": "0.1.0", "versions": [1], "verbs": ["open"]})
    check(BODY["ready"], {"viewer_version": "0.1.0", "versions": [1], "verbs": VERBS})
    for body in (
        {"viewer_version": "1", "versions": [2], "verbs": []},
        {"viewer_version": "1", "versions": [1], "verbs": [*VERBS, "open"]},  # eight, a repeat
        {"viewer_version": "1", "versions": [1], "verbs": ["hello"]},  # not a viewer verb
        {"viewer_version": "1", "versions": [1]},
    ):
        refused(BODY["ready"], body)
    for caps in ([], ["navigate"]):
        check(BODY["hello"], {"version": 1, "capabilities": caps})
    for body in (
        {"version": 2, "capabilities": []},
        {"version": 1, "capabilities": ["create"]},
        {"version": 1, "capabilities": ["navigate", "navigate"]},
        {"version": 1},
        {"version": 1, "capabilities": [], "extra": 1},
    ):
        refused(BODY["hello"], body)


def test_open_capabilities_and_ttl() -> None:
    signed, external = SAMPLES["signed"], SAMPLES["external"]
    for ttl in (60, 300, 900):
        check(BODY["open"], {**signed, "ttl_seconds": ttl})
    check(BODY["open"], {**external, "capabilities": ["navigate"]})
    without_ttl = {k: v for k, v in signed.items() if k != "ttl_seconds"}
    without_caps = {k: v for k, v in external.items() if k != "capabilities"}
    bad = [
        {**signed, "ttl_seconds": 59},
        {**signed, "ttl_seconds": 901},
        {**signed, "ttl_seconds": 300.5},
        without_ttl,  # a signed source needs its lifetime
        without_caps,
        {**external, "capabilities": ["create"]},
        {**external, "sources": external["sources"] * 21},
        {**external, "sources": [{"url": "http://a.example/x", "mode": "external"}]},
        {**external, "label": "x" * 121},
    ]
    for body in bad:
        refused(BODY["open"], body)


def test_show_and_the_empty_bodies() -> None:
    show = BODIES["show"]
    for mode in ("select", "highlight", "isolate"):
        check(BODY["show"], {**show, "mode": mode})
    for body in (
        {**show, "mode": "zoom"},
        {**show, "label": ""},
        {**show, "label": "x" * 121},
        {k: v for k, v in show.items() if k != "label"},
        {**show, "extra": 1},
    ):
        refused(BODY["show"], body)
    for kind in ("clear", "close", "need-packet"):
        check(BODY[kind], {})
        for extra in ({"fragment": FRAG}, {"id": "x"}, {"__proto__": {}}):
            refused(BODY[kind], extra)


def test_navigate_carries_one_model_fragment_with_s_or_e() -> None:
    scope = "01ARZ3NDEKTSV4RRFFQ69G5FAZ"
    good = [f"{FRAG}?s={scope}", f"{FRAG}?e={ids(1)}", f"{FRAG}?e={ids(20)}"]
    good.append(f"{FRAG}?s={scope}&e={ids(3)}")
    for fragment in good:
        check(BODY["navigate"], {"fragment": fragment})
    bad = [
        FRAG,  # neither s nor e
        f"{FRAG}?b=0,0,0,1,1,1",
        f"{FRAG}?e={ids(21)}",  # over 20 ids
        f"{FRAG}?s={scope}&e={ids(21)}",
        f"tlf:1/d/{DOC}@~?p=2",  # a drawing
        f"tlf:1/d/{DOC}@~?p=2&r=0.1,0.1,0.5,0.5",
    ]
    for fragment in bad:
        refused(BODY["navigate"], {"fragment": fragment})
    for extra in ({"label": "x"}, {"record_id": "R1"}, {"url": "https://a.example/x"}):
        refused(BODY["navigate"], {"fragment": good[0], **extra})
    refused(BODY["navigate"], {})


def test_the_other_bodies() -> None:
    check(BODY["selection-changed"], {"fragment": FRAG})
    texts = ["Created.", "Attached.", "That location is not available."]
    for text in (*texts, "That did not work.", "Shown on the page."):
        check(BODY["result"], {"ok": True, "text": text})
    refused(BODY["result"], {"ok": True, "text": "free text"})
    refused(BODY["result"], {"ok": True})
    refused(BODY["selection-changed"], {"fragment": "x" * 6001})
