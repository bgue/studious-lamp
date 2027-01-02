"""The ``record`` question: a lookup into the records of a project (ADR-0080 decision 1).

The answer is the record id and nothing else: no title, key or other text is copied into the
answers. At ``SubmitForm`` the id is resolved as the submitter and then as the lowest reader of the
submission (the rule of the route module's evidence ids): the target must be readable by everyone
who can read the submission, or the form would show them a record they may not see. A target that
fails either check, is absent, is of another type or lies in another project is refused with one
text, ``no record <given> found for you``, so a refusal never tells hidden from missing. A draft
is not checked (``SaveFormDraft``): it may hold an id that is not valid yet.

Display (``lookup_display``) resolves each id under the reader's own viewer: the record's key, or
the one text ``not available`` for a target that is hidden from that reader, voided, retired or
gone. A lookup adds no confidentiality subject (the subject links are unchanged).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.uow import UnitOfWork

from tl_mod_forms.errors import MSG_LOOKUP_UNKNOWN, FormRuleError
from tl_mod_forms.handlers.common import jsonl
from tl_mod_forms.names import TEMPLATE_TABLE

if TYPE_CHECKING:
    from tl_core.services.commands import Command

    from tl_mod_forms.handlers.common import Template

NOT_AVAILABLE: Final = "not available"
_RECORD_SQL = text(
    "SELECT id, key, type, scope, voided, status FROM cur_core_record WHERE id = :id"
)
#: The workflow states of a record that is no longer in use (shown as not available).
_RETIRED = frozenset({"Retired"})
_LEVEL_OF_CLASS: Final = {"internal": 0, "restricted": 1}


def _lookup_questions(fields: Sequence[dict[str, Any]]) -> dict[str, str]:
    """Question id -> the record type its lookup names, for every ``record`` question."""
    found: dict[str, str] = {}
    for item in fields:
        if item.get("kind") != "record":
            continue
        lookup = item.get("lookup")
        if isinstance(lookup, dict) and isinstance(lookup.get("record_type"), str):
            found[str(item.get("id"))] = str(lookup["record_type"])
    return found


_FIELDS_SQL = text(f"SELECT form_fields_json FROM {TEMPLATE_TABLE} WHERE id = :id")


def reference_paths(conn: Connection, command: Command) -> frozenset[str]:
    """``answers.<n>.value`` for each answer of ``command`` to a ``record`` question of the
    template it names: those alone may hold a record id (S3b). Read from the template, never from
    the value; an unknown template or question gives no path, and so does a template of an answer
    class the proposer may not read. ``check_lookups`` resolves each. Photo and signature answers
    are never references: a proposal that holds their ids is refused."""
    template_id = getattr(command, "template_id", None)
    if confidentiality.hidden_answer_templates(conn, [str(template_id)]):
        return frozenset()
    stored = conn.execute(_FIELDS_SQL, {"id": template_id}).scalar_one_or_none()
    questions = _lookup_questions(jsonl(stored, []))
    return frozenset(
        f"answers.{n}.value"
        for n, answer in enumerate(getattr(command, "answers", ()))
        if str(answer.get("q")) in questions
    )


def lowest_reader(
    conn: Connection, subject_id: str | None, answer_class: str | None
) -> confidentiality.Viewer | None:
    """The lowest viewer who can read a submission about ``subject_id`` of ``answer_class``: the
    one every reader of it is at least as strong as. ``LOWEST`` for an open one, ``RESTRICTED_ONLY``
    (level 1, never named) for a restricted one. ``None`` when only named accounts read it
    (privileged): their clearances differ and no one of them stands for all (fail closed)."""
    needed = _LEVEL_OF_CLASS.get(answer_class or "internal")
    if needed is None:
        return None
    for viewer in (confidentiality.LOWEST, confidentiality.RESTRICTED_ONLY):
        if viewer.level < needed:
            continue
        if subject_id is None or not confidentiality.is_hidden(conn, subject_id, viewer):
            return viewer
    return None


def _reachable(
    conn: Connection, scope: str, record_type: str, record_id: str, viewer: confidentiality.Viewer
) -> bool:
    """The record is in ``scope``, of ``record_type``, in use and readable by ``viewer``."""
    row = conn.execute(_RECORD_SQL, {"id": record_id}).first()
    if row is None or row.type != record_type or row.scope != scope or bool(row.voided):
        return False
    return not confidentiality.is_hidden(conn, record_id, viewer)


def check_lookups(
    uow: UnitOfWork, cmd: Command, template: Template, answers: Sequence[dict[str, Any]]
) -> None:
    """Refuse (``FormRuleError`` with ``MSG_LOOKUP_UNKNOWN``, the id as given) a ``record``
    answer whose target the submitter or the lowest reader of the submission may not read, that is
    absent, of another type or in another project. The same words for every cause."""
    questions = _lookup_questions(template.fields)
    if not questions:
        return
    conn = uow.conn()
    submitter = confidentiality.current_viewer()
    subject_id = getattr(cmd, "subject_id", None)
    audience = lowest_reader(conn, subject_id, template.answer_class)
    for answer in answers:
        wanted = questions.get(str(answer.get("q")))
        value = answer.get("value")
        if wanted is None or not isinstance(value, str):
            continue
        ok = _reachable(conn, cmd.scope, wanted, value, submitter) and (
            audience is not None and _reachable(conn, cmd.scope, wanted, value, audience)
        )
        if not ok:
            raise FormRuleError(MSG_LOOKUP_UNKNOWN.format(given=value))


def lookup_display(
    conn: Connection,
    viewer: confidentiality.Viewer,
    template_fields: Sequence[dict[str, Any]],
    answers: Sequence[dict[str, Any]],
    scope: str,
) -> dict[str, str]:
    """Question id -> what ``viewer`` is shown for each ``record`` answer: the record's key, or
    ``not available`` (hidden from this viewer, voided, retired, gone, of another type or of a
    project other than the submission's ``scope``)."""
    questions = _lookup_questions(template_fields)
    shown: dict[str, str] = {}
    for answer in answers:
        qid = str(answer.get("q"))
        value = answer.get("value")
        wanted = questions.get(qid)
        if wanted is None or not isinstance(value, str):
            continue
        row = conn.execute(_RECORD_SQL, {"id": value}).first()
        usable = (
            row is not None
            and row.type == wanted
            and row.scope == scope
            and not bool(row.voided)
            and str(row.status or "") not in _RETIRED
            and row.key is not None
            and not confidentiality.is_hidden(conn, value, viewer)
        )
        shown[qid] = str(row.key) if usable and row is not None else NOT_AVAILABLE
    return shown
