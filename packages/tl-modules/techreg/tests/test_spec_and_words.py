"""The module spec, its eight words and its commands (P2-REGISTER S1)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from tl_core.auth.access_words import load_access_words, table_word
from tl_core.auth.module_roles import command_index
from tl_core.modules import load_modules, module_commands, module_proposables, resolve_hook
from tl_mod_techreg import MODULE
from tl_mod_techreg._kit import VoidItem
from tl_mod_techreg.commands import (
    ApplyRegisterImport,
    CreateItem,
    CreateTravelers,
    ReviseRegisterItem,
    SetItemClass,
    SupersedeItem,
)
from tl_mod_techreg.module import CONFIDENTIAL, TECHREG_COMMANDS, projectors, spec
from tl_mod_techreg.names import (
    IMPORT,
    ITEM,
    ITEM_CLASSIFY,
    ITEM_CREATE,
    ITEM_EVENTS,
    ITEM_REVISE,
    ITEM_TABLE,
    ITEM_VOID,
    RECORD_TYPES,
    WORDS,
)
from tl_mod_techreg.projectors import RegisterProjector
from tl_schema.generated.offline_classes import OFFLINE_CLASSES

#: Level of each word (the table word it needs): one read, one user, six controller acts.
LEVELS = {
    "techreg.view": "read",
    "techreg.item.create": "user",
    "techreg.item.revise": "controller",
    "techreg.item.void": "controller",
    "techreg.item.classify": "controller",
    "techreg.import": "controller",
    "techreg.sample.select": "controller",
    "techreg.export": "controller",
}


def test_the_eight_words_and_their_levels() -> None:
    table = load_access_words()
    block = {word: level for word, level in table.items() if word.startswith("techreg.")}
    assert block == LEVELS
    assert set(WORDS) == set(LEVELS) and len(WORDS) == len(set(WORDS))


def test_create_item_uses_the_create_word_and_every_command_is_excluded_reserved() -> None:
    built = spec()
    models = [
        CreateItem,
        SetItemClass,
        ReviseRegisterItem,
        SupersedeItem,
        VoidItem,
        ApplyRegisterImport,
        CreateTravelers,
    ]
    assert [c.model for c in TECHREG_COMMANDS] == models
    words = [ITEM_CREATE, ITEM_CLASSIFY, ITEM_REVISE, ITEM_REVISE, ITEM_VOID, IMPORT, ITEM_CREATE]
    assert [c.access for c in TECHREG_COMMANDS] == words
    assert words[2:] == [
        "techreg.item.revise",
        "techreg.item.revise",
        "techreg.item.void",
        "techreg.import",
        "techreg.item.create",
    ]
    assert built.command_words == dict(zip([m.__name__ for m in models], words, strict=True))
    assert all(c.meta == {"delegation": "excluded:reserved"} for c in TECHREG_COMMANDS)
    rows = resolve_hook(built, "commands")
    assert [getattr(r, "meta") for r in rows] == [{"delegation": "excluded:reserved"}] * len(rows)  # noqa: B009
    assert built.commands == "tl_mod_techreg.module:TECHREG_COMMANDS"


def test_no_command_is_proposable_and_only_the_command_line_is_hooked() -> None:
    built = spec()
    assert tuple(built.proposable) == ()
    assert dict(built.offline_drafts) == {}
    assert not built.company_roles
    assert tuple(built.read_routers) == () and tuple(built.tools) == ()
    assert tuple(built.cli_groups) == ("tl_mod_techreg.cli:techreg_app",)
    assert tuple(built.reports) == ("tl_mod_techreg.report_rows:REPORTS",)
    assert dict(built.generic_commands) == {ITEM: frozenset({"SetPsetValues"})}


def test_one_record_type_one_projector_seven_events_offline_none() -> None:
    built = spec()
    assert built.name == MODULE == "techreg"
    assert built.record_types == RECORD_TYPES == frozenset({"techreg.Item"})
    assert [type(p) for p in built.projectors()] == [RegisterProjector]
    assert [p.name for p in projectors()] == [p.name for p in built.projectors()]
    assert [p.name for p in projectors()] == ["techreg_item"]
    followed = {"Traveler.Created", "Traveler.Reconfigured"}
    assert built.projectors()[0].handles == ITEM_EVENTS | followed
    assert ITEM_EVENTS == {
        "Item.Created",
        "Item.Revised",
        "Item.Superseded",
        "Item.Voided",
        "Item.ClassSet",
        "Item.SampleSelected",
        "Item.ReconfigFlagged",
    }
    assert OFFLINE_CLASSES[ITEM] == "none"


def test_the_item_is_its_own_confidential_source_and_adds_no_subject_row() -> None:
    from tl_core import confidentiality as cf

    (source,) = CONFIDENTIAL
    assert source.record_types == frozenset({ITEM}) and source.table == ITEM_TABLE
    assert (source.id_column, source.class_column) == ("id", "class")
    assert source.null_class == "internal"
    assert source.clearance_table is None and source.children == ()
    assert ITEM not in {link.record_type for link in cf.subject_links()}


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert ITEM in by_name["techreg"].record_types
    assert by_name["techreg"].confidential == CONFIDENTIAL


def test_the_command_is_indexed_for_the_role_check_and_named_in_the_exclusions() -> None:
    mine = {r.name for r in module_commands() if r.module == "techreg"}
    assert mine == {
        "CreateItem",
        "SetItemClass",
        "ReviseRegisterItem",
        "SupersedeItem",
        "VoidItem",
        "ApplyRegisterImport",
        "CreateTravelers",
    }
    assert (
        command_index()["CreateItem"] == ("techreg", table_word(ITEM_CREATE)) == ("techreg", "user")
    )
    exclusions = tomllib.loads(
        (Path(__file__).resolve().parents[4] / "tests/tools/proposable_exclusions.toml").read_text()
    )
    proposable = {p.model.__name__ for p in module_proposables().values()}
    for name in mine:
        assert exclusions["commands"][name].strip()
        assert name not in proposable
    assert command_index()["SetItemClass"] == ("techreg", "controller")
