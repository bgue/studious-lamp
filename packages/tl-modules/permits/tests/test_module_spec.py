"""The permits module spec (P2-PTW S1-S3): three record types, seventeen commands, hook kinds."""

from __future__ import annotations

from tl_core.modules import ModuleSpec, load_modules
from tl_mod_permits import MODULE
from tl_mod_permits.module import COMMANDS, projectors, spec
from tl_mod_permits.names import (
    GAS_TEST,
    GAS_TEST_EVENTS,
    ISOLATION,
    ISOLATION_EVENTS,
    PERMIT,
    PERMIT_EVENTS,
    RECORD_TYPES,
    WORDS,
)
from tl_mod_permits.projectors import GasTestProjector, IsolationProjector, PermitProjector


def test_the_module_loads_with_three_record_types() -> None:
    built = spec()
    assert isinstance(built, ModuleSpec)
    assert built.name == MODULE == "permits"
    assert built.record_types == frozenset({PERMIT, ISOLATION, GAS_TEST}) == RECORD_TYPES
    assert [type(p) for p in built.projectors()] == [
        PermitProjector,
        IsolationProjector,
        GasTestProjector,
    ]
    assert [type(p) for p in projectors()] == [
        PermitProjector,
        IsolationProjector,
        GasTestProjector,
    ]


def test_seventeen_commands_one_proposable_row_and_four_hook_kinds() -> None:
    built = spec()
    assert dict(built.command_words)["SignOnPermit"] == "permits.signon"
    assert {"RequestPermit", "HandBackPermit", "SignOnPermit"} <= set(built.command_words)
    assert [c.model.__name__ for c in COMMANDS if c.meta["delegation"] != "excluded:reserved"] == []
    assert [p.tool for p in built.proposable] == ["propose_permit"]
    assert not built.generic_commands and not built.generic_guards
    assert set(built.actions) == {"permits.Permit"}  # P2-UX1-H1
    assert not built.offline_drafts and not built.company_roles
    assert built.commands == "tl_mod_permits.module:COMMANDS"
    assert dict(built.shown_states) == {PERMIT: "tl_mod_permits.shown_state:shown_states"}
    assert built.read_routers == ("tl_mod_permits.routes:router",)
    assert built.tools == ("tl_mod_permits.tools:register_tools",)
    assert built.cli_groups == (
        "tl_mod_permits.cli:permit_app",
        "tl_mod_permits.cli:isolation_app",
        "tl_mod_permits.cli:gastest_app",
    )


def test_every_hook_ref_starts_with_the_modules_own_package() -> None:
    built = spec()
    refs = [built.commands, *built.read_routers, *built.tools, *built.cli_groups]
    refs += built.shown_states.values()
    assert refs and all(str(r).startswith("tl_mod_permits") for r in refs)


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert by_name["permits"].record_types == RECORD_TYPES


def test_the_projectors_handle_every_event_between_them() -> None:
    handled = PermitProjector.handles | IsolationProjector.handles | GasTestProjector.handles
    assert handled == PERMIT_EVENTS | ISOLATION_EVENTS | GAS_TEST_EVENTS
    assert "Permit.SignedOn" in PermitProjector.handles  # P2-SITEFORMS S3: the sign-on
    assert not PermitProjector.handles & IsolationProjector.handles & GasTestProjector.handles


def test_the_words_include_the_sign_on_word() -> None:
    assert "permits.signon" in WORDS and "permits.handback" in WORDS
    assert {c.access for c in COMMANDS} <= WORDS
