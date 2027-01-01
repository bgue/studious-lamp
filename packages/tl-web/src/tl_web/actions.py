"""The action route: run a command only if it has a row and is offered on that record now.

``POST /web/p/{project}/records/{record_id}/do/{command}`` and its question form
``GET .../do/{command}/form`` (spec web-client-i1, section 7). The command must be a row of the
terminal's ``ACTION_UI``, the web's ``WEB_ACTION_UI`` (or of a register's declaration,
``kit_ui.find_action``) **and** in
the ``allowed_actions`` the server gives this principal for this
record at the moment of the request: never a form field, never an earlier page. A refusal is the
status line ``! <message>``; no command runs and no event is written. The command is built with
``ActionUi.build``, stamped with the actor and the project scope, and run by
``tl_api.commands.run_command`` (the one access check: authorizer and hook, module role, state
guard, version, validation). CSRF is S1's ``csrf.verify`` as a router dependency.

The command is run exactly as ``present.stamp`` leaves it (actor, project scope and source).

A register's command also takes ``?version=``, the version the person was shown (a newer record
answers the command's own conflict), and its ``record`` fields are picked from
``register_options``: the posted id must be among the options read again as the acting person.

A ``WEB_ACTION_UI`` command (suspend and resume a permit) takes ``?version=`` too and is refused
without a readable one: its command model would take ``None`` as "do not check".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_api.routes import registers as register_routes
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.types import Principal

from tl_web import csrf, present
from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()

NOT_OFFERED = "That action is not available on this record now."
PATH = "/p/{project}/records/{record_id}/do/{command}"
#: The most records ``register_options`` answers (its own default): typing narrows the list.
PICKER_LIMIT = 50
#: A longer ``?version=`` is no record's version (and no number a database column holds).
MAX_VERSION_DIGITS = 18
BAD_VERSION = "That version is not one of this record."


def _gate(
    request: Request, project: str, record_id: str, command: str
) -> tuple[Response | None, str, present.ActionUi | None]:
    """``(refusal, label, row)``: a response to send instead of acting, or ``None``, the label and
    the command's row with what the offer read now shows and carries.

    404 page: no row (``present.web_rows`` or a register's), no such command, an unknown project,
    or a record that is hidden,
    missing or in another project (the record is read as this viewer, so hidden is missing).
    Otherwise the offer is read now; a command not offered is the status line.
    """
    entry = present.web_rows().get(command) or present.kit_ui.find_action(command)
    if entry is None or command_spec(command) is None or not PROJECT_ID.fullmatch(project):
        return not_found_page(request), "", None
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    record = client.get_record_by_id(record_id)
    if record is None or record["scope"] != f"project:{project}":
        return not_found_page(request), "", None
    offers = {o.command: o for o in client.allowed_actions(record_id).actions}
    if command not in offers:
        return status_fragment(request, NOT_OFFERED, 409), "", None
    entry = present.offered(entry, offers[command])
    if why := present.carried_unknown(entry.carries, entry.fields):
        return status_fragment(request, why, 409), "", None
    return None, offers[command].label, entry


def field_views(
    fields: Sequence[present.FormField],
    options: Mapping[str, Sequence[tuple[str, str]]] | None = None,
    values: Mapping[str, str] | None = None,
    *,
    find: str = "",
) -> list[dict[str, Any]]:
    """The questions of a form for ``action_form.html``, the one field renderer of the action
    form and the create form. ``options`` holds, by field name, the ``(value, label)`` choices of
    a ``record`` field (what this reader may pick). ``values`` holds, by field name, the value a
    field starts with (``""`` when absent): the text of a text field, and the picked value of a
    ``record`` field. ``find`` is given for a register's command (the URL of its options
    without the field): a required choice then starts empty, and a ``record`` field has a box
    that narrows its list."""
    picks = options or {}
    filled = values or {}
    return [
        {
            "name": f.name,
            "label": f.label,
            "kind": f.kind,
            "choices": f.choices,
            "required": f.required,
            "default": f.default,
            "options": list(picks.get(f.name, ())),
            "value": filled.get(f.name, ""),
            "blank": bool(find) and f.kind == "choice" and f.required and not f.default,
            "find_url": f"{find}/{f.name}" if find and f.kind == "record" else "",
            "capped": bool(find) and len(picks.get(f.name, ())) >= PICKER_LIMIT,
        }
        for f in fields
    ]


def find_base(project: str, command: str) -> str:
    """The URL under which the options of a register command's ``record`` fields are asked."""
    slug = register_routes.command_slug(command)
    return f"/web/p/{project}/registers/{slug}/options/{command}"


def picks(
    request: Request,
    project: str,
    command: str,
    fields: Sequence[present.FormField],
    values: Mapping[str, str],
) -> dict[str, list[tuple[str, str]]]:
    """For each ``record`` field of a register command, the ``(id, label)`` this person may pick,
    narrowed by what the field's box holds (``find_<name>``). A person without the command's word
    is offered nothing."""
    client = WebReadClient(
        request.app.state.ctx, request.scope[PRINCIPAL_KEY], path=request.url.path
    )
    found: dict[str, list[tuple[str, str]]] = {}
    for field in fields:
        if field.kind != "record":
            continue
        query = values.get(f"find_{field.name}", "").strip()
        try:
            options = client.register_options(project, command, field.name, query=query)
        except ForbiddenError:
            options = []
        found[field.name] = [(o.id, f"{o.key} · {o.title}") for o in options]
    return found


def _answers(
    entry: present.ActionUi,
    values: dict[str, str],
    options: Mapping[str, Sequence[tuple[str, str]]],
) -> tuple[dict[str, str], str | None]:
    """The form's answers by field name, and a message when one is missing, not a choice, or a
    record that is not among the options."""
    answers: dict[str, str] = {}
    for field in entry.fields:
        value = values.get(field.name, "").strip()
        if field.kind == "choice":
            value = value or field.default
            if value not in field.choices:
                return answers, f"{field.label}: choose {', '.join(field.choices)}"
        elif field.required and not value:
            return answers, f"{field.label} is required"
        elif value and field.kind == "record" and field.name not in entry.carries:
            if value not in {record_id for record_id, _ in options.get(field.name, ())}:
                return answers, f"{field.label}: choose one of the listed records"
        answers[field.name] = value
    return answers, None


def _run(
    request: Request, project: str, record_id: str, command: str, values: dict[str, str]
) -> Response:
    refusal, label, entry = _gate(request, project, record_id, command)
    if refusal is not None:
        return refusal
    spec = command_spec(command)
    assert entry is not None and spec is not None  # _gate checked them
    version: int | None = None
    options: dict[str, list[tuple[str, str]]] = {}
    if command not in present.ACTION_UI:  # a register's command, or one of the web's own
        shown = request.query_params.get("version", "")
        if len(shown) > MAX_VERSION_DIGITS:
            return status_fragment(request, BAD_VERSION, 422)
        version = int(shown) if shown.isascii() and shown.isdigit() else None
        if command in present.WEB_ACTION_UI:
            if version is None:
                return status_fragment(request, BAD_VERSION, 422)
        else:
            options = picks(request, project, command, entry.questions, values)
    answers, problem = _answers(entry, values, options)
    if problem is not None:
        return status_fragment(request, problem, 422)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    built = entry.build(answers, record_id, version)
    stamped = present.stamp(built, actor=principal.actor, scope=f"project:{project}")
    run_command(
        request.app.state.ctx,
        spec,
        stamped,
        principal=principal,
        path=request.url.path,
    )
    done = status_fragment(request, f"{label}: done", error=False)
    done.headers["HX-Refresh"] = "true"  # the rows and the bar follow what the command changed
    return done


@router.post(PATH, dependencies=[Depends(csrf.verify)])
async def do_command(request: Request, project: str, record_id: str, command: str) -> Response:
    form = await request.form()
    values = {k: v for k, v in form.items() if isinstance(v, str)}
    return await run_in_threadpool(_run, request, project, record_id, command, values)


@router.get(PATH + "/form")
def action_form(request: Request, project: str, record_id: str, command: str) -> Response:
    """The questions of an action as a form for the panel (the POST route asks them again). A
    carried input is a hidden field: the POST takes it from the form, so it sends what was shown.
    A value the person alters there is only an assertion: the command decides."""
    refusal, label, entry = _gate(request, project, record_id, command)
    if refusal is not None:
        return refusal
    assert entry is not None  # _gate checked it
    options: dict[str, list[tuple[str, str]]] = {}
    find = query = ""
    if command not in present.ACTION_UI:  # a register's command, or one of the web's own
        if command not in present.WEB_ACTION_UI:
            options = picks(request, project, command, entry.questions, {})
            find = find_base(project, command)
        if request.url.query:
            query = f"?{request.url.query}"  # the version the person was shown
    return render(
        request,
        "action_form.html",
        label=label,
        confirm=entry.confirm,
        fields=field_views(entry.questions, options, find=find),
        shows=entry.shows,
        hidden=list(entry.carries.items()),
        url=f"/web/p/{project}/records/{record_id}/do/{command}{query}",
    )
