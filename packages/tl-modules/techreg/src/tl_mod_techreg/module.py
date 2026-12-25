"""What the register module gives the platform (``tl_core.modules``; ADR-0010, ADR-0043, ADR-0046).

The entry point ``throughline.modules`` / ``techreg`` in this package's ``pyproject.toml`` names
``spec``. The record, the events and the command are declared in
``schema/modules/techreg/kit.yaml`` (compiled to ``_kit.py``); what a declaration cannot say is in
``hooks.py``. ``SetItemClass`` (``handlers/classify.py``) sets the class of an item and of
everything under it. ``ReviseRegisterItem`` and ``SupersedeItem`` (``handlers/changes.py``) and the
declared ``VoidItem`` change an Active item. ``ApplyRegisterImport`` (``handlers/imports.py``; CLI
``tl techreg import``, ``cli.py``) creates and revises items from a file. An item is its own
confidentiality source (``cur_techreg_item.class``, NULL means internal), so the module adds no
``SUBJECT_LINKS`` row. ``techreg.Item`` is online only (offline class ``none``). No command is
proposable; all are ``delegation: excluded:reserved`` (the first slice is closed to agents). The
only generic command an item takes is ``SetPsetValues`` (the values of its property sets), refused
on a Superseded or Void item (``guards.py``). The item types come from the adopted pack
(``rules.AdoptedPackRules``); ``types_loader`` checks the section when a package is published.
A route traveler may follow an item (``traveler_subject.py``).
"""

from __future__ import annotations

from tl_core.kit.engine import command_rows
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_techreg._kit import KIT, VoidItem
from tl_mod_techreg.commands import (
    ApplyRegisterImport,
    CreateItem,
    ReviseRegisterItem,
    SetItemClass,
    SupersedeItem,
)
from tl_mod_techreg.guards import frozen_values
from tl_mod_techreg.hooks import HOOKS
from tl_mod_techreg.names import ITEM

#: The models of the custom commands are hand-written: their text and property-set validators are
#: rules.
TECHREG_COMMANDS = command_rows(
    KIT,
    (CreateItem, SetItemClass, ReviseRegisterItem, SupersedeItem, VoidItem, ApplyRegisterImport),
    HOOKS,
)


def spec() -> ModuleSpec:
    return module_spec(
        KIT,
        TECHREG_COMMANDS,
        commands="tl_mod_techreg.module:TECHREG_COMMANDS",
        hooks=HOOKS,
        cli_groups=("tl_mod_techreg.cli:techreg_app",),
        generic_guards={(ITEM, "SetPsetValues"): frozen_values},
        package_loaders=("tl_mod_techreg.types_loader:load_package_item_types",),
        traveler_subjects=("tl_mod_techreg.traveler_subject:ITEM_SUBJECT",),
    )


CONFIDENTIAL = spec().confidential


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return list(spec().projectors())
