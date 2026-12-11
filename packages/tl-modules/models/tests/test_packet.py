"""The open packet (ADR-0033 decision 2; the bridge "What a packet is"; P2-MOD2 S3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from tl_mod_models.packet import CAPABILITIES, PacketError, build_open_packet
from tl_mod_models.resolve import Resolved, StoredFile
from tl_mod_models.views import ModelRow

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
KIT = ROOT / "docs/reference/viewer-contract"
SCHEMA = json.loads((KIT / "bridge-messages.schema.json").read_text(encoding="utf-8"))
OPEN = Draft202012Validator(
    {"$schema": SCHEMA["$schema"], "$defs": SCHEMA["$defs"], "$ref": "#/$defs/body_open"}
)
FRAGMENT = "tlf:1/m/01ARZ3NDEKTSV4RRFFQ69G5FAV@01ARZ3NDEKTSV4RRFFQ69G5FAW"
EXTERNAL = "https://owner-storage.example/models/tower-a.ifc"


def model(storage: str) -> ModelRow:
    return ModelRow(
        id="01ARZ3NDEKTSV4RRFFQ69G5FAV",
        title="Tower A",
        storage=storage,
        document_id="01ARZ3NDEKTSV4RRFFQ69G5FAX" if storage == "stored" else None,
        lifecycle="active",
        registered_by="user:dora",
        registered_at="2026-12-01T00:00:00+00:00",
        revisions=0,
        scopes=0,
    )


def resolved(
    stored: int = 0, external: int = 0, *, label: str = "Tower A, structure", storage: str = ""
) -> Resolved:
    return Resolved(
        kind="model",
        model=model(storage or ("stored" if stored else "external")),
        revision_id="01ARZ3NDEKTSV4RRFFQ69G5FAW",
        scope=None,
        fragment=FRAGMENT,
        label=label,
        stored_files=tuple(StoredFile(f"FILE{i:022d}", 10 + i) for i in range(stored)),
        locators=tuple(f"https://owner-storage.example/m/{i}.ifc" for i in range(external)),
    )


def sign(file_id: str) -> str:
    return f"https://viewer-bytes.example/viewer-bytes/TOKEN-{file_id}"


def build(res: Resolved, *, caps: Any = (), ttl: int | None = 300) -> dict[str, Any]:
    packet = build_open_packet(res, sign=sign, capabilities=caps, ttl_seconds=ttl)
    assert not list(OPEN.iter_errors(packet)), list(OPEN.iter_errors(packet))
    return packet


def test_a_signed_packet_validates_against_the_kit_schema() -> None:
    packet = build(resolved(stored=2))
    assert packet["fragment"] == FRAGMENT and packet["label"] == "Tower A, structure"
    assert [s["mode"] for s in packet["sources"]] == ["signed", "signed"]
    assert packet["ttl_seconds"] == 300 and packet["capabilities"] == []
    assert packet["sources"][0]["url"].endswith("FILE0000000000000000000000")


def test_the_samples_of_the_kit_pass_the_same_validator() -> None:
    for name in ("signed.json", "external.json"):
        sample = json.loads((KIT / "samples" / name).read_text(encoding="utf-8"))
        assert not list(OPEN.iter_errors(sample)), name


def test_an_external_packet_has_no_ttl() -> None:
    packet = build(resolved(external=1), ttl=None)
    assert packet["sources"] == [
        {"url": "https://owner-storage.example/m/0.ifc", "mode": "external"}
    ]
    assert "ttl_seconds" not in packet
    assert "ttl_seconds" not in build(resolved(external=1), ttl=300)  # none signed, none shown


def test_signed_sources_come_first_in_file_order_then_external() -> None:
    packet = build(resolved(stored=2, external=2, storage="stored"))
    assert [s["mode"] for s in packet["sources"]] == ["signed", "signed", "external", "external"]
    assert [s["url"] for s in packet["sources"][2:]] == [
        "https://owner-storage.example/m/0.ifc",
        "https://owner-storage.example/m/1.ifc",
    ]
    assert packet["sources"][0]["url"] < packet["sources"][1]["url"]


def test_one_and_twenty_sources_pass_and_twenty_one_raises() -> None:
    assert len(build(resolved(stored=1))["sources"]) == 1
    assert len(build(resolved(stored=20))["sources"]) == 20
    assert len(build(resolved(stored=10, external=10, storage="stored"))["sources"]) == 20
    with pytest.raises(PacketError):
        build_open_packet(resolved(stored=21), sign=sign, capabilities=(), ttl_seconds=300)
    with pytest.raises(PacketError):
        build_open_packet(
            resolved(stored=11, external=10, storage="stored"),
            sign=sign,
            capabilities=(),
            ttl_seconds=300,
        )
    with pytest.raises(PacketError):
        build_open_packet(resolved(external=21), sign=sign, capabilities=(), ttl_seconds=None)


def test_nothing_is_signed_for_a_packet_that_will_not_be_built() -> None:
    issued: list[str] = []

    def counting(file_id: str) -> str:
        issued.append(file_id)
        return sign(file_id)

    for bad in (resolved(stored=21), resolved(stored=3)):
        ttl = 59 if bad.stored_files and len(bad.stored_files) == 3 else 300
        with pytest.raises(PacketError):
            build_open_packet(bad, sign=counting, capabilities=(), ttl_seconds=ttl)
    assert issued == []


def test_a_stored_model_without_files_raises() -> None:
    with pytest.raises(PacketError):
        build_open_packet(resolved(storage="stored"), sign=sign, capabilities=(), ttl_seconds=300)
    with pytest.raises(PacketError):
        build_open_packet(resolved(), sign=sign, capabilities=(), ttl_seconds=None)  # no source


def test_ttl_is_required_and_bounded_when_a_source_is_signed() -> None:
    res = resolved(stored=1)
    for ttl in (None, 59, 901, 0):
        with pytest.raises(PacketError):
            build_open_packet(res, sign=sign, capabilities=(), ttl_seconds=ttl)
    for ttl in (60, 900):
        assert build(res, ttl=ttl)["ttl_seconds"] == ttl
    with pytest.raises(PacketError):
        build_open_packet(res, sign=sign, capabilities=(), ttl_seconds=True)  # type: ignore[arg-type]


def test_capabilities_are_sorted_and_from_the_closed_set() -> None:
    assert CAPABILITIES == {"navigate"}
    assert build(resolved(stored=1), caps=["navigate", "navigate"])["capabilities"] == ["navigate"]
    assert build(resolved(stored=1), caps=set())["capabilities"] == []
    for bad in (["edit"], ["navigate", "delete"], [""]):
        with pytest.raises(PacketError):
            build_open_packet(resolved(stored=1), sign=sign, capabilities=bad, ttl_seconds=300)


def test_the_label_is_plain_and_at_most_120_characters() -> None:
    long = build(resolved(stored=1, label="x" * 300))
    assert long["label"] == "x" * 120
    plain = build(resolved(stored=1, label="Tower\x00 A‮,\n structure"))
    assert plain["label"] == "Tower A, structure"
    with pytest.raises(PacketError):
        build_open_packet(
            resolved(stored=1, label="\x00\x01"), sign=sign, capabilities=(), ttl_seconds=300
        )


def test_an_address_that_is_not_https_is_refused() -> None:
    for url in ("http://x.example/a", "ftp://x/a", "", "https://" + "a" * 2000):
        with pytest.raises(PacketError):
            build_open_packet(
                resolved(stored=1), sign=lambda _f, u=url: u, capabilities=(), ttl_seconds=300
            )


def test_the_packet_holds_no_key_other_than_the_schemas() -> None:
    allowed = set(SCHEMA["$defs"]["body_open"]["properties"])
    for res in (
        resolved(stored=2),
        resolved(external=1),
        resolved(stored=1, external=1, storage="stored"),
    ):
        packet = build(res)
        assert set(packet) <= allowed
        assert all(set(s) == {"url", "mode"} for s in packet["sources"])
        text = json.dumps(packet)
        for private in ("user:dora", res.model.id, res.revision_id, "registered"):
            assert private not in text.replace(res.fragment, "")


def test_the_error_names_no_input() -> None:
    with pytest.raises(PacketError) as caught:
        build_open_packet(
            resolved(stored=1, label="SECRET"), sign=sign, capabilities=["SECRET"], ttl_seconds=300
        )
    assert "SECRET" not in str(caught.value) and not caught.value.args[1:]
