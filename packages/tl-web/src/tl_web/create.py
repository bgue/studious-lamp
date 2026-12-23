"""The create routes: a form for a command that makes a record, and the command itself.

``POST /web/p/{project}/new/{command}/form`` answers the questions of a create form (htmx into
``#log-panel``) and ``POST /web/p/{project}/new/{command}`` runs the command (ADR-0033 decision 8).
The form is a row of the terminal's ``CREATE_UI`` (``tl_tui.create_ui``, one row per
``(command, variant)``) or of a register's declaration (``kit_ui.find_create``, whose ``record``
fields are picked from ``register_options``); the command's model is the one source of field
rules, the forms engine is
not used. Both routes are POST, both carry ``csrf.verify``, and both take the person from the
web's session cookie only (an agent token behind the cookie is the existing 401).

The order of refusals, each before any write:

a. CSRF: 403 ``csrf_refused`` (the router dependency, before anything below);
b. a command that has no row (``CREATE_UI``, any variant, or a register's), a ``variant`` that
   is not a row of
   it, a command no module declares, or a project id that is not one: the one 404 page;
c. a person who holds no ``row.view_word`` on the project: the same 404 page, byte for byte (a
   project that is hidden from you is a missing one);
d. a field problem (required, choice, date shape, a ``record`` that is not among the options this
   reader gets): the status line ``! <text>``, 422;
e. everything else is ``tl_api.commands.run_command``'s (the command's own access word, validation,
   version, guards), shown by ``WebRoute`` as the status line ``! <the API's text>``.

The requester is the actor of the command, never a field: a posted ``requester`` or any other name
that is not a field of the row is ignored.

A retried submit writes once (P2-VP2 S9, ADR-0033 decision 7a(a)): every form carries a hidden
``idempotency_key`` minted when it is rendered (one per render), and the ``Idempotency-Key`` header,
when present, wins; the key goes on the built command and ``run_command`` does the check and the
replay in the command's own unit of work.

A row with a ``photo`` field also reads ``upload_ids`` (the ids the uploader was answered, at most
10, each an id) and ``captured_at`` (optional, ISO-8601 with an offset, used only for the late
window and not stored). The photos are attached in the same unit of work as the command
(``tl_core.files.photo_attach``): ``upload_missing`` (422) and ``too_late`` (409) refuse the whole
create, answer a fixed text and the header ``X-Refusal-Reason``, and write nothing. A replay
answers the first result and does not look at the uploads (the first delivery released them).
"""

from __future__ import annotations

import re
import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_api.errors import ApiError
from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.confidentiality import viewer_for
from tl_core.files.photo_attach import PhotoHooks, UploadMissing, free_uploads, photo_hooks
from tl_core.files.photo_window import TooLate
from tl_mod_models.create_from_fragment import CreateFromFragment, ViewpointInput
from tl_mod_models.prefill import prefill_for_fragment

from tl_web import csrf, present
from tl_web.actions import field_views, find_base, picks
from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

if TYPE_CHECKING:  # the annotations only: the command model is the row's own
    from tl_core.services.commands import Command

router = web_router()

PATH = "/p/{project}/new/{command}"
DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: A record type of a ``record`` field -> the read that lists the records of it. A type with no
#: read offers no options (a reader can pick nothing, so every value is refused).
OPTION_READS = {"awp.IWP": "list_iwps", "awp.CWP": "list_cwps"}
#: A photo field takes at most this many uploads (the slot of every record type holds ten).
MAX_UPLOADS = 10
UPLOAD_ID = re.compile(r"[0-9A-Za-z]{26}")
#: The two whole refusals of the photos: reason -> status. The texts are the core's constants.
REFUSAL_STATUS = {"upload_missing": 422, "too_late": 409}
UNAVAILABLE = "file storage is not configured on this server"
#: The posted fields that carry a fragment's place to the submit (set only with a ``fragment``).
FRAGMENT_FIELDS = ("fragment", "viewpoint", "snapshot_upload_id")
#: What ``build`` leaves out of a target's arguments: the server's own names (ADR-0033 decision 3).
TARGET_EXCLUDE: set[str] = set(
    {
        "actor",
        "scope",
        "source",
        "intent",
        "psets",
        "correlation_id",
        "causation_id",
        "idempotency_key",
    }
)


def _register_row(command: str, variant: str) -> present.CreateUi | None:
    """The row a register's declaration gives ``(command, variant)``, or ``None``."""
    try:
        register = register_routes.register_of(register_routes.command_slug(command))
    except ApiError:  # not a command of a register
        return None
    rows = present.kit_ui.create_rows(register)
    return next((r for r in rows if (r.command, r.variant) == (command, variant)), None)


def _row(command: str, variant: str, project: str) -> present.CreateUi | None:
    """The row for ``(command, variant)``, or ``None`` for everything the one 404 page covers: no
    such row, no such command, an id that is not a project."""
    row = present.CREATE_UI.get((command, variant)) or _register_row(command, variant)
    if row is None or command_spec(command) is None or not PROJECT_ID.fullmatch(project):
        return None
    return row


def _hidden(request: Request, row: present.CreateUi, project: str) -> bool:
    """True when this person holds no ``row.view_word`` on the project: it is hidden from them."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    if _declared(row):  # a register's word may be ``user``: the register names its module
        module = register_routes.register_of(register_routes.command_slug(row.command)).kit.name
    else:
        module = row.view_word.split(".", 1)[0]
    with request.app.state.ctx.backend(True) as uow:
        try:
            require_word(
                uow.conn(),
                holder_for_principal(principal),
                scope=f"project:{project}",
                module=module,
                word=normalise_word(row.view_word),
                what=row.view_word,
            )
        except ForbiddenError:
            return True
    return False


def _gate(
    request: Request, project: str, command: str, values: dict[str, str]
) -> tuple[Response | None, present.CreateUi | None]:
    """``(refusal, row)``: the 404 page of (b) or (c), or ``None`` and the row to go on with."""
    row = _row(command, values.get("variant", ""), project)
    if row is None or _hidden(request, row, project):
        return not_found_page(request), None
    return None, row


def _declared(row: present.CreateUi) -> bool:
    """True for a row made from a register's declaration."""
    return present.CREATE_UI.get((row.command, row.variant)) is not row


def _options(
    request: Request, project: str, row: present.CreateUi, values: dict[str, str]
) -> dict[str, list[tuple[str, str, str]]]:
    """For each ``record`` field, the ``(value, label, record id)`` this reader may pick.

    The value is the record's key (its number); it is the type and the key when two of the field's
    types hold the same key. The records are read through ``WebReadClient`` (the viewer's own
    reads), so a hidden record is not among them. A reader refused the list picks nothing.
    A register's row picks from ``register_options``: there the value is the record's id.
    """
    if _declared(row):
        picked = picks(request, project, row.command, row.fields, values)
        return {n: [(i, label, i) for i, label in rows] for n, rows in picked.items()}
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    found: dict[str, list[tuple[str, str, str]]] = {}
    for field in row.fields:
        if field.kind != "record":
            continue
        records: list[tuple[str, str, str, str]] = []  # (type, key, title, id)
        for record_type in field.record_types:
            read = OPTION_READS.get(record_type)
            if read is None:
                continue
            try:
                listed = getattr(client, read)(project)
            except ForbiddenError:
                continue
            records += [(record_type, r.number, r.title, r.id) for r in listed]
        keys = [key for _, key, _, _ in records]
        found[field.name] = [
            (
                f"{record_type}:{key}" if keys.count(key) > 1 else key,
                f"{key} · {title}",
                record_id,
            )
            for record_type, key, title, record_id in records
        ]
    return found


def _answers(
    row: present.CreateUi, values: dict[str, str], options: dict[str, list[tuple[str, str, str]]]
) -> tuple[dict[str, str], str | None]:
    """The answers by field name (a ``record`` answer is the record's id), and the first problem.

    Only the row's own fields are read: any other posted name is ignored. A ``number`` is not
    judged here (the command model's refusal text is the answer); a ``date`` is ISO or refused.
    """
    answers: dict[str, str] = {}
    for field in row.fields:
        if field.kind == "photo":  # not an answer of the command: ``_photos`` reads it
            continue
        value = values.get(field.name, "").strip()
        if field.kind == "choice":
            value = value or field.default
            if value not in field.choices:
                return answers, f"{field.label}: choose {', '.join(field.choices)}"
        elif field.required and not value:
            return answers, f"{field.label} is required"
        elif value and field.kind == "date" and not _iso_date(value):
            return answers, f"{field.label}: write the date as YYYY-MM-DD"
        elif value and field.kind == "record":
            picked = {v: record_id for v, _, record_id in options.get(field.name, ())}
            if value not in picked:  # hidden and never-existing read the same
                return answers, f"{field.label}: choose one of the listed records"
            value = picked[value]
        answers[field.name] = value
    return answers, None


def _iso_date(value: str) -> bool:
    if DATE_SHAPE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _photos(
    row: present.CreateUi, values: dict[str, str], uploads: list[str]
) -> tuple[list[str], datetime | None, str | None]:
    """``(upload ids, captured_at, first problem)`` of a row with a ``photo`` field; a row without
    one reads neither (a posted ``upload_ids`` or ``captured_at`` is ignored there)."""
    fields = [f for f in row.fields if f.kind == "photo"]
    if not fields:
        return [], None, None
    if len(uploads) > MAX_UPLOADS:
        return [], None, f"{fields[0].label}: at most {MAX_UPLOADS} photos"
    if any(UPLOAD_ID.fullmatch(upload_id) is None for upload_id in uploads):
        return [], None, f"{fields[0].label}: add the photos again"
    if fields[0].required and not uploads:
        return [], None, f"{fields[0].label} is required"
    captured: datetime | None = None
    text = values.get("captured_at", "").strip()
    if text:
        try:
            captured = datetime.fromisoformat(text)
        except ValueError:
            captured = None
        if captured is None or captured.tzinfo is None:
            return [], None, "captured_at: write it as ISO-8601 with an offset"
    return uploads, captured, None


def _hooks(
    request: Request,
    command: str,
    project: str,
    principal: Principal,
    upload_ids: list[str],
    captured: datetime | None,
) -> PhotoHooks | None:
    """The hooks that attach the photos in the command's unit of work, or ``None`` for no photos."""
    if not upload_ids:
        return None
    ctx = request.app.state.ctx
    return photo_hooks(
        ctx.files,
        ctx.objects,
        command_name=command,
        actor=principal.actor,
        source="tui",
        project=project,
        upload_ids=upload_ids,
        captured_at=captured,
        viewer=viewer_for(principal),
    )


def _refused(
    request: Request, project: str, refusal: UploadMissing | TooLate, upload_ids: list[str]
) -> Response:
    """The whole-create refusal: ``too_late`` first frees the uploads it names, in a unit of its own
    (the refusal rolled the create's back); ``upload_missing`` frees nothing."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    if isinstance(refusal, TooLate):
        ctx = request.app.state.ctx
        free_uploads(
            ctx.backend, ctx.objects, actor=principal.actor, project=project, upload_ids=upload_ids
        )
    answer = status_fragment(request, str(refusal), REFUSAL_STATUS[refusal.reason])
    answer.headers["X-Refusal-Reason"] = refusal.reason
    return answer


def _prefilled(
    request: Request,
    project: str,
    row: present.CreateUi,
    found: dict[str, list[tuple[str, str, str]]],
    fragment: str,
) -> dict[str, str]:
    """The values a fragment fills the row's fields with (``row.prefill``), by field name.

    A ``link_record_id`` is filled only when the record is one of the options this reader gets
    (matched on its record id) and is then the option's value; a value that would come from a
    hidden row is simply absent. A refused or hidden fragment fills nothing.
    """
    principal: Principal = request.scope[PRINCIPAL_KEY]
    with request.app.state.ctx.backend(True) as uow:
        # the scope string, as ``viewer_open`` passes it to ``resolve_fragment``
        prefill = prefill_for_fragment(uow, viewer_for(principal), f"project:{project}", fragment)
    filled: dict[str, str] = {}
    for name, kind in row.prefill.items():
        if kind == "location_text":
            filled[name] = prefill.location_text
            continue
        picked = [
            value
            for value, _, record_id in found.get(name, ())
            if record_id == prefill.link_record_id
        ]
        if prefill.link_record_id is not None and picked:
            filled[name] = picked[0]
    return filled


def _form(request: Request, project: str, command: str, values: dict[str, str]) -> Response:
    refusal, row = _gate(request, project, command, values)
    if refusal is not None or row is None:
        return refusal or not_found_page(request)
    found = _options(request, project, row, {})
    shown = {name: [(value, label) for value, label, _ in rows] for name, rows in found.items()}
    confirm = find = ""
    if _declared(row):
        find = find_base(project, row.command)
        register = register_routes.register_of(register_routes.command_slug(row.command))
        confirm = next(c.confirm for c in register.creates if c.name == row.command)
    fragment = values.get("fragment", "")
    filled: dict[str, str] = {}
    hidden: list[tuple[str, str]] = []
    if fragment:  # a fragment without one is the bare form; the viewpoint of it is ignored there
        filled = _prefilled(request, project, row, found, fragment)
        hidden = [(name, values[name]) for name in FRAGMENT_FIELDS if values.get(name)]
    return render(
        request,
        "action_form.html",
        label=row.label,
        confirm=confirm or None,
        fields=field_views(row.fields, shown, filled, find=find),
        variant=row.variant,
        hidden=hidden,
        url=f"/web/p/{project}/new/{command}",
        idempotency_key=secrets.token_urlsafe(18),  # one per render: a double submit is one write
        upload_url=f"/web/uploads/p/{project}",
    )


def _fragment_command(
    request: Request, row: present.CreateUi, built: Command, values: dict[str, str]
) -> CreateFromFragment | Response:
    """The ``CreateFromFragment`` that runs ``built`` for the place in the posted fragment; or the
    status line of a viewpoint or a snapshot the server cannot read (nothing is written)."""
    viewpoint: ViewpointInput | None = None
    if values.get("viewpoint"):
        try:
            viewpoint = ViewpointInput.model_validate_json(values["viewpoint"])
        except ValidationError:
            return status_fragment(request, "the view could not be read", 422)
    snapshot = values.get("snapshot_upload_id") or None
    if snapshot is not None and UPLOAD_ID.fullmatch(snapshot) is None:
        return status_fragment(request, "add the snapshot again", 422)
    target_args = built.model_dump(exclude=TARGET_EXCLUDE, mode="json")
    return CreateFromFragment.model_validate(
        {
            # the placeholder envelope (``present.stamp`` puts the real actor and scope on it)
            "actor": "",
            "source": "tui",
            "scope": "company",
            "target_command": row.command,
            "target_args": target_args,
            "fragment": values["fragment"],
            "viewpoint": viewpoint,
            "snapshot_upload_id": snapshot,
        }
    )


def _run(
    request: Request, project: str, command: str, values: dict[str, str], uploads: list[str]
) -> Response:
    refusal, row = _gate(request, project, command, values)
    if refusal is not None or row is None:
        return refusal or not_found_page(request)
    spec = command_spec(command)
    assert spec is not None  # _gate checked it
    answers, problem = _answers(row, values, _options(request, project, row, values))
    if problem is not None:
        return status_fragment(request, problem, 422)
    upload_ids, captured, problem = _photos(row, values, uploads)
    if problem is not None:
        return status_fragment(request, problem, 422)
    ctx = request.app.state.ctx
    if upload_ids and (ctx.files is None or ctx.objects is None):
        return status_fragment(request, UNAVAILABLE, 503)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    built: Command = row.build(
        answers
    )  # a model refusal (``ValidationError``) is shown by ``WebRoute``
    run_spec = spec
    if values.get("fragment"):  # the target runs inside ``CreateFromFragment``, one unit of work
        made = _fragment_command(request, row, built, values)
        if isinstance(made, Response):
            return made
        built = made
        run_spec = command_spec("CreateFromFragment")
        assert run_spec is not None  # the module declares it
    stamped = present.stamp(built, actor=principal.actor, scope=f"project:{project}")
    key = request.headers.get("idempotency-key") or values.get("idempotency_key", "")
    if key:  # the header wins; a bad key is ``run_command``'s refusal (the text names no key)
        stamped = stamped.model_copy(update={"idempotency_key": key})
    hooks = _hooks(request, command, project, principal, upload_ids, captured)
    try:
        run_command(
            ctx,
            run_spec,
            stamped,
            principal=principal,
            path=request.url.path,
            before=None if hooks is None else hooks.before,
            after=None if hooks is None else hooks.after,
        )
    except (UploadMissing, TooLate) as refusal:
        return _refused(request, project, refusal, upload_ids)
    done = status_fragment(request, f"{row.label}: done", error=False)
    done.headers["HX-Refresh"] = "true"  # the rows and the bar follow what the command made
    return done


async def _values(request: Request) -> tuple[dict[str, str], list[str]]:
    """The posted text fields, and the repeated ``upload_ids`` (kept apart: ``items`` keeps one)."""
    form = await request.form()
    values = {k: v for k, v in form.items() if isinstance(v, str)}
    return values, [v for v in form.getlist("upload_ids") if isinstance(v, str)]


@router.post(PATH + "/form", dependencies=[Depends(csrf.verify)])
async def create_form(request: Request, project: str, command: str) -> Response:
    """The questions of a create form for the panel (the submit route asks them again)."""
    values, _ = await _values(request)
    return await run_in_threadpool(_form, request, project, command, values)


@router.post(PATH, dependencies=[Depends(csrf.verify)])
async def create_record(request: Request, project: str, command: str) -> Response:
    """Validate, build, stamp and run the command of a create form."""
    values, uploads = await _values(request)
    return await run_in_threadpool(_run, request, project, command, values, uploads)
