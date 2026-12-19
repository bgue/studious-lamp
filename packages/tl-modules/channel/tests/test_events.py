"""The channel events: a sample each, no record id, no address, no body (Sec-12, Sec-14)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from tl_core.feed.cards import POLICY_EVENT_TYPES
from tl_mod_channel.names import BINDING_EVENTS, EVENT_TYPES, MESSAGE_EVENTS
from tl_schema import catalog

ROOT = Path(__file__).resolve().parents[4]
EVENTS_YAML = ROOT / "schema" / "modules" / "channel" / "events.yaml"
ULID = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
#: A field that could name a record, a record key, an address or a body.
FORBIDDEN_FIELDS = frozenset(
    {
        "record_id",
        "record_key",
        "record_ids",
        "record_ref",
        "record_refs",
        "key",
        "subject_id",
        "target_id",
        "stream_id",
        "address",
        "phone",
        "number",
        "body",
        "text",
        "title",
    }
)
#: The only fields a sample may fill with a ULID: the module's own ids.
ULID_FIELDS = frozenset({"binding_id", "message_id", "notice_id", "adapter_instance"})
EXPECTED_EVENTS = (
    "Binding.Created",
    "Binding.Activated",
    "Binding.OptedIn",
    "Binding.OptedOut",
    "Binding.Ended",
    "Binding.NoticesOnly",
    "Binding.RelayOptedIn",
    "Binding.RelayOptedOut",
    "Channel.MessageReceived",
    "Channel.MessageSent",
    "Channel.DeliveryUpdated",
)
E164 = re.compile(r"\+?[0-9]{8,15}")


def payload_classes() -> dict[str, list[str]]:
    """Event type to its slot names, from the schema source (not from a sample)."""
    classes: dict[str, Any] = yaml.safe_load(EVENTS_YAML.read_text(encoding="utf-8"))["classes"]
    found: dict[str, list[str]] = {}
    for body in classes.values():
        etype = (body.get("annotations") or {}).get("tl:event_type")
        if etype is not None:
            found[str(etype)] = list(body.get("attributes") or {})
    return found


def test_the_schema_declares_exactly_the_eleven_event_types() -> None:
    assert set(payload_classes()) == EVENT_TYPES == BINDING_EVENTS | MESSAGE_EVENTS
    assert EVENT_TYPES == set(EXPECTED_EVENTS)


@pytest.mark.parametrize("event_type", sorted(EVENT_TYPES))
def test_every_event_type_is_in_the_catalog_with_a_sample_that_validates(event_type: str) -> None:
    assert event_type in catalog.event_types()
    sample = catalog.sample(event_type)
    errors = list(
        Draft202012Validator(catalog.envelope_schema(event_type)).iter_errors(sample["envelope"])
    )
    assert not errors, errors[0].message
    assert sample["payload"]["feed_policy"] == "none"


@pytest.mark.parametrize("event_type", sorted(EVENT_TYPES))
def test_every_channel_event_has_a_policy_row(event_type: str) -> None:
    assert event_type in POLICY_EVENT_TYPES


def test_no_payload_model_has_a_record_id_or_address_or_body_field() -> None:
    """Sec-14, README D4: the record id and key stay in `ch_notice`; the address in `ch_address`."""
    for event_type, slots in payload_classes().items():
        assert not set(slots) & FORBIDDEN_FIELDS, (event_type, set(slots) & FORBIDDEN_FIELDS)


def walk(value: Any, path: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict):
        return [x for k, v in value.items() for x in walk(v, str(k))]
    if isinstance(value, list):
        return [x for v in value for x in walk(v, path)]
    return [(path, value)]


@pytest.mark.parametrize("event_type", sorted(EVENT_TYPES))
def test_a_sample_holds_a_ulid_only_in_the_modules_own_id_fields(event_type: str) -> None:
    for name, value in walk(catalog.sample(event_type)["payload"]):
        if isinstance(value, str) and ULID.match(value):
            assert name in ULID_FIELDS, (event_type, name)
        if isinstance(value, str):
            assert not E164.fullmatch(value), (event_type, name, "looks like a phone number")


def test_every_payload_names_the_binding_so_the_stream_is_known() -> None:
    for event_type in EVENT_TYPES:
        assert "binding_id" in payload_classes()[event_type], event_type


def test_opt_out_reasons_are_the_four_words() -> None:
    schema = catalog.envelope_schema("Binding.OptedOut")
    reason = _find(schema, "reason")
    assert sorted(reason["enum"]) == ["blocked", "press", "web", "word"]


def test_the_message_events_hold_ids_direction_adapter_mac_and_status_only() -> None:
    slots = payload_classes()
    assert set(slots["Channel.MessageReceived"]) == {
        "message_id",
        "binding_id",
        "adapter",
        "direction",
        "body_mac",
        "status",
        "channel_kind",
        "feed_policy",
    }
    assert {"template_id", "notice_class", "channel_kind", "relay", "body_mac"} <= set(
        slots["Channel.MessageSent"]
    )
    assert "body" not in slots["Channel.MessageSent"]
    assert set(slots["Channel.DeliveryUpdated"]) == {
        "message_id",
        "binding_id",
        "adapter",
        "direction",
        "body_mac",
        "status",
        "feed_policy",
    }


def test_the_address_hash_is_64_hex_digits() -> None:
    schema = catalog.envelope_schema("Binding.Created")
    assert _find(schema, "address_hash")["pattern"] == "^[0-9a-f]{64}$"
    good = dict(catalog.sample("Binding.Created")["payload"])
    assert re.fullmatch(_find(schema, "address_hash")["pattern"], good["address_hash"])
    assert not re.fullmatch(_find(schema, "address_hash")["pattern"], "+15555550100")


def _find(schema: dict[str, Any], name: str) -> dict[str, Any]:
    """The property schema called ``name`` of the payload (``data.detail``) in an envelope."""
    detail = schema["properties"]["data"]["properties"]["detail"]
    return detail["properties"][name]


def test_hash_key_id_is_optional_a_small_int_and_rejects_junk() -> None:
    validator = Draft202012Validator(_find_detail(catalog.envelope_schema("Binding.Created")))
    sample = catalog.sample("Binding.Created")["payload"]
    assert "hash_key_id" not in sample  # absent means key 1
    assert not list(validator.iter_errors(sample))
    assert not list(validator.iter_errors({**sample, "hash_key_id": 2}))
    assert not list(validator.iter_errors({**sample, "hash_key_id": None}))  # null reads as absent
    for junk in (0, -1, 1000, "1", 1.5):
        assert list(validator.iter_errors({**sample, "hash_key_id": junk})), junk
    assert "hash_key_id" not in payload_classes()["Binding.Activated"]
    assert "hash_key_id" in payload_classes()["Binding.Created"]


def _find_detail(schema: dict[str, Any]) -> dict[str, Any]:
    return schema["properties"]["data"]["properties"]["detail"]
