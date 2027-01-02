"""The ledger and the people the conformance suite of a kit module runs commands with.

``lead`` holds ``superuser`` in every module (so every word but ``admin``), ``worker`` is a plain
user, ``reader`` holds only ``viewer`` in the module under test and ``ada`` is the administrator.
None of the first three reads restricted records. ``CLEARED`` is a document controller, who does;
where a case names that person as the actor of a command, they also hold ``superuser`` in the
module under test. Commands run as the API dispatcher runs them:
the access word, the intent, the handler as the person's viewer, one unit of work each.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.password import prepare_password
from tl_core.auth.queries import find_account
from tl_core.intent import check_intent, intent_scope
from tl_core.modules import (
    ConfidentialSource,
    ModuleCommand,
    confidential_sources,
    load_modules,
    module_commands,
)
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.util import new_ulid

SCOPE = "project:P123"
OTHER_SCOPE = "project:P999"
LEAD, WORKER, READER = "lead", "worker", "reader"
CLEARED = "dora"
_PASSWORD = "correct horse battery"
#: The suite's own class table, for a record type that no source classes (``KitWorld._stand_in``).
_STAND_IN, _WITHHELD = "kit_suite_classes", "kit_suite_withheld"


class KitWorld:
    scope = SCOPE

    def __init__(self, db: DbTarget, module: str) -> None:
        self.db = db
        self.module = module
        self._hidden: str | None = None
        self._stood: set[str] = set()  # record types a stand-in source classes
        self._listed: set[str] = set()  # the records it classes
        self._sources = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]

    def close(self) -> None:
        """Take the stand-in sources away again."""
        cf.confidential_sources = self._sources  # pyright: ignore[reportPrivateImportUsage]

    @contextmanager
    def in_scope(self, scope: str) -> Generator[None]:
        """``call`` and ``record`` given no scope make their records in ``scope``."""
        before, self.scope = self.scope, scope
        try:
            yield
        finally:
            self.scope = before

    # --- people -------------------------------------------------------------------------------

    def people(self, *, cleared: bool = False) -> None:
        self._person("ada", ("admin",))
        self._person(LEAD, ("user",))
        self._person(WORKER, ("user",))
        self._person(READER, ("user",))
        self._person(CLEARED, ("user", "document_controller"))
        for spec in load_modules():
            self._grant(LEAD, spec.name, "superuser")
        self._grant(READER, self.module, "viewer")
        if cleared:
            self._grant(CLEARED, self.module, "superuser")

    def _person(self, name: str, roles: tuple[str, ...]) -> None:
        with open_uow(self.db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind="person",
                roles=list(roles),
                password=prepare_password(_PASSWORD, username=name),
                by="svc:test",
            )

    def _grant(self, name: str, module: str, role: str) -> None:
        for project in (SCOPE, OTHER_SCOPE):
            with open_uow(self.db) as uow:
                account = find_account(uow.conn(), username=name)
                assert account is not None
                grant_module_role(
                    uow,
                    GrantModuleRole(
                        actor="user:ada",
                        source="test",
                        account_id=account.account_id,
                        project=project,
                        module=module,
                        role=role,
                        reason="test",
                    ),
                )

    # --- commands -------------------------------------------------------------------------------

    def command_row(self, name: str) -> ModuleCommand:
        for row in module_commands():
            if row.model.__name__ == name:
                return row
        raise AssertionError(f"{name} is in no module's command table")

    def call(
        self, name: str, /, *, who: str = LEAD, scope: str | None = None, **fields: Any
    ) -> CommandResult:
        """Run command ``name`` as ``who`` the way the dispatcher does."""
        row = self.command_row(name)
        cmd: Command = row.model(
            actor=f"user:{who}", source="test", scope=scope or self.scope, **fields
        )
        with open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return row.handler(uow, cmd)

    # --- records ----------------------------------------------------------------------------

    def record(self, record_type: str, scope: str | None = None) -> str:
        """An envelope-only record of another module's type: its id."""
        key = f"X-{new_ulid()[-12:]}"
        cmd = Command(actor=f"user:{LEAD}", source="test", scope=scope or self.scope)
        with open_uow(self.db) as uow:
            return create_module_record(
                uow, cmd, record_type=record_type, title=key, key=key
            ).stream_id

    def hidden_record(self) -> str:
        """The id of a restricted correspondence item, made once."""
        from tl_mod_correspondence.handlers.create import create_item
        from tl_mod_correspondence.handlers.models import Recipient
        from tl_mod_correspondence.testing import frozen_today

        if self._hidden is None:
            cmd = Command(actor="user:dora", source="test", scope=SCOPE)
            with cf.system_view(), frozen_today("2026-10-19"), open_uow(self.db) as uow:
                made = create_item(
                    uow,
                    cmd,
                    subject="Secret",
                    direction="in",
                    medium="letter",
                    received_via="manual",
                    to=[Recipient(name="Someone")],
                    body="Body",
                    confidentiality="restricted",
                    received_on="2026-10-19",
                    received=True,
                )
            self._hidden = str(made.stream_id)
        return self._hidden

    def readable(self, record_id: str, who: str = LEAD) -> bool:
        with open_uow(self.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.viewer_for_actor(conn, f"user:{who}")
            return record_id not in cf.hidden_among(conn, [record_id], viewer)

    def hide(self, record_id: str) -> bool:
        """Make the record unreadable through the subject the module's commands stored, by that
        subject's own way: its class column, its root, or the subject it names in turn. A module's
        ``with_record`` column is read, never written; empty fails. A subject of a type nothing
        hides is classed by a source of the suite's own, so the core's chain still decides.
        ``False`` for a record with neither a way nor a subject. The record must end up hidden."""
        chain: list[str] = []
        if not self._hide(record_id, chain):
            return False
        assert not self.readable(record_id), (
            "the subject is hidden and the record is still readable; the chain was "
            + " -> ".join(chain)
        )
        return True

    def _hide(self, record_id: str, chain: list[str]) -> bool:
        found = str(self.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=record_id))
        repeated = any(step.endswith(f" {record_id}") for step in chain)
        chain.append(f"{found} {record_id}")
        assert not repeated, "the chain of subjects repeats: " + " -> ".join(chain)
        # a record with a subject is read by its subject's class: its own source is not asked
        sources = () if self._has_subject(found, record_id) else confidential_sources()
        for source in sources:
            if found in source.record_types:
                self._write(source.table, source.class_column, source.id_column, record_id)
                return True
            for child in source.children:
                if found in child.record_types:
                    root = self.scalar(
                        f"SELECT {child.root_column} FROM {child.table} "
                        f"WHERE {child.id_column} = :i",
                        i=record_id,
                    )
                    return self._hide(str(root), chain)
        for link in cf.subject_links():
            if link.record_type != found:
                continue
            table, id_column, column = link.table, link.id_column, link.column
            subject = self.scalar(
                f"SELECT s.id FROM {table} t JOIN cur_core_record s ON s.id = t.{column} "
                f"WHERE t.{id_column} = :i",
                i=record_id,
            )
            if subject is None:
                assert found not in self._own_types(), (
                    f"nothing fills {table}.{column}: the record is open to everyone"
                )
                return False
            if not self._hide(str(subject), chain):
                self._stand_in(str(subject))
            return True
        return False

    def _has_subject(self, record_type: str, record_id: str) -> bool:
        return any(
            self.scalar(
                f"SELECT {link.column} FROM {link.table} WHERE {link.id_column} = :i", i=record_id
            )
            is not None
            for link in cf.subject_links()
            if link.record_type == record_type
        )

    def _own_types(self) -> set[str]:
        return {t for s in load_modules() if s.name == self.module for t in s.record_types}

    def _stand_in(self, record_id: str) -> None:
        """Class a record whose type no source classes: a view that says ``internal`` of every
        record but the ones listed here, and a source over it for the type."""
        if record_id in self._listed:
            return
        found = str(self.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=record_id))
        with open_uow(self.db) as uow:
            conn = uow.conn()
            if not self._stood:
                conn.execute(text(f"CREATE TABLE {_WITHHELD} (id TEXT PRIMARY KEY)"))
                conn.execute(
                    text(
                        f"CREATE VIEW {_STAND_IN} AS SELECT r.id AS id, CASE WHEN w.id IS NULL "
                        "THEN 'internal' ELSE 'restricted' END AS class "
                        f"FROM cur_core_record r LEFT JOIN {_WITHHELD} w ON w.id = r.id"
                    )
                )
            conn.execute(text(f"INSERT INTO {_WITHHELD} (id) VALUES (:i)"), {"i": record_id})
        self._stood.add(found)
        self._listed.add(record_id)
        stood = ConfidentialSource(frozenset(self._stood), _STAND_IN, "id", "class")
        real = self._sources
        cf.confidential_sources = lambda: (*real(), stood)  # pyright: ignore[reportPrivateImportUsage]

    def _write(self, table: str, column: str, id_column: str, record_id: str) -> None:
        with open_uow(self.db) as uow:
            uow.conn().execute(
                text(f"UPDATE {table} SET {column} = 'restricted' WHERE {id_column} = :i"),
                {"i": record_id},
            )

    # --- reads ------------------------------------------------------------------------------

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with open_uow(self.db, readonly=True) as uow:
            return [dict(r) for r in uow.conn().execute(text(sql), params).mappings()]

    def scalar(self, sql: str, **params: Any) -> Any:
        found = self.rows(sql, **params)
        return next(iter(found[0].values())) if found else None

    def version(self, record_id: str) -> int:
        return int(self.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=record_id))

    def event_count(self) -> int:
        return int(self.scalar("SELECT count(*) FROM events"))
