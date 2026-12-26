"""``ModuleSpec`` from a ``KitModule`` (piece S3): what a kit module's ``module.py`` calls."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, text
from tl_schema.kit.ir import KitModule, RecordIR

from tl_core.auth.access_words import AccessWordError
from tl_core.auth.module_roles import normalise_word
from tl_core.kit.engine import KitRow, closed_text, initial_state
from tl_core.kit.hooks import KitHooks
from tl_core.kit.offers import actions_hook
from tl_core.kit.projector import KitProjector
from tl_core.modules import (
    ChildSource,
    ConfidentialSource,
    GenericGuard,
    ModuleLoadError,
    ModuleSpec,
    ProposableCommand,
    SubjectLink,
)
from tl_core.projection.types import Projector
from tl_core.services.errors import UnsupportedRecordTypeError

_STATE_SQL = text("SELECT status, scope FROM cur_core_record WHERE id = :id")


def _closed_guard(record: RecordIR) -> GenericGuard:
    def guard(conn: Connection, record_id: str, slot: str | None) -> None:
        del slot
        row = conn.execute(_STATE_SQL, {"id": record_id}).first()
        if row is None:  # no such record: the caller reports that
            return
        state = row.status
        if state is None:
            state = initial_state(record.record_type, str(row.scope))
        if state in record.closed:
            raise UnsupportedRecordTypeError(closed_text(record, state))

    return guard


def _confidential(kit: KitModule) -> tuple[ConfidentialSource, ...]:
    """The sources of the ``own_class`` records. Fail closed: a ``with_record`` record that
    names a root with no class is refused, because nothing would hide it."""
    classed = {r.name for r in kit.records if r.hidden.kind == "own_class"}
    for r in kit.records:
        if r.hidden.kind == "with_record" and r.hidden.root and r.hidden.root not in classed:
            raise ModuleLoadError(
                f"module {kit.name!r}: {r.record_type} names a root that has no class"
            )
    return tuple(
        ConfidentialSource(
            record_types=frozenset({r.record_type}),
            table=r.table,
            id_column="id",
            class_column=r.hidden.column,
            null_class="internal",
            children=tuple(
                ChildSource(frozenset({c.record_type}), c.table, "id", c.hidden.column)
                for c in kit.records
                if c.hidden.kind == "with_record" and c.hidden.root == r.name
            ),
        )
        for r in kit.records
        if r.hidden.kind == "own_class"
    )


def _subjects(kit: KitModule) -> tuple[SubjectLink, ...]:
    """The subject link of every ``with_record`` record without a ``root``: the declaration of the
    record is all it takes to hide it with the record its column names."""
    return tuple(
        SubjectLink(r.record_type, r.table, "id", r.hidden.column)
        for r in kit.records
        if r.hidden.kind == "with_record" and not r.hidden.root
    )


def _check_words(kit: KitModule) -> None:
    """Fail closed at load: a typo in a read or export word names the module and the record."""
    for record in kit.records:
        for word in (record.view_word, record.export_word):
            try:
                if word:
                    normalise_word(word)
            except AccessWordError:
                raise ModuleLoadError(
                    f"module {kit.name!r}: {record.record_type} names an unknown access word "
                    f"{word!r}"
                ) from None


def _proposable(kit: KitModule, rows: Sequence[KitRow]) -> tuple[ProposableCommand, ...]:
    by_name = {row.model.__name__: row for row in rows}
    made: list[ProposableCommand] = []
    for command in kit.commands:
        if not command.propose_tool:
            continue
        access = normalise_word(command.word)
        if command.delegation != "eligible" or access not in ("user", "controller", "admin"):
            raise ModuleLoadError(
                f"module {kit.name!r}: {command.name} has a proposal tool but may not be proposed"
            )
        row = by_name[command.name]
        made.append(
            ProposableCommand(
                tool=command.propose_tool,
                model=row.model,
                handler=row.handler,
                access=access,
            )
        )
    return tuple(made)


def module_spec(
    kit: KitModule,
    rows: Sequence[KitRow],
    *,
    commands: str,  # the ref of ``rows``: "tl_mod_scaffold.module:COMMANDS"
    hooks: KitHooks | None = None,
    **overrides: Any,
) -> ModuleSpec:
    """The spec of a kit module: record types, the kit projector, generic commands and their
    closed-state guard, command words, actions, proposable rows, the confidential source of an
    ``own_class`` record, the subject link of a ``with_record`` one. ``overrides`` replace a field
    (``reports=``, ``read_routers=``), except ``subjects=``, which adds to the kit's own links."""

    def projectors() -> list[Projector]:
        return [KitProjector(kit, hooks)]

    _check_words(kit)
    acted = {c.record for c in kit.commands if c.kind != "create" and c.target}
    fields: dict[str, Any] = {
        "name": kit.name,
        "record_types": frozenset(r.record_type for r in kit.records),
        "projectors": projectors,
        "generic_commands": {
            r.record_type: frozenset(r.while_open) for r in kit.records if r.while_open
        },
        "generic_guards": {
            (r.record_type, c): _closed_guard(r)
            for r in kit.records
            if r.closed
            for c in r.while_open
        },
        "command_words": {c.name: c.word for c in kit.commands},
        "commands": commands,
        "actions": {
            r.record_type: actions_hook(kit, r.name, hooks) for r in kit.records if r.name in acted
        },
        "proposable": _proposable(kit, rows),
        "confidential": _confidential(kit),
        "kit": kit,
    }
    # a hand-written link never drops one of the kit's (a type named twice is refused)
    added: Sequence[SubjectLink] = overrides.get("subjects", ())
    made: dict[str, Any] = {**fields, **overrides}
    made["subjects"] = (*_subjects(kit), *added)
    return ModuleSpec(**made)
