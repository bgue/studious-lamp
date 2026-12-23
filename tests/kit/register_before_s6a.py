"""The register with no command that reaches Superseded or Void, as it was before P2-REGISTER-S6a:
the suite's own tests of ``KitCase.moves`` and of a path that is missing need such a module."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit.common import version_of
from tl_core.kit.hooks import KitHooks
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleSpec
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_mod_techreg._kit import KIT
from tl_mod_techreg.hooks import HOOKS
from tl_mod_techreg.module import TECHREG_COMMANDS
from tl_mod_techreg.names import T_SUPERSEDE, T_VOID
from tl_mod_techreg.testing import CASE
from tl_testkit.kit.world import KitWorld

_KEPT = ("CreateItem", "SetItemClass")


def spec() -> ModuleSpec:
    kit = replace(KIT, commands=tuple(c for c in KIT.commands if c.name in _KEPT))
    hooks = KitHooks(handlers={n: HOOKS.handlers[n] for n in _KEPT}, events=HOOKS.events)
    rows = tuple(row for row in TECHREG_COMMANDS if row.model.__name__ in _KEPT)
    return module_spec(kit, rows, commands="tl_mod_techreg.module:TECHREG_COMMANDS", hooks=hooks)


def _transition(transition: str) -> Callable[[KitWorld, str], None]:
    def move(world: KitWorld, record_id: str) -> None:
        with cf.system_view(), open_uow(world.db) as uow:
            handle_transition_workflow(
                uow,
                TransitionWorkflow(
                    actor="user:lead",
                    source="test",
                    scope=world.scope,
                    stream_id=record_id,
                    expected_version=version_of(uow.conn(), record_id),
                    transition=transition,
                    reason="test",
                ),
                by_module=True,
            )

    return move


BEFORE = replace(
    CASE,
    spec=spec,
    answers={name: CASE.answers[name] for name in _KEPT},
    paths={"Active": ()},
    moves={"Superseded": _transition(T_SUPERSEDE), "Void": _transition(T_VOID)},
    unreached={
        **CASE.unreached,
        "Item.Revised": "no command of this register appends it",
        "Item.Superseded": "no command of this register appends it",
        "Item.Voided": "no command of this register appends it",
    },
    exempt={"Item.superseded_by_key": "no command of this register supersedes an item"},
)
