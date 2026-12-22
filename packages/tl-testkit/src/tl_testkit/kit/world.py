"""The ledger and the people the conformance suite of a kit module runs commands with.

``lead`` holds ``superuser`` in every module (so every word but ``admin``), ``worker`` is a plain
user, ``reader`` holds only ``viewer`` in the module under test and ``ada`` is the administrator.
None of the first three reads restricted records. Commands run as the API dispatcher runs them:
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
from tl_core.modules import ModuleCommand, confidential_sources, load_modules, module_commands
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.util import new_ulid

SCOPE = "project:P123"
OTHER_SCOPE = "project:P999"
LEAD, WORKER, READER = "lead", "worker", "reader"
_PASSWORD = "correct horse battery"


class KitWorld:
    scope = SCOPE

    def __init__(self, db: DbTarget, module: str) -> None:
        self.db = db
        self.module = module
        self._hidden: str | None = None

    @contextmanager
    def in_scope(self, scope: str) -> Generator[None]:
        """``call`` and ``record`` given no scope make their records in ``scope``."""
        before, self.scope = self.scope, scope
        try:
            yield
        finally:
            self.scope = before

    # --- people -------------------------------------------------------------------------------

    def people(self) -> None:
        self._person("ada", ("admin",))
        self._person(LEAD, ("user",))
        self._person(WORKER, ("user",))
        self._person(READER, ("user",))
        self._person("dora", ("user", "document_controller"))
        for spec in load_modules():
            self._grant(LEAD, spec.name, "superuser")
        self._grant(READER, self.module, "viewer")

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
        key = f"X-{new_ulid()}"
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
        """Make the record unreadable by the way its module (or the core list) says it can be.
        ``False`` for a type nothing hides. The column is written directly, not by an event."""
        found = self.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=record_id)
        for source in confidential_sources():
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
                    return self.hide(str(root))
        for record_type, table, id_column, column in cf.SUBJECT_LINKS:
            if record_type == found:
                self._write(table, column, id_column, record_id, self.hidden_record())
                return True
        return False

    def _write(
        self, table: str, column: str, id_column: str, record_id: str, value: str = "restricted"
    ) -> None:
        with open_uow(self.db) as uow:
            uow.conn().execute(
                text(f"UPDATE {table} SET {column} = :v WHERE {id_column} = :i"),
                {"v": value, "i": record_id},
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
