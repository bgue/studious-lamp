"""The form source of a permit (V3-F1s; the contract is ``tl_core.forms.types``).

An Approved permit offers the precaution list of its kind as a yes/no form; the ticks go to the
module's own ``IssuePermit`` (the word ``permits.issue`` decides, not a forms word), which refuses
a precaution that is not ticked, a missing gas test or a missing isolation with its own rules. A
pure read under the viewer: the hidden test comes first, so a hidden permit answers ``None``
exactly as an absent one does. The template is the issue form of the permit's pinned kind (the
package it was requested against, ``kinds``), pinned by its content hash.

``answers_arg`` is ``precautions``: a client that sends the command itself sends the ids ticked
(answered ``yes``); ``arguments`` does that mapping for the runner (``tl_mod_forms.bound``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.forms import rules
from tl_core.forms.types import FormBinding, FormSource, TemplateRef

from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.kinds import kind_questions, kind_rule
from tl_mod_permits.names import APPROVED, PERMIT, PERMIT_TABLE, REQUESTED, VIEW

VIEW_WORD = VIEW
COMMAND = "IssuePermit"
ANSWERS_ARG = "precautions"
SOURCE_TYPE = "permits.Kind"
REASON_NOT_APPROVED = "not_approved"
TICKED = "yes"
FORMAT = 3  # the issue forms of a package are format 3 (FormDef.format_version)

_ROW = text(
    "SELECT r.version AS version, COALESCE(w.state, :requested) AS state, "
    f"p.permit_kind AS permit_kind, p.kind_package AS kind_package, p.kind_version AS kind_version "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE p.id = :id AND r.type = :type AND r.voided = :no"
)


def questions_of(package: str, version: str, code: str) -> list[dict[str, Any]]:
    """The precaution list of a pinned kind: the questions of its issue form, verbatim (each is a
    required yes or no, and a ``no`` is a fail). Empty when the kind is no longer registered."""
    try:
        return kind_questions(package, version, code)
    except PermitRuleError:
        return []


class PermitFormSource:
    """The form source of ``permits.Permit``."""

    record_type = PERMIT
    view_word = VIEW_WORD

    def binding(
        self, conn: Connection, record_id: str, viewer: confidentiality.Viewer, now: datetime
    ) -> FormBinding | None:
        with confidentiality.use_viewer(viewer):
            if confidentiality.is_hidden(conn, record_id, viewer):
                return None
            row = (
                conn.execute(
                    _ROW, {"id": record_id, "type": PERMIT, "no": False, "requested": REQUESTED}
                )
                .mappings()
                .first()
            )
        if row is None:
            return None
        if str(row["state"]) != APPROVED:
            return FormBinding(
                record_type=PERMIT,
                key=record_id,
                available=False,
                reason=REASON_NOT_APPROVED,
                command=COMMAND,
            )
        package, version, code = (
            str(row["kind_package"]),
            str(row["kind_version"]),
            str(row["permit_kind"]),
        )
        try:
            rule = kind_rule(package, version, code)
            questions = questions_of(package, version, code)
        except PermitRuleError:
            rule, questions = None, []
        if rule is None or not questions:
            return FormBinding(
                record_type=PERMIT,
                key=record_id,
                available=False,
                reason=REASON_NOT_APPROVED,
                command=COMMAND,
            )
        return FormBinding(
            record_type=PERMIT,
            key=record_id,
            template=TemplateRef(
                source_type=SOURCE_TYPE,
                source_id=code,
                version=rule.issue_version,
                fmt=rule.issue_format,
                content_hash=rules.content_hash(questions, fmt=rule.issue_format),
            ),
            available=True,
            command=COMMAND,
            fixed_args={"permit": record_id},
            answers_arg=ANSWERS_ARG,
            expected_version=int(row["version"]),
        )

    # What the one runner that sends a binding (``tl_mod_forms.bound``) asks of a source ---------

    def fields(
        self, conn: Connection, binding: FormBinding, viewer: confidentiality.Viewer
    ) -> list[dict[str, Any]]:
        """The questions the binding's template names: the issue form of the kind the permit is
        pinned to (a package, never a record text)."""
        assert binding.template is not None
        with confidentiality.use_viewer(viewer):
            if confidentiality.is_hidden(conn, binding.key, viewer):
                return []
            row = (
                conn.execute(
                    _ROW, {"id": binding.key, "type": PERMIT, "no": False, "requested": REQUESTED}
                )
                .mappings()
                .first()
            )
        if row is None or str(row["permit_kind"]) != binding.template.source_id:
            return []
        return questions_of(
            str(row["kind_package"]), str(row["kind_version"]), str(row["permit_kind"])
        )

    def problems(self, fields: list[dict[str, Any]], answers: list[dict[str, Any]]) -> list[str]:
        """The generic answer rules of the issue form's format (every precaution answered yes, no
        or na)."""
        return rules.validate_answers(fields, answers, fmt=FORMAT)

    def arguments(self, binding: FormBinding, answers: list[dict[str, Any]]) -> dict[str, Any]:
        """The arguments of ``IssuePermit``: the ids answered ``yes`` are the ticks."""
        args: dict[str, Any] = dict(binding.fixed_args)
        args[ANSWERS_ARG] = [str(a["q"]) for a in answers if a.get("value") == TICKED]
        if binding.expected_version is not None:
            args["expected_version"] = binding.expected_version
        return args


def source() -> FormSource:
    """The entry point ``throughline.form_sources`` names for ``permits.Permit``."""
    return PermitFormSource()
