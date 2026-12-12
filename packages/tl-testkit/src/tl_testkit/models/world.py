"""A ledger and the people for the Models module tests.

``World`` is a ledger with the people and the way a command reaches a handler through the door:
the access word first (``require_command_access``), then the handler as that person's viewer, one
unit of work each. A restricted document is made with the documents module's own command.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.password import prepare_password
from tl_core.modules import load_modules, use_modules
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import CommandResult
from tl_mod_documents.handlers.documents import RegisterDocument, handle_register_document
from tl_mod_models.module import COMMANDS

SCOPE = "project:P123"
OTHER_SCOPE = "project:P999"
PASSWORD = "correct horse battery"
FIXTURES = Path(__file__).resolve().parents[5] / "schema" / "fixtures"
SPEC = {c.model.__name__: c for c in COMMANDS}
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
ELSEWHERE = "https://files.example.com/plant/unit-1-v2.ifc"


class World:
    def __init__(self, db: DbTarget) -> None:
        self.db = db
        self.person("ada", ("admin",))
        self.person("uma", ("user",))
        self.person("dora", ("user", "document_controller"))
        self.person("rob", ("user",), grant="superuser")  # the controller word, no clearance
        self.agent("bot")
        self.open_doc = self.document("DOC-0001")
        self.secret_doc = self.document("DOC-0002", restricted=True)

    # --- people and data -------------------------------------------------------------------

    def person(self, name: str, roles: tuple[str, ...], grant: str | None = None) -> None:
        with open_uow(self.db) as uow:
            view = accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind="person",
                roles=list(roles),
                password=prepare_password(PASSWORD, username=name),
                by="svc:test",
            )
        if grant is not None:
            with open_uow(self.db) as uow:
                grant_module_role(
                    uow,
                    GrantModuleRole(
                        actor="user:ada",
                        source="test",
                        account_id=view.account_id,
                        project=SCOPE,
                        module="models",
                        role=grant,
                        reason="test",
                    ),
                )

    def agent(self, name: str) -> None:
        with open_uow(self.db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind="agent",
                roles=["user"],
                password=None,
                by="svc:test",
            )

    def document(self, number: str, restricted: bool = False) -> str:
        """The id of a document of the documents module (restricted: the lowest viewer cannot
        read it)."""
        with (
            use_provider(DirectorySchemaProvider(FIXTURES)),
            cf.system_view(),
            open_uow(self.db) as uow,
        ):
            made = handle_register_document(
                uow,
                RegisterDocument(
                    actor="user:dora",
                    source="test",
                    scope=SCOPE,
                    number=number,
                    title=f"Document {number}",
                    confidentiality="restricted" if restricted else None,
                ),
            )
        return str(made.stream_id)

    # --- commands --------------------------------------------------------------------------

    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> CommandResult:
        """Run command ``name`` as ``who``: access word, then the handler as that viewer."""
        spec = SPEC[name]
        cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
        with open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                return spec.handler(uow, cmd)

    def register(self, who: str = "dora", title: str = "Unit 1", **more: Any) -> str:
        fields: dict[str, Any] = {"title": title, **more}
        if "storage" not in fields:
            fields.update(storage="external", locator=LOCATOR)
        return str(self.call(who, "RegisterModel", **fields).stream_id)

    def stored(self, who: str = "dora", doc: str | None = None, title: str = "Stored") -> str:
        return self.register(who, title, storage="stored", document_id=doc or self.open_doc)

    # --- reads -----------------------------------------------------------------------------

    def scalar(self, sql: str, **params: Any) -> Any:
        with open_uow(self.db, readonly=True) as uow:
            return uow.conn().execute(text(sql), params).scalar_one()

    def rows(self, sql: str, **params: Any) -> list[dict[str, Any]]:
        with open_uow(self.db, readonly=True) as uow:
            return [dict(r) for r in uow.conn().execute(text(sql), params).mappings()]

    def revision_of(self, model_id: str) -> str:
        """The id of the first revision of an external model."""
        return str(
            self.scalar(
                "SELECT id FROM cur_models_model_revision WHERE model_id = :m ORDER BY seq",
                m=model_id,
            )
        )

    def count(self, table: str = "events") -> int:
        return int(self.scalar(f"SELECT count(*) FROM {table}"))


def restricted_model(
    world: World, title: str = "Restricted stored", number: str = "DOC-RESTRICTED"
) -> tuple[str, str]:
    """A stored model on a restricted document: ``(model id, document id)``.

    The model is hidden with its document (a user and an agent cannot read it; a controller can).
    There is no restricted external model: an external one is always internal (ADR-0033).
    """
    document_id = world.document(number, restricted=True)
    return world.stored("dora", document_id, title), document_id


def viewpoint_body(**more: Any) -> dict[str, Any]:
    """A small valid viewpoint (a perspective camera and one selected GlobalId)."""
    vec = {"x": 0.0, "y": 0.0, "z": 1.0}
    body: dict[str, Any] = {
        "perspective_camera": {
            "camera_view_point": {"x": 10.0, "y": 5.0, "z": 3.0},
            "camera_direction": {"x": -1.0, "y": 0.0, "z": 0.0},
            "camera_up_vector": vec,
            "field_of_view": 60.0,
        },
        "components": {"selection": ["2O2Fr$t4X7Zf8NOew3FLOH"]},
    }
    body.update(more)
    return body


def write_viewpoint(world: World, who: str, model_id: str, **more: Any) -> CommandResult:
    """``service.record_viewpoint`` as ``who`` reads (no command: the later piece is its caller)."""
    from tl_core.services.commands import Command
    from tl_mod_models.service import ViewpointDraft, record_viewpoint

    body = more.pop("viewpoint", viewpoint_body())
    draft = ViewpointDraft.model_validate(
        {"model_id": model_id, "title": "North face", "viewpoint": body, **more}
    )
    ctx = Command(actor=f"user:{who}", source="test", scope=SCOPE)
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), ctx.actor)):
            return record_viewpoint(uow, ctx, draft)


@contextmanager
def without_xref_guard() -> Iterator[None]:
    """Every installed module but Models: a ``SetPsetValues`` inside runs with no ``xref`` guard.

    This is how a reader test gets the state the guard would refuse (a model that is gone, a
    record that outranks no document, a stored fragment that disagrees with its columns): the
    deployment that wrote it had no Models module yet, the core-only reading S1 pinned. It is the
    same public command and the same ledger write; nothing in the guard is patched or skipped.
    """
    with use_modules([spec for spec in load_modules() if spec.name != "models"]):
        yield
