"""What the scaffold module gives the platform (``tl_core.modules``; ADR-0010, ADR-0046).

The entry point ``throughline.modules`` / ``scaffold`` in this package's ``pyproject.toml`` names
``spec``. The records, events and commands are declared in ``schema/modules/scaffold/kit.yaml``
(compiled to ``_kit.py``); the rules a declaration cannot say are in ``hooks.py``. Both record types
are offline class ``none`` (a register entry and a tag are acts on the authority).
"""

from __future__ import annotations

from dataclasses import replace

from tl_core.kit.engine import command_rows
from tl_core.kit.errors import KitErrors
from tl_core.kit.module import module_spec
from tl_core.modules import HeldLink, ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_scaffold._kit import KIT, MODELS
from tl_mod_scaffold.errors import (
    ScaffoldRuleError,
    ScaffoldScopeError,
    ScaffoldStateError,
    StaleVersionError,
)
from tl_mod_scaffold.hooks import HOOKS
from tl_mod_scaffold.names import REQUIRES, SCAFFOLD

ERRORS = KitErrors(
    scope=ScaffoldScopeError,
    rule=ScaffoldRuleError,
    state=ScaffoldStateError,
    stale=StaleVersionError,
)
COMMANDS = command_rows(KIT, MODELS, HOOKS, ERRORS)
#: The name importers read the command table by.
SCAFFOLD_COMMANDS = COMMANDS
#: What a scaffold takes besides its own commands, until it is Removed. An inspection takes none.
SCAFFOLD_GENERIC_COMMANDS = frozenset(KIT.record("Scaffold").while_open)


#: ``scaffold_tagged`` reads what a work package requires, suggested links included.
HELD_LINKS = frozenset({HeldLink("awp.IWP", REQUIRES, SCAFFOLD, suggested=True)})


def spec() -> ModuleSpec:
    built = module_spec(
        KIT,
        COMMANDS,
        commands="tl_mod_scaffold.module:COMMANDS",
        hooks=HOOKS,
        read_routers=("tl_api.routes.scaffold:router",),
        reports=("tl_mod_scaffold.report_rows:REPORTS",),
    )
    return replace(built, held_links=HELD_LINKS)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return list(spec().projectors())
