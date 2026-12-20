"""The wiring of the six binding commands (P2-FIELD S2b): words, marks, exclusions."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from tl_core.auth.access_words import table_word
from tl_core.auth.module_roles import command_index
from tl_core.modules import load_modules, module_commands, module_proposables
from tl_mod_channel.module import CHANNEL_COMMANDS

REPO = Path(__file__).resolve().parents[4]
EXCLUSIONS = tomllib.loads((REPO / "tests" / "tools" / "proposable_exclusions.toml").read_text())
BIND_NAMES = {"StartBinding", "ConfirmBinding", "OptOut", "OptIn", "EndBinding", "SetNoticesOnly"}
RELAY_NAMES = {"RelayThreadMessage", "OptInRelay", "OptOutRelay"}  # P2-FIELD S5
NAMES = BIND_NAMES | RELAY_NAMES
#: A field a command takes from the session, never from a body (L-P1-SEC1-1).
RESERVED = {
    "account",
    "actor_roles",
    "proposal",
    "created_by",
    "bound_by",
    "ended_by",
    "address_hash",
}


def test_every_command_is_there_under_the_bind_word() -> None:
    assert {c.model.__name__: c.access for c in CHANNEL_COMMANDS} == {
        **dict.fromkeys(BIND_NAMES, "channel.bind"),
        "RelayThreadMessage": "channel.relay.send",
        "OptInRelay": "channel.relay.optin",
        "OptOutRelay": "channel.relay.optin",
    }
    mine = {r.name for r in module_commands() if r.module == "channel"}
    assert mine == NAMES
    index = command_index()
    for name in BIND_NAMES:
        assert index[name] == ("channel", table_word("channel.bind")) == ("channel", "user")
    for name, word in (
        ("RelayThreadMessage", "channel.relay.send"),
        ("OptInRelay", "channel.relay.optin"),
        ("OptOutRelay", "channel.relay.optin"),
    ):
        assert index[name] == ("channel", table_word(word)) == ("channel", "user")


def test_nothing_is_proposable_and_every_command_is_excluded_for_agents() -> None:
    spec = next(m for m in load_modules() if m.name == "channel")
    assert tuple(spec.proposable) == ()
    assert not {p.model.__name__ for p in module_proposables().values()} & NAMES
    for row in CHANNEL_COMMANDS:
        name = row.model.__name__
        assert row.meta["delegation"] == "excluded:reserved", name
        assert EXCLUSIONS["commands"][name].strip(), name


def test_a_binding_allows_no_generic_command() -> None:
    spec = next(m for m in load_modules() if m.name == "channel")
    assert dict(spec.generic_commands) == {}


@pytest.mark.parametrize("row", CHANNEL_COMMANDS, ids=lambda r: r.model.__name__)
def test_a_command_forbids_extra_fields_and_has_no_reserved_one(row: object) -> None:
    model = row.model  # type: ignore[attr-defined]
    assert model.model_config.get("extra") == "forbid"
    assert not RESERVED & set(model.model_fields)
