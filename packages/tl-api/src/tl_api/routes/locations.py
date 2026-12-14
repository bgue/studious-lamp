"""``GET /records/{record_id}/locations``: where a record sits (ADR-0033 decision 11, P2-MOD2 S7).

The route is thin: ``read_locations`` is the one function that holds the order of checks, so the
embedded TUI client and the web mirror call it and never repeat the order. The answer comes from
``tl_mod_models.locations.locations_for``, the same function the MCP tool ``get_locations`` calls.

The order is the security design (``read_locations``):

1. The record, as the request viewer reads it. A hidden record and a missing id both raise
   ``RecordNotFoundError`` with one text, and nothing else is read first, so a reader who lacks the
   access word cannot tell a hidden record from a missing one.
2. The module word ``models.view`` on the project of the record's own scope (the question
   ``tl_mod_models.routes._view_reader`` asks). A scope that is not a project scope is refused the
   same way (fail closed). A refusal is the API's 403 ``forbidden``; nothing is read.
3. ``locations_for`` as the request viewer. A person's actor text goes in as ``person`` (the pane
   is asked for them); an agent is no one and passes ``None``.
4. The answer as pydantic bodies. No body has a total, a count or a ``has_more``.

Nothing is written. An agent reads exactly as a person holding the word would (``locations.read`` is
an agent action).

``GET /projects/{project}/locations/records`` is the reverse read (P2-MOD3 S4, ADR-0033 decision 9):
which records the reader can read say they sit at a model fragment. ``read_referrers`` holds its
order: the guard ``locations.read`` (the dependency), the word ``models.view`` on the project (403),
the cursor key (503 ``locator_unavailable``, nothing about the data), then
``tl_mod_models.referrers.referrers``. As ADR-0033 decision 1 says: a fragment the grammar
refuses is 422 ``fragment_malformed`` (``FragmentMalformed``, from the string alone); every other
refusal (not a model fragment, a hidden model, a missing one, a model of another project,
navigation off for the reader, an agent) is ONE answer, 404 ``fragment_not_available``, with the
one text of decision 1 (``FragmentNotAvailable`` inside ``read_referrers``, turned into the
response by the route); hidden and missing are byte-equal. "No row" is a 200 with the fixed text.
The cursor key is ``app.state.referrers_cursor_key`` (set by ``tl_web.app.mount``; the web is not
mounted, so there is no key, so 503).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.locators.contract import LocatorConfigError, LocatorUnavailable
from tl_core.locators.fragment import MAX_LENGTH as FRAGMENT_MAX
from tl_core.locators.fragment import REFUSAL_TEXT
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_mod_models.locations import LocationsAnswer, locations_for
from tl_mod_models.names import VIEW
from tl_mod_models.referrers import ReferrersAnswer, referrers

from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx

router = APIRouter(tags=["records"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
Reader = Annotated[str, Depends(guard("locations.read"))]
Who = Annotated[Principal, Depends(current_principal)]

#: The module the access word belongs to, and the word (``schema/settings/access-words.yaml``).
ACCESS_MODULE: Final = "models"
PROJECT_PREFIX: Final = "project:"
#: The longest cursor the route takes: the value of ``tl_mod_models.tools.CURSOR_MAX`` (a test pins
#: the two together; the API does not import the MCP tools).
CURSOR_MAX: Final = 4096
DEFAULT_LIMIT: Final = 20
MAX_LIMIT: Final = 50
#: Seconds a client waits when the locator is set up wrongly (``LocatorConfigError``).
CONFIG_RETRY_AFTER: Final = 30

Kind = Literal["model", "drawing"]


class OpenLinkBody(BaseModel):
    """How a hit opens: ``pane`` (the client builds the call), ``pdf`` (``url`` is the server path
    of the PDF page) or ``none``."""

    kind: Literal["pane", "pdf", "none"]
    url: str | None = None


class LocationHitBody(BaseModel):
    """One place a record sits. ``notice`` is the external notice of an external model."""

    kind: Kind
    fragment: str
    label: str
    confidence: float | None
    matched_on: str
    notice: str | None
    open: OpenLinkBody


class LocationsBody(BaseModel):
    """One page of hits. ``next_cursor`` says only that more exists: no total, no count."""

    hits: list[LocationHitBody]
    next_cursor: str | None
    index_as_of: str | None
    offered: bool


def _body(answer: LocationsAnswer) -> LocationsBody:
    return LocationsBody(
        hits=[
            LocationHitBody(
                kind=h.kind,
                fragment=h.fragment,
                label=h.label,
                confidence=h.confidence,
                matched_on=h.matched_on,
                notice=h.notice,
                open=OpenLinkBody(kind=h.open.kind, url=h.open.url),
            )
            for h in answer.hits
        ],
        next_cursor=answer.next_cursor,
        index_as_of=answer.index_as_of,
        offered=answer.offered,
    )


class ReferrerRowBody(BaseModel):
    """One record that says it sits at the place; the texts are cleaned one-line texts and
    ``link`` is the server path of the record page."""

    record_id: str
    type: str
    number: str
    title: str
    location_text: str
    link: str


class ReferrersBody(BaseModel):
    """One page of the reverse read. ``message`` is one of the fixed texts of
    ``tl_mod_models.referrers`` or ``None``; no total, no count."""

    rows: list[ReferrerRowBody]
    next_cursor: str | None
    message: str | None


class FragmentNotAvailable(Exception):  # noqa: N818 -- the name is the contract (404 code)
    """The one refusal of the reverse read (``read_referrers``): the route answers 404
    ``fragment_not_available``; a client raises it for that answer."""

    def __init__(self) -> None:
        super().__init__(REFUSAL_TEXT)


class FragmentMalformed(FragmentNotAvailable):
    """The grammar refused the fragment (decided from the string alone): 422 ``fragment_malformed``.
    A ``FragmentNotAvailable`` too, so a caller that shows one text for both catches the base."""


#: The bodies of the two refusals: the code and the one text of decision 1, nothing else
#: (ADR-0033 decision 1: 422 for a syntax failure, 404 for everything else).
NOT_AVAILABLE: Final = {"error": "fragment_not_available", "message": REFUSAL_TEXT}
NOT_AVAILABLE_STATUS: Final = 404
MALFORMED: Final = {"error": "fragment_malformed", "message": REFUSAL_TEXT}
MALFORMED_STATUS: Final = 422


def _referrers_body(answer: ReferrersAnswer) -> ReferrersBody:
    return ReferrersBody(
        rows=[
            ReferrerRowBody(
                record_id=r.record_id,
                type=r.type,
                number=r.number,
                title=r.title,
                location_text=r.location_text,
                link=r.link,
            )
            for r in answer.rows
        ],
        next_cursor=answer.next_cursor,
        message=answer.message,
    )


def read_referrers(
    uow: UnitOfWork,
    principal: Principal,
    project: str,
    fragment: str,
    cursor: str | None,
    key: bytes | None,
) -> ReferrersBody:
    """The records ``principal`` may read that sit at ``fragment`` in ``project``: the one place the
    order of checks lives (the guard ``locations.read`` is the route's dependency, before this).

    Raises ``ForbiddenError`` (no ``models.view`` on the project), ``LocatorUnavailable`` (no
    cursor key: the web is not mounted; nothing about the data is read first), ``BadCursor`` and
    ``FragmentMalformed`` (the grammar refused the string) and ``FragmentNotAvailable`` (every
    other refusal: not a model fragment, navigation off, hidden, missing, wrong project).
    """
    scope = f"{PROJECT_PREFIX}{project}"
    require_word(  # 2: the word, before anything is read
        uow.conn(),
        holder_for_principal(principal),
        scope=scope,
        module=ACCESS_MODULE,
        word=normalise_word(VIEW),
        what=VIEW,
    )
    if not key:  # 3: no key, no cursor can be made or opened; the same answer for every request
        raise LocatorUnavailable(CONFIG_RETRY_AFTER)
    person = principal.actor if principal.kind == "person" else None  # an agent is no one: D6
    answer = referrers(
        uow, confidentiality.current_viewer(), project, person, fragment, cursor=cursor, key=key
    )
    if answer.malformed:
        raise FragmentMalformed
    if answer.refused:
        raise FragmentNotAvailable
    return _referrers_body(answer)  # 4


def read_locations(
    uow: UnitOfWork,
    principal: Principal,
    record_id: str,
    kinds: Sequence[Kind],
    limit: int,
    cursor: str | None,
) -> LocationsBody:
    """Where ``record_id`` sits for ``principal``: the one place the order of checks lives.

    Raises ``RecordNotFoundError`` (hidden or missing), ``ForbiddenError`` (no ``models.view`` on
    the record's project), ``BadCursor`` and ``LocatorUnavailable`` (a locator set up wrongly
    is one too, with a wait of ``CONFIG_RETRY_AFTER`` seconds).
    """
    found = queries.get_record_by_id(uow, record_id)  # 1: nothing is read before this
    if found is None:
        raise RecordNotFoundError(f"no record {record_id!r}")
    scope = str(found["scope"])
    word = normalise_word(VIEW)
    if not scope.startswith(PROJECT_PREFIX):  # 2: only a project scope has a word to ask
        raise ForbiddenError(f"{VIEW} needs the {word} access word for {ACCESS_MODULE} on {scope}")
    require_word(
        uow.conn(),
        holder_for_principal(principal),
        scope=scope,
        module=ACCESS_MODULE,
        word=word,
        what=VIEW,
    )
    person = principal.actor if principal.kind == "person" else None  # 3: an agent is no one
    try:
        answer = locations_for(
            uow, confidentiality.current_viewer(), person, record_id, kinds, limit, cursor
        )
    except LocatorConfigError:
        raise LocatorUnavailable(CONFIG_RETRY_AFTER) from None
    return _body(answer)  # 4


@router.get(
    "/records/{record_id}/locations",
    operation_id="get_record_locations",
    response_model=LocationsBody,
)
def get_record_locations(
    ctx: Ctx,
    actor: Reader,
    principal: Who,
    record_id: str,
    kinds: Annotated[list[Kind] | None, Query(max_length=2)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(max_length=CURSOR_MAX)] = None,
) -> LocationsBody:
    """The places of a record: drawing regions and model places the reader may read, each with the
    link that opens it. 404 when the record is unknown or the reader may not read it (checked
    first); 403 when the reader lacks the ``models.view`` word; 400 ``bad_cursor``; 503
    ``locator_unavailable`` with ``Retry-After``. No total, no count."""
    with ctx.backend(True) as uow:
        return read_locations(uow, principal, record_id, kinds or (), limit, cursor)


@router.get(
    "/projects/{project}/locations/records",
    operation_id="get_referrers",
    response_model=ReferrersBody,
    responses={
        404: {"description": "Not available: the fixed text of decision 1, nothing more."},
        422: {"description": "`fragment_malformed`: the grammar refused the fragment (same text)."},
    },
)
def get_referrers(
    request: Request,
    ctx: Ctx,
    actor: Reader,
    principal: Who,
    project: str,
    fragment: Annotated[
        str, Query(max_length=FRAGMENT_MAX, description="A model fragment with `s` or `e`.")
    ],
    cursor: Annotated[str | None, Query(max_length=CURSOR_MAX)] = None,
) -> ReferrersBody | JSONResponse:
    """The records the reader can read that say they sit at a model fragment, 50 at a time (no
    total). 422 ``fragment_malformed`` when the grammar refuses the fragment; 404
    ``fragment_not_available`` for every other refusal (not a model fragment, a hidden or missing
    model, navigation off for the reader and an agent: one answer, equal for hidden and missing).
    403 without the ``models.view`` word; 400 ``bad_cursor``; 503 ``locator_unavailable`` when no
    cursor key is set (the web is not mounted)."""
    key = getattr(request.app.state, "referrers_cursor_key", None)
    with ctx.backend(True) as uow:
        try:
            return read_referrers(uow, principal, project, fragment, cursor, key)
        except FragmentMalformed:
            return JSONResponse(MALFORMED, status_code=MALFORMED_STATUS)
        except FragmentNotAvailable:
            return JSONResponse(NOT_AVAILABLE, status_code=NOT_AVAILABLE_STATUS)
