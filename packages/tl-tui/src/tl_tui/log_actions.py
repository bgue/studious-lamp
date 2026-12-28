"""How a log shows what the server offers on a record, and runs it (P1-UX2-S3).

The server says which commands the viewer may run on a record now (``client.allowed_actions``).
This module only presents those offers: ``ACTION_UI`` maps a command name to a key, the questions
to ask first and how to build the command from the answers. An offer whose command has no entry is
not shown (it is logged once); the screen never invents an action and never decides who may do
what. The command still checks the state and the access when it runs, and a refusal goes to the
status line (``LogScreen.command``, off the UI thread; ``LogScreen.attempt`` for the rest).

A command is built with a placeholder envelope (``ENVELOPE``); ``stamp`` puts the real actor and
scope on it just before it is sent. The table and those helpers live in ``tl_tui.action_ui`` (no
``textual``); this module re-exports them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from textual.screen import ModalScreen
from tl_core.actions import RecordActions
from tl_core.kit.registry import find_command
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import ServiceError
from tl_core.services.psets import SetPsetValues
from tl_mod_engineering.commands import API_COMMANDS as ENGINEERING_COMMANDS
from tl_mod_schemareg.handlers.adoption import AdoptSchemaSet

from tl_tui.action_ui import (
    ACTION_UI,
    ENVELOPE,
    ActionUi,
    Build,
    FormField,
    Prepare,
    carried_unknown,
    offered,
    stamp,
    without_keys,
)
from tl_tui.client import ClientInterface
from tl_tui.labels_load import forget_labels
from tl_tui.widgets.action_form import ActionFormScreen
from tl_tui.widgets.log_screen import LogAction, LogScreen

log = logging.getLogger(__name__)

#: The names that moved to ``tl_tui.action_ui`` and are still importable from here.
__all__ = [
    "ACTION_UI",
    "ADD_PROPERTY_KEY",
    "ENVELOPE",
    "ActionUi",
    "Build",
    "FormField",
    "FormOf",
    "Prepare",
    "Runner",
    "add_property_actions",
    "log_actions",
    "run_module_command",
    "screen_runner",
    "stamp",
    "without_keys",
]

#: ``(label, ui, prepare)``: asks what ``ui`` asks (if anything), then sends ``prepare(values)``.
Runner = Callable[[str, "ActionUi", Prepare], None]
#: ``(label, ui)``: the form that asks what ``ui`` asks, when the plain one does not do.
FormOf = Callable[[str, "ActionUi"], ModalScreen[dict[str, str] | None]]


_ENGINEERING = frozenset(spec.model.__name__ for spec in ENGINEERING_COMMANDS)
_unknown_logged: set[str] = set()


def run_module_command(client: ClientInterface, name: str, cmd: Command) -> CommandResult:
    """Run a command of a kit module, or of the engineering or the correspondence table (the
    client checks both the name and the access; a name in none raises ``ForbiddenError``)."""
    if find_command(name) is not None:
        done = client.kit_command(name, cmd)
    elif name in _ENGINEERING:
        done = client.engineering_command(name, cmd)
    else:
        done = client.correspondence_command(name, cmd)
    forget_labels(client)  # a code list, a mnemonic or a domain may have changed
    return done


def log_actions(
    offers: RecordActions,
    ui: Mapping[str, ActionUi],
    run: Runner,
    *,
    version: int | None = None,
) -> list[LogAction]:
    """One ``LogAction`` per offer that has a UI entry, in the order the server gave them.

    An offer whose command has no entry is left out (logged once per command): the screen never
    invents an action. ``run(label, ui, prepare)`` is what pressing the key does.
    """
    shown: list[LogAction] = []
    for offer in offers.actions:
        entry = ui.get(offer.command)
        if entry is None:
            if offer.command not in _unknown_logged:
                _unknown_logged.add(offer.command)
                log.info("no screen action for the offered command %s", offer.command)
            continue
        entry = offered(entry, offer)
        shown.append(
            LogAction(
                entry.key,
                offer.label,
                _runner_of(offer.command, offer.label, entry, offers.record_id, version, run),
            )
        )
    return shown


def _runner_of(
    command: str, label: str, entry: ActionUi, record_id: str, version: int | None, run: Runner
) -> Callable[[], None]:
    def prepare(values: dict[str, str]) -> tuple[str, Command]:
        return command, entry.build({**values, **entry.carries}, record_id, version)

    def go() -> None:
        run(label, entry, prepare)

    return go


def screen_runner(
    screen: LogScreen[Any],
    client: ClientInterface,
    *,
    actor: str,
    scope: str,
    form: FormOf | None = None,
) -> Runner:
    """The runner of a log: asks through ``ActionFormScreen`` (or the screen ``form`` makes) when
    the action asks anything, then sends the stamped command through ``screen.command`` so a
    refusal reaches the status line."""

    def send(label: str, prepare: Prepare, values: dict[str, str]) -> None:
        name, cmd = prepare(values)  # built on the UI thread; only the client call goes off it
        stamped = stamp(cmd, actor=actor, scope=scope)
        screen.command(label, lambda: run_module_command(client, name, stamped))

    def run(label: str, entry: ActionUi, prepare: Prepare) -> None:
        if why := carried_unknown(entry.carries, entry.fields):
            raise ServiceError(why)  # ``attempt`` puts it on the status line
        if not entry.opens:
            send(label, prepare, {})  # runs inside the attempt that pressed the key
            return

        def answered(values: dict[str, str] | None) -> None:
            if values is not None:
                screen.attempt(lambda: send(label, prepare, values))

        asked = (form or _plain_form)(label, entry)
        screen.app.push_screen(asked, answered)

    return run


def _plain_form(label: str, entry: ActionUi) -> ActionFormScreen:
    return ActionFormScreen(label, entry.questions, confirm=entry.confirm, shows=entry.shows)


#: The key of ``Add property`` in every log of records (``plus``: the ``+`` key).
ADD_PROPERTY_KEY = "plus"


def add_property_actions(
    screen: LogScreen[Any],
    client: ClientInterface,
    offers: RecordActions,
    *,
    actor: str,
    scope: str,
) -> list[LogAction]:
    """``[+] Add property`` for the record ``offers`` is about, unless the viewer cannot write it:
    an agent only proposes, and a voided record changes no more. The form sends nothing; its
    command goes through ``screen.command``, so a refusal reaches the status line."""
    if actor.startswith("agent:") or offers.state == "Void":
        return []

    def run() -> None:
        from tl_tui.widgets.add_property_form import open_add_property  # noqa: PLC0415
        from tl_tui.widgets.schema_screen import SchemaWorkbenchScreen  # noqa: PLC0415

        def write(cmd: SetPsetValues) -> None:
            client.set_pset_values(cmd)

        def send(cmd: SetPsetValues) -> None:
            screen.command("Add property", lambda: write(cmd))

        def workbench(package: str) -> None:
            screen.app.push_screen(SchemaWorkbenchScreen(client, scope, actor, package=package))

        def adopt(cmd: AdoptSchemaSet) -> bool:
            def run() -> None:
                client.schemareg_command("AdoptSchemaSet", cmd)
                forget_labels(client)  # an adopted package can move code lists and labels

            return screen.attempt(run)

        open_add_property(
            screen,
            client,
            scope=scope,
            record_id=offers.record_id,
            actor=actor,
            is_admin=bool(getattr(screen.app, "is_admin", False)),
            send=send,
            workbench=workbench,
            adopt=adopt,
        )

    return [LogAction(ADD_PROPERTY_KEY, "Add property", run)]
