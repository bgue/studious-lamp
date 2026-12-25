"""Append validation: modes, collection, unknown event types."""

from __future__ import annotations

import pytest
from tl_adapters import _payload_check as pc


class _Ev:
    def __init__(self, event_type: str, payload: dict[str, object], version: int = 1) -> None:
        self.event_type, self.payload, self.schema_version = event_type, payload, version


@pytest.fixture(autouse=True)
def _isolate() -> object:
    saved = pc.VIOLATIONS.copy()
    pc.VIOLATIONS.clear()
    yield None
    pc.VIOLATIONS.clear()
    pc.VIOLATIONS.update(saved)


def test_known_event_with_extra_key_is_a_violation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "collect")
    pc.validate_events([_Ev("Link.Verified", {"link_id": "x", "bogus": 1})])
    assert any(e == "Link.Verified" and k == "bogus" for (e, k, _r) in pc.VIOLATIONS)


def test_collect_does_not_raise_and_unknown_type_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "collect")
    pc.validate_events([_Ev("No.Such.Event", {})])
    assert ("No.Such.Event", "-", pc.NO_CLASS) in pc.VIOLATIONS


def test_enforce_raises_on_violation_but_not_on_missing_class(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    pc.validate_events([_Ev("No.Such.Event", {})])
    with pytest.raises(pc.PayloadInvalid, match="Link.Verified"):
        pc.validate_events([_Ev("Link.Verified", {"bogus": 1})])


def test_off_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "off")
    pc.validate_events([_Ev("Link.Verified", {"bogus": 1})])
    assert not pc.VIOLATIONS


def test_valid_payload_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    pc.validate_events([_Ev("Link.Verified", {})])
    assert pc.check("Link.Verified", 1, {}) == []


# --- module events: the event's own catalog schema (P2-TOOLS-PV1) -----------------------------


def _planned(**changes: object) -> dict[str, object]:
    return {"record_id": "r1", "feed_policy": "none", **changes}


def test_module_event_missing_a_required_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "collect")
    pc.validate_events([_Ev("Inspection.Planned", {"feed_policy": "none"})])
    assert set(pc.VIOLATIONS) == {("Inspection.Planned", "record_id", "required")}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"area": 7654321}, ("area", "type")),
        ({"feed_policy": "SECRETVALUE"}, ("feed_policy", "const")),
        ({"point": "SECRETVALUE"}, ("point", "anyOf")),
        ({"at": "SECRETVALUE"}, ("at", "format")),
    ],
)
def test_module_reasons_are_the_keyword_and_the_key(
    changes: dict[str, object], expected: tuple[str, str]
) -> None:
    assert pc.check("Inspection.Planned", 1, _planned(**changes)) == [expected]


def test_module_event_that_fits_its_schema_passes() -> None:
    assert pc.check("Inspection.Planned", 1, _planned(area=None, at="2026-01-02T03:04:05Z")) == []


def test_the_stored_form_is_checked_so_a_tuple_is_an_array() -> None:
    validator = pc.compile_detail(_doc({"type": "object", "properties": {"a": {"type": "array"}}}))
    assert pc.schema_problems(validator, {"a": (1, 2)}) == []


def test_enforce_raises_for_a_module_event(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "enforce")
    with pytest.raises(pc.PayloadInvalid, match="Inspection.Planned: record_id: required"):
        pc.validate_events([_Ev("Inspection.Planned", {"feed_policy": "none"})])


def test_an_unknown_version_has_no_class() -> None:
    assert pc.check("Inspection.Planned", 99, {}) == [("-", pc.NO_CLASS)]


def test_a_validator_is_compiled_once() -> None:
    assert pc.detail_validator("Inspection.Planned", 1) is pc.detail_validator(
        "Inspection.Planned", 1
    )


def test_off_reads_no_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "off")
    pc.detail_validator.cache_clear()
    pc.validate_events([_Ev("Inspection.Planned", {})])
    assert pc.detail_validator.cache_info().currsize == 0


def test_every_catalog_schema_compiles() -> None:
    for event_type, version in pc.payload_classes():
        assert pc.detail_validator(event_type, version) is not None


def _doc(detail: dict[str, object], **defs: object) -> dict[str, object]:
    return {"$defs": defs, "properties": {"data": {"properties": {"detail": detail}}}}


def test_defs_of_the_same_file_are_resolved() -> None:
    validator = pc.compile_detail(
        _doc(
            {"type": "object", "properties": {"a": {"$ref": "#/$defs/P"}}},
            P={"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]},
        )
    )
    assert pc.schema_problems(validator, {"a": {}}) == [("a.n", "required")]


def test_a_reference_outside_the_file_is_not_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.request

    calls: list[object] = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: calls.append(a))
    validator = pc.compile_detail(_doc({"$ref": "https://tl.example.com/schema/x.json"}))
    assert pc.schema_problems(validator, {}) == [("-", "$ref")]
    assert not calls


def test_a_key_never_holds_payload_text() -> None:
    validator = pc.compile_detail(
        _doc(
            {
                "type": "object",
                "properties": {
                    "answers": {"type": "object", "additionalProperties": {"type": "integer"}},
                    "rows": {"type": "array", "items": {"type": "integer"}},
                },
                "additionalProperties": False,
            }
        )
    )
    found = pc.schema_problems(validator, {"answers": {"SECRETKEY": "v"}, "rows": ["v"], "X9": 1})
    assert sorted(found) == [
        ("-", "additionalProperties"),
        ("answers.*", "type"),
        ("rows.[]", "type"),
    ]
