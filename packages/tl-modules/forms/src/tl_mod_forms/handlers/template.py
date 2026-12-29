"""Template commands: draft, edit, publish, revise, retire (P2-FORMS S3, decision D9).

One record per version. A Draft is always clean under ``validate_questions`` (an incomplete
template is not stored). Publishing fixes the content hash and does not retire the predecessor;
retiring is its own command. Every state move is a ``by_module`` transition run in the same unit of
work as the module's own event.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from tl_core.forms.message import message_problems, numbering_code_problem
from tl_core.forms.rules import content_hash, intake_problems, validate_questions
from tl_core.forms.types import FORMAT_3
from tl_core.ledger import NewEvent
from tl_core.numbering.config import numbering_for
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork

from tl_mod_forms.errors import (
    MSG_FORM_CODE_TAKEN,
    MSG_FORMAT_3_KEYS,
    MSG_INTAKE_FIELDS,
    MSG_NOTHING,
    MSG_NUMBERING_CODE_FIXED,
    MSG_NUMBERING_CODE_TAKEN,
    MSG_ONE_DRAFT,
    MSG_PACKAGE_FORM,
    FormRuleError,
    FormStateError,
    FormTemplateError,
)
from tl_mod_forms.handlers.common import (
    Template,
    append,
    correlated,
    load_template,
    move,
    require_company,
    require_version,
    silent,
    today,
)
from tl_mod_forms.names import (
    DRAFT,
    PUBLISHED,
    RETIRED,
    T_PUBLISH,
    T_RETIRE,
    TEMPLATE,
    TEMPLATE_CREATED,
    TEMPLATE_EDITED,
    TEMPLATE_PUBLISHED,
    TEMPLATE_RETIRED,
    TEMPLATE_TABLE,
)

if TYPE_CHECKING:
    from tl_mod_forms.commands import (
        DraftFormTemplate,
        EditFormTemplate,
        PublishFormTemplate,
        RetireFormTemplate,
        ReviseFormTemplate,
    )

_BACK_SQL = text(f"SELECT supersedes_id FROM {TEMPLATE_TABLE} WHERE id = :id")
_FORWARD_SQL = text(f"SELECT id FROM {TEMPLATE_TABLE} WHERE supersedes_id = :id")
_CODE_SQL = text(f"SELECT id FROM {TEMPLATE_TABLE} WHERE form_code = :code")
_NUMBERING_SQL = text(f"SELECT id FROM {TEMPLATE_TABLE} WHERE numbering_code = :code")
_NUMBERING_OF_SQL = text(f"SELECT numbering_code FROM {TEMPLATE_TABLE} WHERE id = :id")
_MAX_LINEAGE = 1000
_EDIT_COLUMN = {"fields": "form_fields"}


def _require_state(template: Template, command: str, *states: str) -> None:
    if template.state not in states:
        raise FormStateError(
            f"a template that is {template.state} does not take {command}; "
            f"it needs {' or '.join(states)}"
        )


def _refuse_package(template: Template) -> None:
    """A template a schema package brought has one fixed text; a company copies it to change it."""
    if template.package_id is not None:
        raise FormRuleError(MSG_PACKAGE_FORM)


def _type_codes(uow: UnitOfWork) -> set[str]:
    """The ``type_code`` of every numbering pattern in force: no form key may equal one."""
    return {pattern.type_code for pattern in numbering_for(uow.conn()).all()}


def _problems(template_like: dict[str, Any], fmt: int) -> list[str]:
    """What stops a template being stored as a Draft: its questions and its intake flags."""
    found = list(validate_questions(template_like["fields"], fmt=fmt))
    if fmt < FORMAT_3 and (
        template_like["numbering_code"] is not None or template_like["channels"] != ["web"]
    ):
        found.append(MSG_FORMAT_3_KEYS)
    if template_like["intake"] is None and (
        template_like["purpose"] is not None or template_like["accepts_as"] is not None
    ):
        found.append(MSG_INTAKE_FIELDS)
    return found


def _check_code(uow: UnitOfWork, code: str | None, own: list[str]) -> None:
    """The form code is held by no template outside ``own`` (the lineage of the template that takes
    it; empty for a new one). A retired template keeps its code: a route may still name it."""
    if code is None:
        return
    rows = uow.conn().execute(_CODE_SQL, {"code": code}).scalars().all()
    if any(str(found) not in own for found in rows):
        raise FormRuleError(MSG_FORM_CODE_TAKEN)


def _check_numbering_code(uow: UnitOfWork, code: str | None, own: list[str]) -> None:
    """The numbering code is held by no template outside ``own`` (the lineage that takes it), and is
    the same as every other version of that lineage holds."""
    if code is None:
        return
    conn = uow.conn()
    rows = conn.execute(_NUMBERING_SQL, {"code": code}).scalars().all()
    if any(str(found) not in own for found in rows):
        raise FormRuleError(MSG_NUMBERING_CODE_TAKEN)


def _check_numbering_unchanged(uow: UnitOfWork, code: str | None, own: list[str], me: str) -> None:
    """Every other version of the lineage holds ``code`` too (a lineage keeps one code)."""
    for member in own:
        if member == me:
            continue
        held = uow.conn().execute(_NUMBERING_OF_SQL, {"id": member}).scalar_one_or_none()
        if held != code:
            raise FormRuleError(MSG_NUMBERING_CODE_FIXED)


def create_with_event(
    uow: UnitOfWork,
    cmd: Command,
    *,
    record_type: str,
    title: str,
    event_type: str,
    payload: dict[str, Any],
) -> CommandResult:
    """``Record.Created``, then the module's event naming the new record in ``record_id`` (two
    appends in the caller's unit of work: the id exists only once the record does)."""
    cmd = correlated(cmd)
    made = create_module_record(uow, cmd, record_type=record_type, title=title, key=None)
    event = NewEvent(event_type=event_type, payload={"record_id": made.stream_id, **payload})
    done = append(uow, cmd, made.stream_id, record_type, [event])
    return CommandResult(
        stream_id=made.stream_id,
        key=made.key,
        version=done.new_version,
        events=[*made.events, *done.events],
    )


def _created(version: int, supersedes: str | None, body: dict[str, Any]) -> dict[str, Any]:
    fields = body["fields"]
    return silent(
        {
            "format_version": body["format_version"],
            "form_fields": fields,
            "field_count": len(fields),
            "version": version,
            "supersedes_id": supersedes,
            "form_code": body["form_code"],
            "bound_record_type": body["bound_record_type"],
            "answer_class": body["answer_class"],
            "intake": body["intake"],
            "purpose": body["purpose"],
            "accepts_as": body["accepts_as"],
            "numbering_code": body["numbering_code"],
            "channels": body["channels"],
            "package_id": body.get("package_id"),
            "package_version": body.get("package_version"),
        }
    )


def handle_draft_form_template(uow: UnitOfWork, cmd: DraftFormTemplate) -> CommandResult:
    """A new template, Draft, version 1, key ``TPL-0001``."""
    require_company(cmd)
    cmd = correlated(cmd)
    body: dict[str, Any] = {
        "format_version": cmd.format_version,
        "fields": cmd.fields,
        "form_code": cmd.form_code,
        "bound_record_type": cmd.bound_record_type,
        "answer_class": cmd.answer_class,
        "intake": cmd.intake,
        "purpose": cmd.purpose,
        "accepts_as": cmd.accepts_as,
        "numbering_code": cmd.numbering_code,
        "channels": cmd.channels,
    }
    problems = _problems(body, cmd.format_version)
    if problems:
        raise FormTemplateError(tuple(problems))
    _check_code(uow, cmd.form_code, [])
    _check_numbering_code(uow, cmd.numbering_code, [])
    return create_with_event(
        uow,
        cmd,
        record_type=TEMPLATE,
        title=cmd.title,
        event_type=TEMPLATE_CREATED,
        payload=_created(1, None, body),
    )


def handle_edit_form_template(uow: UnitOfWork, cmd: EditFormTemplate) -> CommandResult:
    """Change fields of a Draft template; the result must be clean."""
    require_company(cmd)
    cmd = correlated(cmd)
    template = load_template(uow, cmd.template_id)
    _refuse_package(template)
    _require_state(template, "EditFormTemplate", DRAFT)
    require_version(uow, template.id, cmd.expected_version)
    current: dict[str, Any] = {
        "title": template.title,
        "fields": template.fields,
        "form_code": template.form_code,
        "answer_class": template.answer_class,
        "intake": template.intake,
        "purpose": template.purpose,
        "accepts_as": template.accepts_as,
        "numbering_code": template.numbering_code,
        "channels": list(template.channels),
    }
    changes: dict[str, list[Any]] = {}
    for name in [n for n in current if n in cmd.model_fields_set]:
        new = getattr(cmd, name)
        if new != current[name]:
            changes[name] = [current[name], new]
    if not changes:
        raise FormRuleError(MSG_NOTHING)
    result = {
        name: changes[name][1] if name in changes else value for name, value in current.items()
    }
    problems = _problems(result, template.format_version)
    if problems:
        raise FormTemplateError(tuple(problems))
    if "form_code" in changes:
        _check_code(uow, result["form_code"], _lineage(uow, template.id))
    if "numbering_code" in changes:
        own = _lineage(uow, template.id)
        _check_numbering_code(uow, result["numbering_code"], own)
        _check_numbering_unchanged(uow, result["numbering_code"], own, template.id)
    events: list[NewEvent] = []
    if "title" in changes:
        events.append(
            NewEvent(event_type="Record.Updated", payload={"changes": {"title": changes["title"]}})
        )
    payload_changes = {_EDIT_COLUMN.get(n, n): pair for n, pair in changes.items()}
    if "fields" in changes:
        payload_changes["field_count"] = [len(template.fields), len(result["fields"])]
    edited = silent({"record_id": template.id, "changes": payload_changes})
    events.append(NewEvent(event_type=TEMPLATE_EDITED, payload=edited))
    done = append(uow, cmd, template.id, TEMPLATE, events)
    return CommandResult(
        stream_id=template.id, key=template.key, version=done.new_version, events=done.events
    )


def handle_publish_form_template(uow: UnitOfWork, cmd: PublishFormTemplate) -> CommandResult:
    """Draft to Published: the questions are checked again (a public template also needs
    ``intake_problems`` clean) and the content hash is set."""
    require_company(cmd)
    cmd = correlated(cmd)
    template = load_template(uow, cmd.template_id)
    _require_state(template, "PublishFormTemplate", DRAFT)
    require_version(uow, template.id, cmd.expected_version)
    problems = validate_questions(template.fields, fmt=template.format_version)
    if template.intake == "public":
        problems += intake_problems(
            template.fields, purpose=template.purpose or "", accepts_as=template.accepts_as or []
        )
    if "message" in template.channels:
        problems += message_problems(template.fields, answer_class=template.answer_class)
    code_problem = numbering_code_problem(template.numbering_code, _type_codes(uow))
    if code_problem is not None:
        problems.append(code_problem)
    if problems:
        raise FormTemplateError(tuple(problems))
    digest = content_hash(template.fields, fmt=template.format_version)
    return _publish(uow, cmd, template, digest)


def _publish(uow: UnitOfWork, cmd: Command, template: Template, digest: str) -> CommandResult:
    """The events of a publish: ``Template.Published`` and the move to Published."""
    done = append(
        uow,
        cmd,
        template.id,
        TEMPLATE,
        [
            NewEvent(
                event_type=TEMPLATE_PUBLISHED,
                payload=silent(
                    {"record_id": template.id, "published_on": today(), "content_hash": digest}
                ),
            )
        ],
    )
    moved = move(uow, cmd, template.id, T_PUBLISH)
    return CommandResult(
        stream_id=template.id,
        key=template.key,
        version=moved.version,
        events=[*done.events, *moved.events],
    )


def _lineage(uow: UnitOfWork, template_id: str) -> list[str]:
    """Every template of the lineage of ``template_id`` (its root and all that supersede it)."""
    conn = uow.conn()
    root = template_id
    for _ in range(_MAX_LINEAGE):
        before = conn.execute(_BACK_SQL, {"id": root}).scalar_one_or_none()
        if before is None:
            break
        root = str(before)
    found = [root]
    queue = [root]
    while queue and len(found) < _MAX_LINEAGE:
        for row in conn.execute(_FORWARD_SQL, {"id": queue.pop()}):
            found.append(str(row.id))
            queue.append(str(row.id))
    return found


def handle_revise_form_template(uow: UnitOfWork, cmd: ReviseFormTemplate) -> CommandResult:
    """A Published or Retired template to a new Draft, version n+1 (``supersedes_id`` is the old
    record). A lineage holds one open Draft."""
    require_company(cmd)
    cmd = correlated(cmd)
    template = load_template(uow, cmd.template_id)
    _refuse_package(template)
    _require_state(template, "ReviseFormTemplate", PUBLISHED, RETIRED)
    require_version(uow, template.id, cmd.expected_version)
    lineage = _lineage(uow, template.id)
    top = 0
    for member in lineage:
        other = load_template(uow, member)
        top = max(top, other.version)
        if other.state == DRAFT:
            raise FormRuleError(MSG_ONE_DRAFT)
    body: dict[str, Any] = {
        "format_version": template.format_version,
        "fields": template.fields,
        "form_code": template.form_code,
        "bound_record_type": template.bound_record_type,
        "answer_class": template.answer_class,
        "intake": template.intake,
        "purpose": template.purpose,
        "accepts_as": template.accepts_as,
        "numbering_code": template.numbering_code,
        "channels": list(template.channels),
    }
    return create_with_event(
        uow,
        cmd,
        record_type=TEMPLATE,
        title=template.title,
        event_type=TEMPLATE_CREATED,
        payload=_created(top + 1, template.id, body),
    )


def handle_retire_form_template(uow: UnitOfWork, cmd: RetireFormTemplate) -> CommandResult:
    """Published or Draft to Retired, the final state."""
    require_company(cmd)
    cmd = correlated(cmd)
    template = load_template(uow, cmd.template_id)
    _refuse_package(template)
    _require_state(template, "RetireFormTemplate", PUBLISHED, DRAFT)
    require_version(uow, template.id, cmd.expected_version)
    return _retire(uow, cmd, template)


def _retire(uow: UnitOfWork, cmd: Command, template: Template) -> CommandResult:
    """The events of a retirement: ``Template.Retired`` and the move to Retired."""
    payload = silent({"record_id": template.id, "retired_on": today()})
    event = NewEvent(event_type=TEMPLATE_RETIRED, payload=payload)
    done = append(uow, cmd, template.id, TEMPLATE, [event])
    moved = move(uow, cmd, template.id, T_RETIRE)
    return CommandResult(
        stream_id=template.id,
        key=template.key,
        version=moved.version,
        events=[*done.events, *moved.events],
    )


# ---- the package loader (P2-SITEFORMS S1, ADR-0080 decision 4) -------------------------------


def _unchanged(template: Template, form: Any) -> bool:
    """Whether ``form`` says what ``template`` holds: all the loader writes of a form. The stored
    content hash covers the format and the fields only, so the rest is compared one by one."""
    return (
        template.version == form.version
        and template.format_version == form.format_version
        and content_hash(template.fields, fmt=FORMAT_3) == content_hash(form.fields, fmt=FORMAT_3)
        and template.title == form.title
        and template.channels == tuple(form.channels)
        and template.numbering_code == form.numbering_code
        and template.answer_class == form.answer_class
        and template.bound_record_type == form.bound_record_type
    )


def _left_as_it_is(form: Any, held: list[Template]) -> bool:
    """A later edition repeats a form: the Published template of the newest version already says
    all of it, so nothing is written for it."""
    if not held:
        return False
    newest = max(held, key=lambda t: t.version)
    return newest.state == PUBLISHED and _unchanged(newest, form)


def _package_problems(uow: UnitOfWork, form: Any, doc: Any, held: list[Template]) -> list[str]:
    """What stops one form of a package being written: its fields, its message channel, its
    numbering code and the lineage that already holds its code. Texts name the form code."""
    code = form.form_code
    found = [f"form {code}: {p}" for p in validate_questions(form.fields, fmt=FORMAT_3)]
    if "message" in form.channels:
        found += [
            f"form {code}: {p}"
            for p in message_problems(form.fields, answer_class=form.answer_class)
        ]
    clash = numbering_code_problem(form.numbering_code, _type_codes(uow))
    if clash is not None:
        found.append(f"form {code}: {clash}")
    if any(other.package_id != doc.package for other in held):
        found.append(f"form {code}: {MSG_FORM_CODE_TAKEN}")
    elif any(t.state == RETIRED and _unchanged(t, form) for t in held):
        found.append(
            f"form {code}: version {form.version} is retired; a package does not revive it"
        )
    elif (
        held
        and not _left_as_it_is(form, held)
        and form.version <= max(other.version for other in held)
    ):
        found.append(f"form {code}: version {form.version} does not follow the version held")
    if form.numbering_code is not None:
        own = {other.id for other in held}
        holders = uow.conn().execute(_NUMBERING_SQL, {"code": form.numbering_code}).scalars().all()
        if any(str(found_id) not in own for found_id in holders):
            found.append(
                f"form {code}: numbering code {form.numbering_code}: {MSG_NUMBERING_CODE_TAKEN}"
            )
        if any(other.numbering_code != form.numbering_code for other in held):
            found.append(f"form {code}: {MSG_NUMBERING_CODE_FIXED}")
    return found


def load_package_forms(uow: UnitOfWork, cmd: Command, doc: Any) -> list[Any]:
    """Write each form of a published package as a Published ``forms.Template`` (a
    ``tl_core.modules.PackageLoader``: called by ``PublishSchemaPackage`` in its unit of work).

    Every form is checked before the first is written; the first problem refuses the publish with
    all of them listed (the numbering code and the version rules too) and the unit of work rolls
    back, so nothing is stored. A form whose code is held by a template of another origin is
    refused naming the code. A form that repeats the version and content of the package's Published
    template is left as it is, with no event; one that repeats a retired template is refused. A
    higher version of a form whose code the package already brought supersedes the earlier
    version: the new template is Published and the earlier one Retired, so one template per code
    is Published. Adoption has no part in it (a template belongs to the company). The events are
    the ones a draft, a publish and a retirement write.
    """
    forms = list(doc.forms)
    if not forms:
        return []
    cmd = correlated(cmd)
    problems: list[str] = []
    held_of: dict[str, list[Template]] = {}
    codes = [form.form_code for form in forms]
    problems += [
        f"form {code}: a package brings one version of a form"
        for code in dict.fromkeys(codes)
        if codes.count(code) > 1
    ]
    numbering_holder: dict[str, str] = {}  # numbering code -> the first form code of the package
    for form in forms:
        ids = uow.conn().execute(_CODE_SQL, {"code": form.form_code}).scalars().all()
        held_of[form.form_code] = [load_template(uow, str(i)) for i in ids]
        problems += _package_problems(uow, form, doc, held_of[form.form_code])
        if form.numbering_code is not None:
            first = numbering_holder.setdefault(form.numbering_code, form.form_code)
            if first != form.form_code:
                taken = MSG_NUMBERING_CODE_TAKEN
                problems.append(
                    f"form {form.form_code}: numbering code {form.numbering_code}: {taken}"
                )
    if problems:
        raise FormTemplateError(tuple(problems))
    events: list[Any] = []
    for form in forms:
        held = sorted(held_of[form.form_code], key=lambda t: t.version)
        if _left_as_it_is(form, held):
            continue
        body: dict[str, Any] = {
            "format_version": FORMAT_3,
            "fields": form.fields,
            "form_code": form.form_code,
            "bound_record_type": form.bound_record_type,
            "answer_class": form.answer_class,
            "intake": None,
            "purpose": None,
            "accepts_as": None,
            "numbering_code": form.numbering_code,
            "channels": list(form.channels),
            "package_id": doc.package,
            "package_version": doc.version,
        }
        previous = held[-1] if held else None
        made = create_with_event(
            uow,
            cmd,
            record_type=TEMPLATE,
            title=form.title,
            event_type=TEMPLATE_CREATED,
            payload=_created(form.version, previous.id if previous else None, body),
        )
        events += made.events
        new = load_template(uow, made.stream_id)
        events += _publish(uow, cmd, new, content_hash(form.fields, fmt=FORMAT_3)).events
        if previous is not None and previous.state == PUBLISHED:
            events += _retire(uow, cmd, previous).events
    return events


__all__ = [
    "handle_draft_form_template",
    "handle_edit_form_template",
    "handle_publish_form_template",
    "handle_retire_form_template",
    "handle_revise_form_template",
    "load_package_forms",
]
