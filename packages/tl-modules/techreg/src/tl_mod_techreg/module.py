"""What the register module gives the platform (``tl_core.modules``; ADR-0010, ADR-0043, ADR-0046).

The entry point ``throughline.modules`` / ``techreg`` in this package's ``pyproject.toml`` names
``spec``. The record, the events and the command are declared in
``schema/modules/techreg/kit.yaml`` (compiled to ``_kit.py``); what a declaration cannot say is in
``hooks.py``. ``SetItemClass`` (``handlers/classify.py``) sets the class of an item and of
everything under it. An item is its own confidentiality source (``cur_techreg_item.class``, NULL
means internal), so the module adds no ``SUBJECT_LINKS`` row. ``techreg.Item`` is online only
(offline class ``none``). Neither command is proposable; both are ``delegation:
excluded:reserved`` (the first slice is closed to agents). The only generic command an item takes
is ``SetPsetValues`` (the values of its property sets); no pack guards it. The item types come from
the adopted pack (``rules.AdoptedPackRules``); ``types_loader`` checks the section when a package
is published.
"""

from __future__ import annotations

from tl_core.kit.engine import command_rows
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_techreg._kit import KIT
from tl_mod_techreg.commands import CreateItem, SetItemClass
from tl_mod_techreg.hooks import HOOKS

#: The model is the hand-written one: its text and property-set validators are rules.
TECHREG_COMMANDS = command_rows(KIT, (CreateItem, SetItemClass), HOOKS)


def spec() -> ModuleSpec:
    return module_spec(
        KIT,
        TECHREG_COMMANDS,
        commands="tl_mod_techreg.module:TECHREG_COMMANDS",
        hooks=HOOKS,
        package_loaders=("tl_mod_techreg.types_loader:load_package_item_types",),
    )


CONFIDENTIAL = spec().confidential


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return list(spec().projectors())
