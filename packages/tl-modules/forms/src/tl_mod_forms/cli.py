"""`tl form` (V3-F1a): the general-form verbs, one call into the module each.

The hook ref ``tl_mod_forms.cli:form_app`` names the group ``form``. Verbs: ``ls`` (templates, or
submissions with ``--submissions``), ``show`` (a template version, as JSON Schema or SurveyJS on
request, or one submission), ``publish`` (a template file: draft, then publish), ``fill`` (save a
draft), ``drafts`` (the signed-in person's own), ``submit`` (a draft or a template with answers),
``review`` (accept, return or void a submission), ``my`` (what is asked of the signed-in person),
``distribute`` (ask an audience to fill a form on a cadence) and ``distributions`` (list them);
``for`` and ``record`` (V3-F1s: the form a record
such as an inspection or a permit offers, and the answers sent through that record's own typed
command).

Reads use the signed-in viewer (``session_viewer``) after the ``forms.view`` word; writes run the
command as the actor, read through the actor's own viewer, as ``tl qr`` does. A hidden submission,
another person's draft and an unknown key all print the same `error: no submission <ref>`.
Answers are given as ``--answer q1=yes`` (typed by the template's question: a number is a number,
``multi`` and ``photo`` take comma-separated values) or ``--answers-file`` (JSON: a list of
``{q, value, note}`` or an object ``{q: value}``).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Final

import typer
import yaml
from pydantic import ValidationError
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, open_uow
from tl_cli.derive_support import (
    DEV_ACTOR,
    SOURCE,
    Actor,
    Project,
    acting,
    cell,
    fail,
    scope_of,
    service_errors,
)
from tl_cli.session import require_command, session_viewer
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.confidentiality import Viewer
from tl_core.forms.jsonschema import to_json_schema
from tl_core.forms.surveyjs import surveyjs_unsupported, to_surveyjs
from tl_core.forms.types import FormBinding
from tl_core.services.commands import Command

from tl_mod_forms import MODULE, bound, distribution_views, my_forms, views
from tl_mod_forms.commands import (
    AcceptFormSubmission,
    DistributeForm,
    DraftFormTemplate,
    PublishFormTemplate,
    ReturnFormSubmission,
    SaveFormDraft,
    SubmitForm,
    VoidFormSubmission,
)
from tl_mod_forms.handlers.distribution import handle_distribute_form
from tl_mod_forms.handlers.review import (
    handle_accept_form_submission,
    handle_return_form_submission,
    handle_void_form_submission,
)
from tl_mod_forms.handlers.submission import handle_save_form_draft, handle_submit_form
from tl_mod_forms.handlers.template import (
    handle_draft_form_template,
    handle_publish_form_template,
)
from tl_mod_forms.names import (
    DRAFT,
    PUBLISHED,
    SUBMISSION_STATES,
    TEMPLATE_STATES,
    VIEW,
)

form_app = typer.Typer(no_args_is_help=True)

COMPANY = "company"
PROJECTIONS = ("jsonschema", "surveyjs")
ACTIONS = ("accept", "return", "void")
#: One text for a missing, hidden and foreign-draft submission (the ref is the caller's own).
MSG_NO_SUBMISSION = "no submission"
MSG_NO_TEMPLATE = "no template"
LIST_LIMIT = 200
ANSWER = typer.Option("--answer", help="An answer as q=value; repeat for more.")
ANSWERS_FILE = typer.Option("--answers-file", help="A JSON file of answers.")
OptProject = Annotated[
    str | None, typer.Option("--project", help="Project ID; scope project:<ID>.")
]


def _model[C: Command](model: type[C], **fields: Any) -> C:
    """The command model with ``fields``; a value the model refuses is a usage error (exit 2)."""
    try:
        return model(**fields)
    except ValidationError as exc:
        raise typer.BadParameter(str(exc.errors()[0]["msg"])) from None


def _require_view(conn: Connection, actor: str, scope: str) -> None:
    try:
        require_word(
            conn,
            holder_for_actor(conn, actor),
            scope=scope,
            module=MODULE,
            word=normalise_word(VIEW),
            what=VIEW,
        )
    except ForbiddenError as exc:
        fail(f"forbidden: {exc}")


def _read(db: DbTarget, actor: str, scope: str, call: Any) -> Any:
    """Run ``call(conn, viewer)`` read-only as the signed-in viewer, after ``forms.view``."""
    who = acting(db, actor)
    viewer = session_viewer(db)
    with service_errors(), open_uow(db, readonly=True) as uow:
        _require_view(uow.conn(), who, scope)
        return call(uow.conn(), viewer)


# --- answers --------------------------------------------------------------------------------


def _typed(field: dict[str, Any], raw: str) -> Any:
    """``raw`` as the value its question takes; a value that does not fit stays text (the rules
    then refuse it with their own message)."""
    kind = field.get("kind")
    if kind == "number":
        try:
            number = float(raw)
        except ValueError:
            return raw
        return int(number) if number.is_integer() and "." not in raw else number
    if kind in ("multi", "photo"):
        return [part.strip() for part in raw.split(",") if part.strip()]
    return raw


def _parse_answers(
    fields: list[dict[str, Any]], pairs: list[str], file: Path | None
) -> dict[str, dict[str, Any]]:
    """The answers by question id, from the file first, then the ``q=value`` options."""
    by_id = {str(f["id"]): f for f in fields}
    found: dict[str, dict[str, Any]] = {}
    if file is not None:
        try:
            loaded = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            fail(f"cannot read answers from {file}")
        if isinstance(loaded, dict):
            for q, value in loaded.items():  # pyright: ignore[reportUnknownVariableType]
                found[str(q)] = {"q": str(q), "value": value, "note": None}  # pyright: ignore[reportUnknownArgumentType]
        elif isinstance(loaded, list):
            for item in loaded:  # pyright: ignore[reportUnknownVariableType]
                if not isinstance(item, dict) or "q" not in item:
                    fail("an answers file holds {q, value, note} objects or one {q: value} object")
                q = str(item["q"])  # pyright: ignore[reportUnknownArgumentType]
                found[q] = {"q": q, "value": item.get("value"), "note": item.get("note")}  # pyright: ignore[reportUnknownMemberType]
        else:
            fail("an answers file holds a list or an object")
    for pair in pairs:
        q, sep, raw = pair.partition("=")
        if not sep or not q:
            raise typer.BadParameter("must be q=value", param_hint="'--answer'")
        found[q] = {"q": q, "value": _typed(by_id.get(q, {}), raw), "note": None}
    return found


# --- lookups --------------------------------------------------------------------------------


def _template_row(
    conn: Connection, key: str, viewer: Viewer, version: int | None
) -> views.TemplateRow:
    """The template ``key`` at ``version`` (default: the latest Published, else the latest)."""
    page = views.template_list(conn, key=key, limit=views.MAX_LIMIT, viewer=viewer)
    rows = sorted(page.rows, key=lambda r: r.version or 0)
    if version is not None:
        rows = [r for r in rows if r.version == version]
    else:
        published = [r for r in rows if r.state == PUBLISHED]
        rows = published or rows
    if not rows:
        fail(f"{MSG_NO_TEMPLATE} {key}")
    return rows[-1]


def _template(
    conn: Connection, ref: str, viewer: Viewer, version: int | None = None
) -> views.TemplateDetail:
    row = _template_row(conn, ref, viewer, version)
    detail = views.template_detail(conn, row.id, viewer=viewer)
    if detail is None:
        fail(f"{MSG_NO_TEMPLATE} {ref}")
    return detail


def _submission(conn: Connection, scope: str, ref: str, viewer: Viewer) -> views.SubmissionDetail:
    detail = views.submission_detail(conn, scope, ref, viewer=viewer)
    if detail is None:
        fail(f"{MSG_NO_SUBMISSION} {ref}")
    return detail


def _titles(conn: Connection, viewer: Viewer) -> dict[str, views.TemplateRow]:
    """Template id to row, for the templates the viewer reads."""
    return {r.id: r for r in views.template_list(conn, limit=views.MAX_LIMIT, viewer=viewer).rows}


def _subject_id(uow_conn: Connection, scope: str, key: str | None, viewer: Viewer) -> str | None:
    if key is None:
        return None
    visible, extra = cf.not_hidden_each("r.id", viewer)
    row = uow_conn.execute(
        text(
            "SELECT r.id FROM cur_core_record r WHERE r.scope = :scope AND r.key = :key "
            f"AND r.voided = :no AND {visible}"
        ),
        {"scope": scope, "key": key, "no": False, **extra},
    ).first()
    if row is None:
        fail(f"no record {key}")
    return str(row.id)


# --- ls, show -------------------------------------------------------------------------------


@form_app.command("ls")
def form_ls(
    ctx: typer.Context,
    project: OptProject = None,
    submissions: Annotated[
        bool, typer.Option("--submissions", help="List the project's submissions, not templates.")
    ] = False,
    state: Annotated[str | None, typer.Option("--state", help="Only this state.")] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows (default 200).")
    ] = LIST_LIMIT,
    actor: Actor = DEV_ACTOR,
) -> None:
    """List the templates, or with `--submissions --project ID` the submissions.

    `form templates: <n>`, then `<key>  v<n>  <state>  <fields>  <title>`; or `form submissions:
    <n>`, then `<key>  <state>  <template>  <author>  <submitted>`. Hidden rows are not listed.
    """
    db: DbTarget = ctx.obj
    if not submissions:
        if state is not None and state not in TEMPLATE_STATES:
            raise typer.BadParameter(
                f"must be one of {', '.join(TEMPLATE_STATES)}", param_hint="'--state'"
            )

        def templates(conn: Connection, viewer: Viewer) -> views.Page[views.TemplateRow]:
            return views.template_list(conn, state=state, limit=limit, viewer=viewer)

        page = _read(db, actor, COMPANY, templates)
        typer.echo(f"form templates: {page.total}")
        for t in page.rows:
            typer.echo(
                f"{cell(t.key, 12)}  v{t.version}  {t.state}  {t.field_count}  {cell(t.title, 60)}"
            )
        return
    scope = scope_of(project)
    if state is not None and state not in SUBMISSION_STATES:
        raise typer.BadParameter(
            f"must be one of {', '.join(SUBMISSION_STATES)}", param_hint="'--state'"
        )

    def listed(
        conn: Connection, viewer: Viewer
    ) -> tuple[views.Page[views.SubmissionRow], dict[str, views.TemplateRow]]:
        return (
            views.submission_list(conn, scope, state=state, limit=limit, viewer=viewer),
            _titles(conn, viewer),
        )

    subs, names = _read(db, actor, scope, listed)
    typer.echo(f"form submissions: {subs.total}")
    for s in subs.rows:
        tpl = names.get(s.template_id or "")
        typer.echo(
            f"{cell(s.key or s.id, 26)}  {s.state}  {cell(tpl.key if tpl else None, 12)}  "
            f"{cell(s.author, 30)}  {cell(s.submitted_on, 10)}"
        )


@form_app.command("show")
def form_show(
    ctx: typer.Context,
    ref: Annotated[
        str, typer.Argument(help="A template key (TPL-0001) or a submission key or draft id.")
    ],
    project: OptProject = None,
    version: Annotated[
        int | None, typer.Option("--version", min=1, help="A template version.")
    ] = None,
    projection: Annotated[
        str | None, typer.Option("--as", help="jsonschema or surveyjs: print the form as JSON.")
    ] = None,
    submission: Annotated[
        bool, typer.Option("--submission", help="REF is a submission (needs --project).")
    ] = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show a template version (its questions), or with `--submission` one submission."""
    db: DbTarget = ctx.obj
    if projection is not None and projection not in PROJECTIONS:
        raise typer.BadParameter(f"must be one of {', '.join(PROJECTIONS)}", param_hint="'--as'")
    if submission:
        scope = scope_of(project)

        def one(
            conn: Connection, viewer: Viewer
        ) -> tuple[views.SubmissionDetail, views.TemplateDetail | None]:
            found = _submission(conn, scope, ref, viewer)
            tpl = views.template_detail(conn, found.row.template_id or "", viewer=viewer)
            return found, tpl

        detail, tpl = _read(db, actor, scope, one)
        r = detail.row
        typer.echo(f"{r.key or r.id}  {r.state}  {cell(tpl.row.title if tpl else None, 60)}")
        typer.echo(f"author {cell(r.author, 60)}  submitted {cell(r.submitted_on, 10)}")
        if r.reviewed_by:
            typer.echo(f"reviewed by {r.reviewed_by} on {cell(r.reviewed_on, 10)}")
        if detail.review_note:
            typer.echo(f"note {detail.review_note}")
        if detail.void_reason:
            typer.echo(f"void reason {detail.void_reason}")
        for a in detail.answers:  # a record answer: its key or "not available", never the id
            value = detail.lookups.get(str(a.get("q")), a.get("value"))
            typer.echo(f"{a.get('q')}  {json.dumps(value, ensure_ascii=False)}")
        return

    def tpl_of(conn: Connection, viewer: Viewer) -> views.TemplateDetail:
        return _template(conn, ref, viewer, version)

    found = _read(db, actor, COMPANY, tpl_of)
    row = found.row
    fmt = row.format_version or 2
    if projection == "jsonschema":
        typer.echo(json.dumps(to_json_schema(found.fields, fmt), indent=2, sort_keys=True))
        return
    if projection == "surveyjs":
        model = {
            "model": to_surveyjs(found.fields, fmt),
            "unsupported": surveyjs_unsupported(found.fields),
        }
        typer.echo(json.dumps(model, indent=2, sort_keys=True))
        return
    typer.echo(f"{row.key}  v{row.version}  {row.state}  {row.title}")
    typer.echo(f"questions: {len(found.fields)}  answer class: {row.answer_class or 'internal'}")
    for f in found.fields:
        need = "required" if f.get("required") else "optional"
        typer.echo(f"{f['id']}  {f['kind']}  {need}  {cell(f.get('text'), 70)}")


# --- publish --------------------------------------------------------------------------------


@form_app.command("publish")
def form_publish(
    ctx: typer.Context,
    path: Annotated[
        Path, typer.Argument(help="A template file (YAML or JSON: title, fields, ...).")
    ],
    actor: Actor = DEV_ACTOR,
) -> None:
    """Draft a template from a file and publish it. Prints `published <key> v<n>`."""
    db: DbTarget = ctx.obj
    who = acting(db, actor)
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        fail(f"cannot read a template from {path}")
    if not isinstance(loaded, dict) or "title" not in loaded or "fields" not in loaded:
        fail("a template file holds a mapping with title and fields")
    body: dict[str, Any] = {
        k: v
        for k, v in loaded.items()  # pyright: ignore[reportUnknownVariableType]
        if k
        in (
            "title",
            "format_version",
            "fields",
            "form_code",
            "bound_record_type",
            "answer_class",
            "intake",
            "purpose",
            "accepts_as",
            "numbering_code",
            "channels",
        )
        and v is not None
    }
    with service_errors(), open_uow(db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), who)
        with cf.use_viewer(viewer):
            draft = _model(DraftFormTemplate, actor=who, source=SOURCE, scope=COMPANY, **body)
            require_command(uow, draft)
            made = handle_draft_form_template(uow, draft)
            publish = _model(
                PublishFormTemplate,
                actor=who,
                source=SOURCE,
                scope=COMPANY,
                template_id=made.stream_id,
            )
            require_command(uow, publish)
            done = handle_publish_form_template(uow, publish)
            row = views.template_detail(uow.conn(), made.stream_id, viewer=viewer)
    number = row.row.version if row is not None else 1
    typer.echo(f"published {done.key} v{number}")


# --- fill, drafts, submit -------------------------------------------------------------------


def _answers_for(
    conn: Connection,
    scope: str,
    target: str,
    viewer: Viewer,
    pairs: list[str],
    file: Path | None,
) -> tuple[str | None, str | None, str | None, int | None, list[dict[str, Any]]]:
    """For a template key or a draft id: (template id, draft id, subject, version, answers)."""
    if target.startswith("TPL-"):
        tpl = _template(conn, target, viewer)
        if tpl.row.state != PUBLISHED:
            fail("that template is not published")
        given = _parse_answers(tpl.fields, pairs, file)
        return tpl.row.id, None, None, None, list(given.values())
    found = _submission(conn, scope, target, viewer)
    if found.row.state not in (DRAFT, "Returned"):
        fail(f"a form that is {found.row.state} cannot be filled")
    tpl = views.template_detail(conn, found.row.template_id or "", viewer=viewer)
    fields = tpl.fields if tpl else []
    merged = {str(a["q"]): a for a in found.answers}
    merged.update(_parse_answers(fields, pairs, file))
    return None, found.row.id, found.row.subject_id, found.row.version, list(merged.values())


LATEST: Final = "-"  # `--resume` with no draft named
MSG_NO_DRAFT = "no draft of"


def _resume_ref(
    conn: Connection, scope: str, who: str, template: str, named: str, viewer: Viewer
) -> str:
    """The id of the person's own draft of template ``template`` to continue: the one ``named``, or
    the latest (the highest id) when ``named`` is ``LATEST``. A draft of another author, a draft of
    another template and an unknown id are one miss, as for ``tl form show``."""
    ids = {
        r.id
        for r in views.template_list(conn, key=template, limit=views.MAX_LIMIT, viewer=viewer).rows
    }
    if not ids:
        fail(f"{MSG_NO_TEMPLATE} {template}")
    if named != LATEST:
        found = views.submission_detail(conn, scope, named, viewer=viewer)
        mine = found is not None and found.row.state == DRAFT and found.row.author == who
        if found is None or not mine or found.row.template_id not in ids:
            fail(f"{MSG_NO_SUBMISSION} {named}")
        return found.row.id
    page = views.submission_list(
        conn, scope, state=DRAFT, author=who, limit=views.MAX_LIMIT, viewer=viewer
    )
    drafts = sorted(r.id for r in page.rows if r.template_id in ids)
    if not drafts:
        fail(f"{MSG_NO_DRAFT} {template}")
    return drafts[-1]


def _fill(
    db: DbTarget,
    verb: str,
    target: str,
    project: str | None,
    pairs: list[str],
    file: Path | None,
    subject: str | None,
    actor: str,
    resume: str | None = None,
) -> None:
    who = acting(db, actor)
    scope = scope_of(project)
    with service_errors(), open_uow(db) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, who)
        with cf.use_viewer(viewer):
            if resume is not None:
                target = _resume_ref(conn, scope, who, target, resume, viewer)
            template_id, draft_id, kept_subject, version, answers = _answers_for(
                conn, scope, target, viewer, pairs, file
            )
            named = _subject_id(conn, scope, subject, viewer) if subject else kept_subject
            model: Any = SaveFormDraft if verb == "fill" else SubmitForm
            handler: Any = handle_save_form_draft if verb == "fill" else handle_submit_form
            cmd = _model(
                model,
                actor=who,
                source=SOURCE,
                scope=scope,
                template_id=template_id,
                draft_id=draft_id,
                subject_id=named,
                answers=answers,
                expected_version=version,
            )
            require_command(uow, cmd)
            result = handler(uow, cmd)
    if verb == "fill":
        typer.echo(f"saved {result.stream_id}")
    else:
        typer.echo(f"submitted {result.key or result.stream_id}")


@form_app.command("fill")
def form_fill(
    ctx: typer.Context,
    target: Annotated[
        str, typer.Argument(help="A published template key (TPL-0001) or a draft id.")
    ],
    project: Project,
    draft: Annotated[
        str | None, typer.Argument(help="With --resume: the draft id (default: your latest).")
    ] = None,
    answer: Annotated[list[str] | None, ANSWER] = None,
    answers_file: Annotated[Path | None, ANSWERS_FILE] = None,
    subject: Annotated[
        str | None, typer.Option("--subject", help="The key of the record the form is about.")
    ] = None,
    resume: Annotated[
        bool,
        typer.Option("--resume", help="TARGET is a template: continue your own draft of it."),
    ] = False,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Save a draft (answers may be incomplete). Prints `saved <draft id>`; give the id again to
    continue it, or `TEMPLATE --resume [DRAFT]` (your latest draft of the template when none is
    named). The draft is yours alone until you submit it; a draft saved as often as it may be
    is refused in the words of the module."""
    if draft is not None and not resume:
        raise typer.BadParameter("a draft id is named only with --resume", param_hint="'DRAFT'")
    named = (draft or LATEST) if resume else None
    _fill(ctx.obj, "fill", target, project, answer or [], answers_file, subject, actor, named)


@form_app.command("submit")
def form_submit(
    ctx: typer.Context,
    target: Annotated[
        str, typer.Argument(help="A published template key (TPL-0001) or a draft id.")
    ],
    project: Project,
    answer: Annotated[list[str] | None, ANSWER] = None,
    answers_file: Annotated[Path | None, ANSWERS_FILE] = None,
    subject: Annotated[
        str | None, typer.Option("--subject", help="The key of the record the form is about.")
    ] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Submit a form: answers must be complete. Prints `submitted <number>`; the number is taken
    now. With a draft id the saved answers are used, and `--answer` changes some of them."""
    _fill(ctx.obj, "submit", target, project, answer or [], answers_file, subject, actor)


@form_app.command("drafts")
def form_drafts(
    ctx: typer.Context,
    project: Project,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows (default 200).")
    ] = LIST_LIMIT,
    actor: Actor = DEV_ACTOR,
) -> None:
    """List your own drafts: `form drafts: <n>`, then `<id>  <template>  <saves>`."""
    db: DbTarget = ctx.obj
    who = acting(db, actor)
    scope = scope_of(project)

    def mine(
        conn: Connection, viewer: Viewer
    ) -> tuple[views.Page[views.SubmissionRow], dict[str, views.TemplateRow]]:
        return (
            views.submission_list(conn, scope, state=DRAFT, author=who, limit=limit, viewer=viewer),
            _titles(conn, viewer),
        )

    page, names = _read(db, actor, scope, mine)
    typer.echo(f"form drafts: {page.total}")
    for s in page.rows:
        tpl = names.get(s.template_id or "")
        typer.echo(
            f"{s.id}  {cell(tpl.key if tpl else None, 12)}  "
            f"{cell(tpl.title if tpl else None, 40)}  saves {s.draft_saves or 0}"
        )


# --- my, distribute, distributions ----------------------------------------------------------


@form_app.command("my")
def form_my(
    ctx: typer.Context,
    project: Project,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows (default 200).")
    ] = LIST_LIMIT,
    actor: Actor = DEV_ACTOR,
) -> None:
    """What is due from you in the project: `my forms: <n>`, then `<kind>  <due>  <form>  <label>
    <web link>` (a step row has no due time and its stage in the link)."""
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    now = datetime.now(UTC)

    def due(conn: Connection, viewer: Viewer) -> views.Page[my_forms.MyFormRow]:
        local = sitetime.site_now(conn, scope, now)
        return my_forms.my_forms(conn, viewer, local.date(), local, scope=scope, limit=limit)

    page = _read(db, actor, scope, due)
    typer.echo(f"my forms: {page.total}")
    for row in page.rows:
        typer.echo(
            f"{row.kind}  {cell(row.due_time)}  {cell(row.form_code)}  "
            f"{cell(row.label, 40)}  {row.links.web}"
        )


def _version(raw: str) -> str | int:
    """``latest`` or a whole number; the model refuses a number out of range."""
    if raw == "latest":
        return raw
    if raw.isdigit():
        return int(raw)
    raise typer.BadParameter("latest or a whole number", param_hint="'--version'")


def _day(raw: str, param: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise typer.BadParameter("a day as YYYY-MM-DD", param_hint=f"'{param}'") from None


@form_app.command("distribute")
def form_distribute(
    ctx: typer.Context,
    form_code: Annotated[str, typer.Argument(help="The form code of the template to ask for.")],
    project: Project,
    to: Annotated[list[str], typer.Option("--to", help="An audience entry; repeat for more.")],
    cadence: Annotated[str, typer.Option("--cadence", help="once, daily or each_shift.")],
    start: Annotated[str, typer.Option("--from", help="The first day, YYYY-MM-DD.")],
    heading: Annotated[
        str, typer.Option("--heading", help="The heading the people asked see (at most 60).")
    ],
    until: Annotated[str | None, typer.Option("--until", help="The last day, YYYY-MM-DD.")] = None,
    due: Annotated[str | None, typer.Option("--due", help="The time due, HH:MM.")] = None,
    surface: Annotated[
        list[str] | None,
        typer.Option("--surface", help="web or message; repeat for more (default web)."),
    ] = None,
    version: Annotated[
        str, typer.Option("--version", help="latest, or a whole version number.")
    ] = "latest",
    actor: Actor = DEV_ACTOR,
) -> None:
    """Ask people for a form: prints `distributed <key>`."""
    db: DbTarget = ctx.obj
    who = acting(db, actor)
    scope = scope_of(project)
    with service_errors(), open_uow(db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), who)
        with cf.use_viewer(viewer):
            cmd = _model(
                DistributeForm,
                actor=who,
                source=SOURCE,
                scope=scope,
                form_code=form_code,
                version_policy=_version(version),
                audience=to,
                cadence=cadence,
                due_time=due,
                surfaces=surface or ["web"],
                active_from=_day(start, "--from"),
                active_until=None if until is None else _day(until, "--until"),
                heading=heading,
            )
            require_command(uow, cmd)
            done = handle_distribute_form(uow, cmd)
    typer.echo(f"distributed {done.key}")


@form_app.command("distributions")
def form_distributions(
    ctx: typer.Context,
    project: Project,
    active: Annotated[bool, typer.Option("--active", help="Only those running today.")] = False,
    inactive: Annotated[
        bool, typer.Option("--inactive", help="Only those ended or withdrawn.")
    ] = False,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help="The most rows (default 200).")
    ] = LIST_LIMIT,
    actor: Actor = DEV_ACTOR,
) -> None:
    """The project's distributions: `form distributions: <n>`, then `<key>  <state>  <cadence>
    <due>  <heading>  <form>  <audience>`."""
    if active and inactive:
        raise typer.BadParameter("give --active or --inactive, not both")
    flag: bool | None = True if active else (False if inactive else None)
    db: DbTarget = ctx.obj
    scope = scope_of(project)
    now = datetime.now(UTC)

    def listing(conn: Connection, viewer: Viewer) -> views.Page[distribution_views.DistributionRow]:
        today = sitetime.site_day(conn, scope, now)
        return distribution_views.distribution_list(
            conn, scope, today=today, active=flag, limit=limit, viewer=viewer
        )

    page = _read(db, actor, scope, listing)
    typer.echo(f"form distributions: {page.total}")
    for d in page.rows:
        typer.echo(
            f"{cell(d.key)}  {d.state}  {d.cadence}  {cell(d.due_time)}  "
            f"{cell(d.heading, 40)}  {d.form_code}  {','.join(d.audience) or '-'}"
        )


# --- review ---------------------------------------------------------------------------------


@form_app.command("review")
def form_review(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="The submission key.")],
    action: Annotated[str, typer.Argument(help="accept, return or void.")],
    project: Project,
    note: Annotated[
        str | None,
        typer.Option("--note", help="The review note (needed to return) or the void reason."),
    ] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Accept, return or void a submitted form. The person who filled it may not review it."""
    db: DbTarget = ctx.obj
    if action not in ACTIONS:
        raise typer.BadParameter(f"must be one of {', '.join(ACTIONS)}", param_hint="'ACTION'")
    who = acting(db, actor)
    scope = scope_of(project)
    with service_errors(), open_uow(db) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, who)
        with cf.use_viewer(viewer):
            found = _submission(conn, scope, key, viewer)
            base: dict[str, Any] = {
                "actor": who,
                "source": SOURCE,
                "scope": scope,
                "submission_id": found.row.id,
            }
            handler: Any
            if action == "accept":
                cmd: Command = _model(AcceptFormSubmission, note=note, **base)
                handler = handle_accept_form_submission
            elif action == "return":
                if note is None:
                    raise typer.BadParameter("returning needs a reason", param_hint="'--note'")
                cmd = _model(ReturnFormSubmission, note=note, **base)
                handler = handle_return_form_submission
            else:
                if note is None:
                    raise typer.BadParameter("voiding needs a reason", param_hint="'--note'")
                cmd = _model(VoidFormSubmission, reason=note, **base)
                handler = handle_void_form_submission
            require_command(uow, cmd)
            handler(uow, cmd)
    typer.echo(f"{action}ed {found.row.key or found.row.id}")


# --- a record's own form (V3-F1s) -------------------------------------------------------------

MSG_NO_FORM = "no form for"
STAGE = typer.Option(
    "--stage",
    help="sign_on or hand_back: the form of that stage of a permit (default: the record's form).",
)


def _record_id(conn: Connection, scope: str, key: str, viewer: Viewer) -> str | None:
    visible, extra = cf.not_hidden_each("r.id", viewer)
    row = conn.execute(
        text(
            "SELECT r.id FROM cur_core_record r WHERE r.scope = :scope AND r.key = :key "
            f"AND r.voided = :no AND {visible}"
        ),
        {"scope": scope, "key": key, "no": False, **extra},
    ).first()
    return None if row is None else str(row.id)


@form_app.command("for")
def form_for(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="The key of an inspection or a permit.")],
    project: Project,
    stage: Annotated[str | None, STAGE] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Show the form a record offers: its template and the typed command that takes the answers.
    A record that is hidden, absent, has no form or has no such stage prints the same
    `error: no form for <key>`."""
    scope = scope_of(project)
    now = datetime.now(UTC)

    def one(conn: Connection, viewer: Viewer) -> tuple[FormBinding, list[dict[str, Any]]] | None:
        record_id = _record_id(conn, scope, key, viewer)
        if record_id is None:
            return None
        found = bound.binding_of(conn, record_id, now=now, viewer=viewer, stage=stage)
        return None if found is None else (found, bound.fields_of(conn, found, viewer))

    got = _read(ctx.obj, actor, scope, one)
    if got is None:
        fail(f"{MSG_NO_FORM} {key}")
    binding, fields = got
    typer.echo(f"{key}  {binding.record_type}  {'available' if binding.available else 'closed'}")
    if not binding.available:
        typer.echo(f"reason {binding.reason}")
        return
    ref = binding.template
    assert ref is not None
    typer.echo(
        f"template {ref.source_type} v{ref.version} format {ref.fmt} {ref.content_hash[:12]}"
    )
    typer.echo(f"command {binding.command}  answers go in {binding.answers_arg}")
    for f in fields:
        need = "required" if f.get("required") else "optional"
        typer.echo(f"{f['id']}  {f['kind']}  {need}  {cell(f.get('text'), 70)}")


@form_app.command("record")
def form_record(
    ctx: typer.Context,
    key: Annotated[str, typer.Argument(help="The key of an inspection or a permit.")],
    project: Project,
    answer: Annotated[list[str] | None, ANSWER] = None,
    answers_file: Annotated[Path | None, ANSWERS_FILE] = None,
    stage: Annotated[str | None, STAGE] = None,
    actor: Actor = DEV_ACTOR,
) -> None:
    """Fill a record's form and send it through the record's own typed command, in one unit of
    work: an inspection's result, a permit's precaution ticks, with `--stage` a permit's sign-on or
    hand-back. The command's own access word decides, and its own rules apply; a refusal writes
    nothing."""
    who = acting(ctx.obj, actor)
    scope = scope_of(project)
    now = datetime.now(UTC)
    with service_errors(), open_uow(ctx.obj) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, who)
        with cf.use_viewer(viewer):
            record_id = _record_id(conn, scope, key, viewer)
            found = (
                None
                if record_id is None
                else bound.binding_of(conn, record_id, now=now, viewer=viewer, stage=stage)
            )
            if record_id is None or found is None:
                fail(f"{MSG_NO_FORM} {key}")
            fields = bound.fields_of(conn, found, viewer)
            given = _parse_answers(fields, answer or [], answers_file)
            try:
                result = bound.record(
                    uow,
                    record_id=record_id,
                    answers=list(given.values()),
                    actor=who,
                    scope=scope,
                    source=SOURCE,
                    now=now,
                    viewer=viewer,
                    stage=stage,
                )
            except ForbiddenError as exc:
                fail(f"forbidden: {exc}")
    typer.echo(f"recorded {found.command} on {result.key or key}")
