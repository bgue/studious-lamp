"""The channel module spec (P2-FIELD S2a, S2b, S5): one record type, one projector, commands."""

from __future__ import annotations

from tl_core import confidentiality
from tl_core.modules import ModuleSpec, load_modules
from tl_mod_channel import MODULE
from tl_mod_channel.module import CHANNEL_COMMANDS, projectors, spec
from tl_mod_channel.names import BINDING, BINDING_EVENTS, EVENT_TYPES, MESSAGE_EVENTS, RECORD_TYPES
from tl_mod_channel.projectors import BindingProjector


def test_spec_loads_with_one_record_type_and_one_projector() -> None:
    built = spec()
    assert isinstance(built, ModuleSpec)
    assert built.name == MODULE == "channel"
    assert built.record_types == frozenset({BINDING}) == RECORD_TYPES
    assert [type(p) for p in built.projectors()] == [BindingProjector]
    assert [type(p) for p in projectors()] == [BindingProjector]


def test_nine_commands_no_proposal_no_draft_no_generic_command() -> None:
    built = spec()
    assert len(CHANNEL_COMMANDS) == 9
    assert built.commands == "tl_mod_channel.module:CHANNEL_COMMANDS"
    assert set(built.command_words) == {c.model.__name__ for c in CHANNEL_COMMANDS}
    assert tuple(built.proposable) == ()
    assert dict(built.offline_drafts) == {}
    assert dict(built.generic_commands) == {}
    assert not built.company_roles
    assert not built.read_routers and not built.tools
    assert built.cli_groups == ("tl_mod_channel.cli:channel_app",)


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert BINDING in by_name["channel"].record_types


def test_the_projector_handles_the_eleven_events() -> None:
    assert BindingProjector.handles == EVENT_TYPES == BINDING_EVENTS | MESSAGE_EVENTS
    assert BINDING_EVENTS.isdisjoint(MESSAGE_EVENTS)


def test_a_binding_has_no_confidentiality_row_and_no_scanned_stream() -> None:
    """README D4, D15: no subject link, no `channel.*` scanned stream, no source."""
    assert spec().confidential == ()
    assert all(not str(s).startswith("channel.") for s in confidentiality.SCANNED_STREAM_TYPES)
    assert spec().subjects == ()
    assert all(
        link.record_type != BINDING and link.table != "cur_channel_binding"
        for link in confidentiality.subject_links()
    )


def test_a_binding_is_numbered_bnd_once_for_the_company() -> None:
    from pathlib import Path

    from tl_core.numbering.config import load_numbering
    from tl_mod_channel.names import NUMBERING_CODE

    path = Path(__file__).resolve().parents[4] / "schema/fixtures/numbering/patterns.yaml"
    pattern = load_numbering(path).find("company", BINDING)
    assert pattern is not None and pattern.type_code == NUMBERING_CODE == "BND"
    assert pattern.gap_free and pattern.template == "{type}-{seq:4}"
