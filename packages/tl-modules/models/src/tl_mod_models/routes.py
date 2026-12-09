"""Read routes of the Models module (P2-VP2-T10): the list of a project's models and one model
with its revisions and scopes.

Thin: one call into ``tl_mod_models.views`` per route, through the request's viewer (the API sets
it from the principal; the views default to the lowest clearance, so a route passes it explicitly).
Every route first checks the access word ``models.view`` through ``guard`` and ``require_word``,
before any lookup. A hidden model answers the same 404 as a missing one, and no list carries a
total, a count or a next-page link: the caller reads the id of the last row as ``after``.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.services.errors import RecordNotFoundError

from tl_mod_models import views
from tl_mod_models.names import VIEW

router = APIRouter(tags=["models"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]

#: The access word every Models read checks (``schema/settings/access-words.yaml``).
VIEW_WORD: Final = VIEW
#: The module the role resolver is asked about for the word.
ACCESS_MODULE: Final = "models"
#: The most rows one list page returns (the view clamps to the same ceiling).
LIST_LIMIT: Final = 200


def _view_reader(
    project: Annotated[str, Query(max_length=120, description="The project key.")],
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(VIEW_WORD))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """Authentication and the agent rules (``guard``), then the access word, before any read. A
    refusal is the API's 403 ``forbidden``."""
    with ctx.backend(True) as uow:
        require_word(
            uow.conn(),
            holder_for_principal(principal),
            scope=f"project:{project}",
            module=ACCESS_MODULE,
            word=normalise_word(VIEW_WORD),
            what=VIEW_WORD,
        )
    return actor


Reader = Annotated[str, Depends(_view_reader)]


class ModelBody(BaseModel):
    """A model as its viewer reads it; ``notice`` is the one external notice, or null."""

    id: str
    title: str
    storage: str
    document_id: str | None
    lifecycle: str
    registered_by: str
    registered_at: str
    revisions: int
    scopes: int
    retired_by: str | None
    retire_reason: str | None
    locator: str | None
    notice: str | None


class RevisionBody(BaseModel):
    """An address of an external model."""

    id: str
    model_id: str
    seq: int
    locator: str
    note: str | None
    recorded_by: str
    notice: str


class ScopeBody(BaseModel):
    """A scope of a model as its viewer reads it."""

    id: str
    model_id: str
    title: str
    storage: str
    document_id: str | None
    locator: str | None
    link_id: str | None
    lifecycle: str
    added_by: str
    retire_reason: str | None
    notice: str | None


class ModelDetail(BaseModel):
    """One model with its revisions and its scopes, as the viewer may read them."""

    model: ModelBody
    revisions: list[RevisionBody]
    scopes: list[ScopeBody]


def _model_body(row: views.ModelRow) -> ModelBody:
    return ModelBody(
        id=row.id,
        title=row.title,
        storage=row.storage,
        document_id=row.document_id,
        lifecycle=row.lifecycle,
        registered_by=row.registered_by,
        registered_at=row.registered_at,
        revisions=row.revisions,
        scopes=row.scopes,
        retired_by=row.retired_by,
        retire_reason=row.retire_reason,
        locator=row.locator,
        notice=row.notice,
    )


@router.get("/models", operation_id="models_list")
def list_models(
    ctx: Ctx,
    actor: Reader,
    project: Annotated[str, Query(max_length=120, description="The project key.")],
    status: Annotated[
        Literal["active", "retired"] | None, Query(description="The lifecycle.")
    ] = None,
    storage: Annotated[
        Literal["stored", "external"] | None, Query(description="Where the model lives.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=LIST_LIMIT, description="At most this many rows.")] = 50,
    after: Annotated[
        str | None, Query(max_length=64, description="The id of the last row of the last page.")
    ] = None,
) -> list[ModelBody]:
    """A project's models the viewer may read, oldest first, one page. A hidden ``after`` gives
    the same empty page as an unknown one."""
    viewer = confidentiality.current_viewer()
    with ctx.backend(True) as uow:
        rows = views.list_models(
            uow.conn(),
            f"project:{project}",
            viewer=viewer,
            status=status,
            storage=storage,
            limit=limit,
            after=after,
        )
    return [_model_body(row) for row in rows]


@router.get("/models/{model_id}", operation_id="models_get")
def get_model(
    ctx: Ctx,
    actor: Reader,
    project: Annotated[str, Query(max_length=120, description="The project key.")],
    model_id: str,
) -> ModelDetail:
    """One model with its revisions and scopes. 404 `record_not_found` when it is unknown,
    hidden, of another project or malformed (one answer for all four; the id is not echoed)."""
    scope = f"project:{project}"
    viewer = confidentiality.current_viewer()
    with ctx.backend(True) as uow:
        conn = uow.conn()
        row = views.get_model(conn, scope, model_id, viewer=viewer)
        if row is None:
            raise RecordNotFoundError("no such model")
        revisions = views.revisions_of(conn, scope, model_id, viewer=viewer)
        scopes = views.list_scopes(conn, scope, model_id=model_id, viewer=viewer)
    return ModelDetail(
        model=_model_body(row),
        revisions=[
            RevisionBody(
                id=rev.id,
                model_id=rev.model_id,
                seq=rev.seq,
                locator=rev.locator,
                note=rev.note,
                recorded_by=rev.recorded_by,
                notice=rev.notice,
            )
            for rev in revisions
        ],
        scopes=[
            ScopeBody(
                id=sc.id,
                model_id=sc.model_id,
                title=sc.title,
                storage=sc.storage,
                document_id=sc.document_id,
                locator=sc.locator,
                link_id=sc.link_id,
                lifecycle=sc.lifecycle,
                added_by=sc.added_by,
                retire_reason=sc.retire_reason,
                notice=sc.notice,
            )
            for sc in scopes
        ],
    )
