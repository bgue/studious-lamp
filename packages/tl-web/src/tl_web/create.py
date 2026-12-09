"""The create routes: a form for a command that makes a record, and the command itself.

``POST /web/p/{project}/new/{command}/form`` answers the questions of a create form (htmx into
``#log-panel``) and ``POST /web/p/{project}/new/{command}`` runs the command (ADR-0033 decision 8).
The form is a row of the terminal's ``CREATE_UI`` (``tl_tui.create_ui``, one row per
``(command, variant)``); the command's model is the one source of field rules, the forms engine is
not used. Both routes are POST, both carry ``csrf.verify``, and both take the person from the
web's session cookie only (an agent token behind the cookie is the existing 401).

The order of refusals, each before any write:

a. CSRF: 403 ``csrf_refused`` (the router dependency, before anything below);
b. a command that is not a key of ``CREATE_UI`` (any variant), a ``variant`` that is not a row of
   it, a command no module declares, or a project id that is not one: the one 404 page;
c. a person who holds no ``row.view_word`` on the project: the same 404 page, byte for byte (a
   project that is hidden from you is a missing one);
d. a field problem (required, choice, date shape, a ``record`` that is not among the options this
   reader gets): the status line ``! <text>``, 422;
e. everything else is ``tl_api.commands.run_command``'s (the command's own access word, validation,
   version, guards), shown by ``WebRoute`` as the status line ``! <the API's text>``.

The requester is the actor of the command, never a field: a posted ``requester`` or any other name
that is not a field of the row is ignored. The route offers no ``Idempotency-Key``: a double submit
makes two records (ADR-0027 is the API's path).
"""

from __future__ import annotations

import re
from datetime import date

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal

from tl_web import csrf, present
from tl_web.actions import field_views
from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()

PATH = "/p/{project}/new/{command}"
DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: A record type of a ``record`` field -> the read that lists the records of it. A type with no
#: read offers no options (a reader can pick nothing, so every value is refused).
OPTION_READS = {"awp.IWP": "list_iwps", "awp.CWP": "list_cwps"}


def _row(command: str, variant: str, project: str) -> present.CreateUi | None:
    """The row for ``(command, variant)``, or ``None`` for everything the one 404 page covers: no
    such row, no such command, an id that is not a project."""
    row = present.CREATE_UI.get((command, variant))
    if row is None or command_spec(command) is None or not PROJECT_ID.fullmatch(project):
        return None
    return row


def _hidden(request: Request, row: present.CreateUi, project: str) -> bool:
    """True when this person holds no ``row.view_word`` on the project: it is hidden from them."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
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


def _options(
    request: Request, project: str, row: present.CreateUi
) -> dict[str, list[tuple[str, str, str]]]:
    """For each ``record`` field, the ``(value, label, record id)`` this reader may pick.

    The value is the record's key (its number); it is the type and the key when two of the field's
    types hold the same key. The records are read through ``WebReadClient`` (the viewer's own
    reads), so a hidden record is not among them. A reader refused the list picks nothing.
    """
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


def _form(request: Request, project: str, command: str, values: dict[str, str]) -> Response:
    refusal, row = _gate(request, project, command, values)
    if refusal is not None or row is None:
        return refusal or not_found_page(request)
    picks = {
        name: [(value, label) for value, label, _ in found]
        for name, found in _options(request, project, row).items()
    }
    return render(
        request,
        "action_form.html",
        label=row.label,
        confirm=None,
        fields=field_views(row.fields, picks),
        variant=row.variant,
        url=f"/web/p/{project}/new/{command}",
    )


def _run(request: Request, project: str, command: str, values: dict[str, str]) -> Response:
    refusal, row = _gate(request, project, command, values)
    if refusal is not None or row is None:
        return refusal or not_found_page(request)
    spec = command_spec(command)
    assert spec is not None  # _gate checked it
    answers, problem = _answers(row, values, _options(request, project, row))
    if problem is not None:
        return status_fragment(request, problem, 422)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    built = row.build(answers)  # a model refusal (``ValidationError``) is shown by ``WebRoute``
    stamped = present.stamp(built, actor=principal.actor, scope=f"project:{project}")
    run_command(
        request.app.state.ctx,
        spec,
        stamped,
        principal=principal,
        path=request.url.path,
    )
    done = status_fragment(request, f"{row.label}: done", error=False)
    done.headers["HX-Refresh"] = "true"  # the rows and the bar follow what the command made
    return done


async def _values(request: Request) -> dict[str, str]:
    form = await request.form()
    return {k: v for k, v in form.items() if isinstance(v, str)}


@router.post(PATH + "/form", dependencies=[Depends(csrf.verify)])
async def create_form(request: Request, project: str, command: str) -> Response:
    """The questions of a create form for the panel (the submit route asks them again)."""
    return await run_in_threadpool(_form, request, project, command, await _values(request))


@router.post(PATH, dependencies=[Depends(csrf.verify)])
async def create_record(request: Request, project: str, command: str) -> Response:
    """Validate, build, stamp and run the command of a create form."""
    return await run_in_threadpool(_run, request, project, command, await _values(request))
