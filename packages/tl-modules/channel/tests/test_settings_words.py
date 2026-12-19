"""The D6 settings, the five access words, the reserved source prefix, the thread fields."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from tl_core.auth.access_words import load_access_words, table_word
from tl_core.services.errors import InvalidSettingValueError
from tl_core.services.reserved import PHASE2_SOURCE_PREFIXES, RESERVED_SOURCE_PREFIXES
from tl_core.settings import registry
from tl_core.settings.values import normalise
from tl_mod_channel.names import ACCESS_WORDS, KILL_SWITCH
from tl_schema import catalog

ROOT = Path(__file__).resolve().parents[4]

#: key -> (type, default); the plan's D6 list.
D6: dict[str, tuple[str, Any]] = {
    "channel.kill_switch": ("bool", False),
    "channel.countries": ("list", ["CA", "US"]),
    "channel.retention_days": ("int", 30),
    "channel.reply_max_hours": ("int", 24),
    "channel.inbound_dedupe_hours": ("int", 72),
    "channel.binding_idle_days": ("int", 90),
    "channel.rebind_cooloff_hours": ("int", 24),
    "channel.notices.per_person_per_day": ("int", 6),
    "channel.notices.safety_per_person_per_day": ("int", 20),
    "channel.notices.record_window_minutes": ("int", 60),
    "channel.quiet_hours": (
        "json",
        {
            "sms": {"start": "19:00", "end": "06:00"},
            "chat_direct": {"start": "19:00", "end": "06:00"},
        },
    ),
    "channel.spend.monthly_cap_usd": ("decimal", 100),
    "channel.spend.alert_percent": ("int", 80),
    "channel.spend.price_per_unit": ("json", {"fake-sms": 0, "fake-chat": 0}),
    "channel.volume.monthly_cap_units": ("int", 2000),
    "channel.relay.enabled": ("bool", False),
    "channel.relay.max_segments": ("int", 2),
    "channel.proof.code_digits": ("int", 6),
    "channel.proof.ttl_minutes": ("int", 10),
    "channel.proof.max_attempts": ("int", 3),
    "channel.proof.sends_per_hour": ("int", 3),
}


PLATFORM = ["platform"]
COMPANY = ["platform", "company"]
PROJECT = ["platform", "company", "project"]
#: key -> (scopes, lockable): where a value may be set, and whether the company may lock it.
SCOPES: dict[str, tuple[list[str], bool]] = {
    "channel.kill_switch": (PROJECT, True),
    "channel.countries": (COMPANY, True),
    "channel.retention_days": (COMPANY, True),
    "channel.reply_max_hours": (COMPANY, True),
    "channel.inbound_dedupe_hours": (PLATFORM, False),
    "channel.binding_idle_days": (COMPANY, True),
    "channel.rebind_cooloff_hours": (COMPANY, True),
    "channel.notices.per_person_per_day": (PROJECT, True),
    "channel.notices.safety_per_person_per_day": (PROJECT, True),
    "channel.notices.record_window_minutes": (PROJECT, True),
    "channel.quiet_hours": (PROJECT, True),
    "channel.spend.monthly_cap_usd": (PROJECT, True),
    "channel.spend.alert_percent": (PROJECT, True),
    "channel.spend.price_per_unit": (COMPANY, True),
    "channel.volume.monthly_cap_units": (PROJECT, True),
    "channel.relay.enabled": (PROJECT, True),
    "channel.relay.max_segments": (PROJECT, True),
    "channel.proof.code_digits": (PLATFORM, False),
    "channel.proof.ttl_minutes": (PLATFORM, False),
    "channel.proof.max_attempts": (PLATFORM, False),
    "channel.proof.sends_per_hour": (PLATFORM, False),
}


def test_every_channel_setting_has_its_scopes_and_lockable_flag() -> None:
    defs = {k: d for k, d in registry.definitions().items() if k.startswith("channel.")}
    assert set(SCOPES) == set(D6) == set(defs)
    for key, (scopes, lockable) in SCOPES.items():
        assert (defs[key].scopes, defs[key].lockable) == (scopes, lockable), key


def test_the_channel_settings_are_exactly_the_d6_list_with_its_defaults() -> None:
    defs = {k: d for k, d in registry.definitions().items() if k.startswith("channel.")}
    assert set(defs) == set(D6)
    for key, (kind, default) in D6.items():
        assert (defs[key].type, defs[key].default) == (kind, default), key


def test_the_kill_switch_is_off_lockable_and_set_at_three_layers() -> None:
    defn = registry.definitions()[KILL_SWITCH]
    assert defn.default is False and defn.type == "bool"
    assert defn.scopes == ["platform", "company", "project"]
    assert defn.lockable and defn.risk == "advanced"


def test_every_channel_default_is_a_valid_value_and_has_text() -> None:
    for key, defn in registry.definitions().items():
        if key.startswith("channel."):
            normalise(defn, defn.default)
            assert defn.description and defn.docs and defn.since, key


def test_the_relay_is_off_by_default_and_the_spend_keys_are_advanced() -> None:
    defs = registry.definitions()
    assert defs["channel.relay.enabled"].default is False
    assert defs["channel.spend.monthly_cap_usd"].risk == "advanced"


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("channel.retention_days", 0),
        ("channel.countries", ["Canada"]),
        ("channel.notices.per_person_per_day", 101),
        ("channel.proof.max_attempts", 11),
    ],
)
def test_a_value_outside_the_bounds_is_refused(key: str, bad: Any) -> None:
    with pytest.raises(InvalidSettingValueError):
        normalise(registry.definitions()[key], bad)


def test_the_five_access_words_are_at_the_stated_level() -> None:
    words = load_access_words()
    assert ACCESS_WORDS == {
        "channel.view": "controller",
        "channel.bind": "user",
        "channel.end": "controller",
        "channel.relay.send": "user",
        "channel.relay.optin": "user",
    }
    for word, level in ACCESS_WORDS.items():
        assert words[word] == level == table_word(word)
    assert {w for w in words if w.startswith("channel.")} == set(ACCESS_WORDS)


def test_the_channel_source_prefix_is_reserved() -> None:
    assert "channel:" in PHASE2_SOURCE_PREFIXES and "channel:" in RESERVED_SOURCE_PREFIXES


def _payload_schema() -> dict[str, Any]:
    envelope = catalog.envelope_schema("Thread.MessagePosted")
    return envelope["properties"]["data"]["properties"]["detail"]


def test_the_new_thread_fields_are_optional_and_old_payloads_still_validate() -> None:
    schema = _payload_schema()
    assert "via" in schema["properties"] and "binding_id" in schema["properties"]
    assert "via" not in schema.get("required", []) and "binding_id" not in schema.get(
        "required", []
    )
    old = catalog.sample("Thread.MessagePosted")["payload"]
    assert "via" not in old and "binding_id" not in old
    validator = Draft202012Validator(schema)
    assert not list(validator.iter_errors(old))
    with_via = {**old, "via": "sms", "binding_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1"}
    assert not list(validator.iter_errors(with_via))
    assert not list(validator.iter_errors({**old, "via": "chat"}))


def test_via_is_sms_or_chat_and_binding_id_is_a_ulid() -> None:
    props = _payload_schema()["properties"]
    assert sorted(props["via"]["anyOf"][0]["enum"]) == ["chat", "sms"]
    validator = Draft202012Validator(_payload_schema())
    old = catalog.sample("Thread.MessagePosted")["payload"]
    assert list(validator.iter_errors({**old, "via": "email"}))
    assert list(validator.iter_errors({**old, "via": "sms", "binding_id": "+15555550100"}))
