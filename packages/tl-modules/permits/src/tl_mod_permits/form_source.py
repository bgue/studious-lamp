"""The form source of a permit (V3-F1s; the contract is ``tl_core.forms.types``).

An Approved permit offers the precaution list of its kind as a yes/no form; the ticks go to the
module's own ``IssuePermit`` (the word ``permits.issue`` decides, not a forms word), which refuses
a precaution that is not ticked, a missing gas test or a missing isolation with its own rules. A
pure read under the viewer: the hidden test comes first, so a hidden permit answers ``None``
exactly as an absent one does. The template is the issue form of the permit's pinned kind (the
package it was requested against, ``kinds``), pinned by its content hash.

``answers_arg`` is ``precautions``: a client that sends the command itself sends the ids ticked
(answered ``yes``); ``arguments`` does that mapping for the runner (``tl_mod_forms.bound``).

Stage forms (P2-SITEFORMS S3, decision D16). Forms and permits import each other never, so the
other stages of a permit reach a person through optional methods of this source, found with
``hasattr`` by ``tl_mod_forms.bound`` exactly as ``fields``, ``problems`` and ``arguments`` are:

- ``raise_binding(conn, scope, kind_code, viewer, now)``: the request form of a kind in force, to
  raise a permit with no host record (command ``RequestPermit``; ``key`` is the kind code);
- ``stage_binding(conn, record_id, stage, viewer, now)``: the ``sign_on`` or ``hand_back`` form of
  a permit's pinned kind (commands ``SignOnPermit``, ``HandBackPermit``); ``None`` for a hidden or
  absent permit, a kind with no form for the stage, and (hand-back) a viewer who is not the holder;
- ``message_entry(conn, scope, form_code)``: what a message that names ``form_code`` opens in
  ``scope`` (P2-SITEFORMS S7): ``{"mode": "raise", "kind": <code>}`` for the request form of an
  adopted kind, ``{"mode": "stage", "stage": "sign_on" | "hand_back"}`` for the form a kind names
  for that stage, ``None`` for any other code (an issue form is never one: it is not offered);
- ``claims_form(conn, scope, form_code)``: whether a kind names the code for any stage, in a
  package in force for ``scope`` or in the pinned version of a permit of ``scope`` that is not
  finished and that the current viewer may read; the forms side then refuses it as a general form;
- ``my_rows(conn, viewer, now, scope)``: the stage forms due to the viewer (the key set below).

``my_rows`` row keys (a convention, pinned by a test; ``tl_mod_forms`` T-myc reads it from every
source that has the method): ``record_id`` (the permit), ``key`` (its number), ``stage``
(``sign_on`` or ``hand_back``), ``form_code`` (the kind's stage form), ``kind`` (always
``permit_stage``). The viewer's filter is applied before the cap of 100 rows and before any count.

``arguments`` reads the command off the binding. A binding carries what ``arguments`` and ``fields``
need, with no clock and no scope of their own, in ``fixed_args["_context"]`` (the form code, the
package and version the kind is read from, and for a request the two dates each ``window`` choice
means); ``arguments`` drops it before the command is built.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality, sitetime
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.forms import rules
from tl_core.forms.types import FormBinding, FormSource, TemplateRef
from tl_core.schema_provider import get_provider
from tl_core.workflow.provider import get_workflows

from tl_mod_permits import MODULE
from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.guards import NEEDS, as_time
from tl_mod_permits.kinds import (
    StageForm,
    adopted_kinds,
    kind_questions,
    kind_rule,
    stage_form,
    stage_form_codes,
)
from tl_mod_permits.names import (
    ACTIVE,
    APPROVED,
    LAPSED,
    PERMIT,
    PERMIT_TABLE,
    REQUESTED,
    VIEW,
)
from tl_mod_permits.rules import effective_state
from tl_mod_permits.shifts import shift_bounds

VIEW_WORD = VIEW
COMMAND = "IssuePermit"
ANSWERS_ARG = "precautions"
SOURCE_TYPE = "permits.Kind"
REASON_NOT_APPROVED = "not_approved"
ANSWERS_ARG_STAGE = "answers"
REASON_NOT_ACTIVE = "not_active"
REASON_ALREADY_SIGNED_ON = "already_signed_on"
RAISE_COMMAND = "RequestPermit"
SIGN_ON_COMMAND = "SignOnPermit"
HAND_BACK_COMMAND = "HandBackPermit"
#: The stage of each stage-form command, and the form it answers.
STAGE_OF: Final = {SIGN_ON_COMMAND: "sign_on", HAND_BACK_COMMAND: "hand_back"}
COMMAND_OF: Final = {"sign_on": SIGN_ON_COMMAND, "hand_back": HAND_BACK_COMMAND}
#: The ids of a request form that go to typed fields of ``RequestPermit`` (``handlers.permit``).
RESERVED_REQUEST: Final = ("for_record", "area", "work", "window")
CONTEXT = "_context"
MY_ROWS_KIND = "permit_stage"
#: The commands of an existing permit that take a stage form (the request makes the permit).
_STAGE_FORM_COMMANDS: Final = ("IssuePermit", "SignOnPermit", "HandBackPermit")
#: The most rows ``my_rows`` returns, after the viewer's filter.
MY_ROWS_LIMIT = 100
TICKED = "yes"
FORMAT = 3  # the issue forms of a package are format 3 (FormDef.format_version)

_ROW = text(
    "SELECT r.version AS version, COALESCE(w.state, :requested) AS state, "
    f"p.permit_kind AS permit_kind, p.kind_package AS kind_package, p.kind_version AS kind_version "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE p.id = :id AND r.type = :type AND r.voided = :no"
)


_STAGE_ROW = text(
    "SELECT r.version AS version, r.scope AS scope, COALESCE(w.state, :requested) AS state, "
    "p.permit_kind AS permit_kind, p.kind_package AS kind_package, "
    "p.kind_version AS kind_version, p.requested_by AS requested_by, p.holder AS holder, "
    "p.valid_until AS valid_until, p.signons_json AS signons_json "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE p.id = :id AND r.type = :type AND r.voided = :no"
)
_LIVE_ROWS = (
    "SELECT r.id AS id, r.key AS key, r.scope AS scope, COALESCE(w.state, :requested) AS state, "
    "p.permit_kind AS permit_kind, p.kind_package AS kind_package, "
    "p.kind_version AS kind_version, p.requested_by AS requested_by, p.holder AS holder, "
    "p.valid_until AS valid_until, p.signons_json AS signons_json "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE p.scope = :scope AND r.type = :type AND r.voided = :no AND w.state = :active AND "
)


_PINNED = (
    "SELECT DISTINCT p.kind_package AS kind_package, p.kind_version AS kind_version "
    f"FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    "LEFT JOIN cur_workflow_state w ON w.record_id = p.id "
    "WHERE r.scope = :scope AND r.type = :type AND r.voided = :no "
    "AND COALESCE(w.state, :requested) IN :states AND "
)


def unfinished_states(scope: str) -> frozenset[str]:
    """The states from which a permit can still take a stage form: those a stage command takes,
    and every state the permit workflow of ``scope`` leads from to one of them."""
    states = {state for command in _STAGE_FORM_COMMANDS for state in NEEDS[command]}
    found = get_workflows().find(PERMIT, scope)
    moves = [] if found is None else found.transitions
    while more := {s for m in moves if m.to in states for s in m.from_states} - states:
        states |= more
    return frozenset(states)


def _view_word_held(conn: Connection, actor: str, scope: str) -> bool:
    """Whether ``actor`` holds ``permits.view`` in ``scope`` (fail closed)."""
    if not actor:
        return False
    try:
        return holds_word(
            conn,
            holder_for_actor(conn, actor),
            scope=scope,
            module=MODULE,
            word=normalise_word(VIEW),
        )
    except Exception:
        return False


def _signed_this_shift(stored: Any, person: str, start: datetime) -> bool:
    """Whether ``person`` has a sign-on for the shift that began at ``start``."""
    items = json.loads(stored) if isinstance(stored, str) else (stored or [])
    return any(i["person"] == person and as_time(i["shift"]) == start for i in items)


def _channels_of(package: str, version: str, form_code: str) -> list[str]:
    """The channels the package lists for its form ``form_code`` (``[]`` when it cannot be read)."""
    found = getattr(get_provider(), "registry", None)
    registry = None if found is None else found()
    if registry is None:
        return []
    try:
        doc = registry.get(package, version)
    except Exception:  # a package no longer registered: no channel
        return []
    return next((list(f.channels) for f in doc.forms if f.form_code == form_code), [])


def _ref(code: str, form: StageForm) -> TemplateRef:
    return TemplateRef(
        source_type=SOURCE_TYPE,
        source_id=f"{code}:{form.stage}",
        version=form.version,
        fmt=form.format_version,
        content_hash=form.template_hash,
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
        if binding.command == RAISE_COMMAND:
            return self._raise_fields(binding)
        if binding.command in STAGE_OF:
            return self._stage_fields(conn, binding, viewer)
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
        """The arguments of the binding's command. ``IssuePermit``: the ids answered ``yes`` are the
        ticks. ``RequestPermit``, ``SignOnPermit`` and ``HandBackPermit``: the reserved answers go
        to the typed fields, the others to ``answers``, with the pin of the form."""
        if binding.command == RAISE_COMMAND:
            return self._raise_arguments(binding, answers)
        if binding.command in STAGE_OF:
            return self._stage_arguments(binding, answers)
        args: dict[str, Any] = dict(binding.fixed_args)
        args[ANSWERS_ARG] = [str(a["q"]) for a in answers if a.get("value") == TICKED]
        if binding.expected_version is not None:
            args["expected_version"] = binding.expected_version
        return args

    # The other stages of a permit: optional methods ``tl_mod_forms.bound`` finds by name --------

    def raise_binding(
        self,
        conn: Connection,
        scope: str,
        kind_code: str,
        viewer: confidentiality.Viewer,
        now: datetime,
    ) -> FormBinding | None:
        """The request form of kind ``kind_code`` in force for ``scope``, to raise a permit with no
        host record; ``None`` for a kind not in force, a kind with no request form, or a viewer who
        cannot be named. The person must hold ``permits.request`` (``bound`` checks it, as for any
        command). ``holder`` is the requesting actor (decision D1)."""
        if not viewer.actor or not scope.startswith("project:"):
            return None
        kind = next((k for k in adopted_kinds(scope) if k.code == kind_code), None)
        if kind is None:
            return None
        try:
            form = stage_form(kind.package, kind.version, kind.code, "request")
        except PermitRuleError:
            return None
        if form is None:
            return None
        # a date names the shifts that start on it: at 02:00 this shift began yesterday
        began, ends = shift_bounds(conn, scope, now)
        this_shift = sitetime.site_day(conn, scope, began).isoformat()
        next_shift = sitetime.site_day(conn, scope, ends).isoformat()
        return FormBinding(
            record_type=PERMIT,
            key=kind.code,
            template=_ref(kind.code, form),
            available=True,
            command=RAISE_COMMAND,
            fixed_args={
                "permit_kind": kind.code,
                "holder": viewer.actor,
                CONTEXT: {
                    "form_code": form.form_code,
                    "package": kind.package,
                    "version": kind.version,
                    "window": {
                        "this_shift": [this_shift, this_shift],
                        "next_shift": [next_shift, next_shift],
                    },
                },
            },
            answers_arg=ANSWERS_ARG_STAGE,
        )

    def message_entry(self, conn: Connection, scope: str, form_code: str) -> dict[str, str] | None:
        """What ``FILL <form_code>`` opens in ``scope``: the raise of the kind whose request form
        it is (only a request form that lists ``message`` among its channels), the sign-on or
        hand-back stage a kind names, or the issue form (mode ``web``: it is never filled by
        message, and the person is sent the link). The kinds are those in force for ``scope``;
        nothing about a person or a record is read here."""
        if not scope.startswith("project:"):
            return None
        for kind in adopted_kinds(scope):
            for stage in ("request", "issue", "sign_on", "hand_back"):
                try:
                    form = stage_form(kind.package, kind.version, kind.code, stage)
                except PermitRuleError:
                    continue
                if form is None or form.form_code != form_code:
                    continue
                if stage == "issue":
                    return {"mode": "web", "stage": stage}
                if stage != "request":
                    return {"mode": "stage", "stage": stage}
                if "message" in _channels_of(kind.package, kind.version, form_code):
                    return {"mode": "raise", "kind": kind.code}
        return None

    def claims_form(self, conn: Connection, scope: str, form_code: str) -> bool:
        """Whether ``form_code`` is a stage form of a kind of ``scope``: of a package in force, or
        of the version a permit that is not finished is pinned to (``stage_form_codes``)."""
        if not scope.startswith("project:"):
            return False
        # a permit hidden from the caller counts as no permit: its pin claims nothing for them
        visible, extra = confidentiality.not_hidden("r.id", confidentiality.current_viewer())
        statement = text(f"{_PINNED}{visible}").bindparams(bindparam("states", expanding=True))
        params = {
            "scope": scope,
            "type": PERMIT,
            "no": False,
            "requested": REQUESTED,
            "states": sorted(unfinished_states(scope)),
            **extra,
        }
        rows = conn.execute(statement, params)
        pinned = [(str(r.kind_package), str(r.kind_version)) for r in rows]
        return form_code in stage_form_codes(scope, pinned)

    def stage_binding(
        self,
        conn: Connection,
        record_id: str,
        stage: str,
        viewer: confidentiality.Viewer,
        now: datetime,
    ) -> FormBinding | None:
        """The ``sign_on`` or ``hand_back`` form of a permit. ``None`` for a hidden or absent
        permit (the hidden test comes first), a stage the permit's kind names no form for, and a
        hand-back asked by someone who is not the holder. ``available=False`` with ``not_active``
        when the state does not take the command, ``already_signed_on`` when the viewer signed on
        this shift."""
        command = COMMAND_OF.get(stage)
        if command is None:
            return None
        with confidentiality.use_viewer(viewer):
            if confidentiality.is_hidden(conn, record_id, viewer):
                return None
            row = (
                conn.execute(
                    _STAGE_ROW,
                    {"id": record_id, "type": PERMIT, "no": False, "requested": REQUESTED},
                )
                .mappings()
                .first()
            )
        if row is None:
            return None
        package, version, code = (
            str(row["kind_package"]),
            str(row["kind_version"]),
            str(row["permit_kind"]),
        )
        try:
            form = stage_form(package, version, code, stage)
        except PermitRuleError:
            return None
        if form is None:
            return None
        if stage == "hand_back" and viewer.actor not in (row["requested_by"], row["holder"]):
            return None
        until = None if row["valid_until"] is None else as_time(row["valid_until"])
        state = effective_state(str(row["state"]), until, now)
        reason = None
        if state not in NEEDS[command]:
            reason = REASON_NOT_ACTIVE
        elif stage == "sign_on" and _signed_this_shift(
            row["signons_json"], viewer.actor, shift_bounds(conn, str(row["scope"]), now)[0]
        ):
            reason = REASON_ALREADY_SIGNED_ON
        if reason is not None:
            return FormBinding(
                record_type=PERMIT,
                key=record_id,
                available=False,
                reason=reason,
                command=command,
            )
        return FormBinding(
            record_type=PERMIT,
            key=record_id,
            template=_ref(code, form),
            available=True,
            command=command,
            fixed_args={
                "permit": record_id,
                CONTEXT: {"form_code": form.form_code, "package": package, "version": version},
            },
            answers_arg=ANSWERS_ARG_STAGE,
        )

    def my_rows(
        self, conn: Connection, viewer: confidentiality.Viewer, now: datetime, scope: str
    ) -> list[dict[str, Any]]:
        """The stage forms due to ``viewer`` in ``scope``: a sign-on for each Active permit whose
        kind names a sign-on form and that the viewer has not signed on this shift, a hand-back
        for each Active or Lapsed permit the viewer holds whose kind names a hand-back form. The
        viewer's filter is applied before the cap (``MY_ROWS_LIMIT``), ordered by key then stage;
        the rows carry ``record_id``, ``key``, ``stage``, ``form_code`` and ``kind``."""
        if not viewer.actor or not scope.startswith("project:"):
            return []
        if not _view_word_held(conn, viewer.actor, scope):
            return []
        visible, extra = confidentiality.not_hidden("r.id", viewer)
        with confidentiality.use_viewer(viewer):
            raws = (
                conn.execute(
                    text(f"{_LIVE_ROWS}{visible} ORDER BY r.key, r.id"),
                    {
                        "scope": scope,
                        "type": PERMIT,
                        "no": False,
                        "requested": REQUESTED,
                        "active": ACTIVE,
                        **extra,
                    },
                )
                .mappings()
                .all()
            )
        start = shift_bounds(conn, scope, now)[0]
        forms: dict[tuple[str, str, str, str], StageForm | None] = {}

        def form_of(raw: Any, stage: str) -> StageForm | None:
            ident = (str(raw["kind_package"]), str(raw["kind_version"]), str(raw["permit_kind"]))
            if (*ident, stage) not in forms:
                try:
                    forms[(*ident, stage)] = stage_form(*ident, stage)
                except PermitRuleError:
                    forms[(*ident, stage)] = None
            return forms[(*ident, stage)]

        due: list[dict[str, Any]] = []
        for raw in raws:
            until = None if raw["valid_until"] is None else as_time(raw["valid_until"])
            state = effective_state(str(raw["state"]), until, now)
            sign_on = form_of(raw, "sign_on")
            if (
                state == ACTIVE
                and sign_on is not None
                and not _signed_this_shift(raw["signons_json"], viewer.actor, start)
            ):
                due.append(_due(raw, sign_on))
            hand_back = form_of(raw, "hand_back")
            if (
                state in (ACTIVE, LAPSED)
                and hand_back is not None
                and viewer.actor in (raw["requested_by"], raw["holder"])
            ):
                due.append(_due(raw, hand_back))
        due.sort(key=lambda row: (row["key"], row["stage"]))
        return due[:MY_ROWS_LIMIT]

    # Helpers of the three stage bindings ---------------------------------------------------------

    @staticmethod
    def _raise_fields(binding: FormBinding) -> list[dict[str, Any]]:
        """The questions of the request form a raise binding names (read from the package and
        version it carries; refused as empty when the form is no longer the one it hashed)."""
        context = binding.fixed_args.get(CONTEXT, {})
        code = str(binding.fixed_args.get("permit_kind", ""))
        return PermitFormSource._fields_of(
            str(context.get("package", "")),
            str(context.get("version", "")),
            code,
            "request",
            binding,
        )

    def _stage_fields(
        self, conn: Connection, binding: FormBinding, viewer: confidentiality.Viewer
    ) -> list[dict[str, Any]]:
        """The questions of the sign-on or hand-back form of the permit ``binding.key``."""
        with confidentiality.use_viewer(viewer):
            if confidentiality.is_hidden(conn, binding.key, viewer):
                return []
            row = (
                conn.execute(
                    _STAGE_ROW,
                    {"id": binding.key, "type": PERMIT, "no": False, "requested": REQUESTED},
                )
                .mappings()
                .first()
            )
        if row is None:
            return []
        return self._fields_of(
            str(row["kind_package"]),
            str(row["kind_version"]),
            str(row["permit_kind"]),
            STAGE_OF[str(binding.command)],
            binding,
        )

    @staticmethod
    def _fields_of(
        package: str, version: str, code: str, stage: str, binding: FormBinding
    ) -> list[dict[str, Any]]:
        try:
            form = stage_form(package, version, code, stage)
        except PermitRuleError:
            return []
        if form is None or binding.template is None:
            return []
        if (form.version, form.template_hash) != (
            binding.template.version,
            binding.template.content_hash,
        ):
            return []
        return [dict(f) for f in form.fields]

    @staticmethod
    def _pin(binding: FormBinding) -> dict[str, Any]:
        assert binding.template is not None
        context = binding.fixed_args.get(CONTEXT, {})
        return {
            "form_code": context.get("form_code"),
            "version": binding.template.version,
            "template_hash": binding.template.content_hash,
        }

    @staticmethod
    def _raise_arguments(binding: FormBinding, answers: list[dict[str, Any]]) -> dict[str, Any]:
        """``RequestPermit``: ``for_record`` is ``for_record_id``, ``area`` the area and the
        location, ``work`` the description, ``window`` the two dates of the choice (read off the
        binding: nothing here reads a clock); the other answers go to ``answers``."""
        args = {k: v for k, v in binding.fixed_args.items() if k != CONTEXT}
        context = binding.fixed_args.get(CONTEXT, {})
        given = {str(a["q"]): a.get("value") for a in answers}
        if given.get("for_record") is not None:
            args["for_record_id"] = given["for_record"]
        if "area" in given:
            args["area"] = args["location_text"] = given["area"]
        if "work" in given:
            args["work_description"] = given["work"]
        window = context.get("window", {}).get(given.get("window"))
        if window is not None:
            args["needed_from"], args["needed_until"] = window
        args[ANSWERS_ARG_STAGE] = _normalised(a for a in answers if a["q"] not in RESERVED_REQUEST)
        args["request_pin"] = PermitFormSource._pin(binding)
        return args

    @staticmethod
    def _stage_arguments(binding: FormBinding, answers: list[dict[str, Any]]) -> dict[str, Any]:
        """``SignOnPermit``: every answer to ``answers``. ``HandBackPermit``: ``note`` to
        ``handback_note``, the rest to ``answers``. Both carry the pin of the form."""
        args = {k: v for k, v in binding.fixed_args.items() if k != CONTEXT}
        args["form_pin"] = PermitFormSource._pin(binding)
        if binding.command == HAND_BACK_COMMAND:
            for a in answers:
                if a["q"] == "note":
                    args["handback_note"] = a.get("value")
            rest = (a for a in answers if a["q"] != "note")
            args[ANSWERS_ARG_STAGE] = _normalised(rest)
        else:
            args[ANSWERS_ARG_STAGE] = _normalised(answers)
        return args


def _normalised(answers: Any) -> list[dict[str, Any]]:
    """Answers as ``{q, value, note}``."""
    return [{"q": a["q"], "value": a.get("value"), "note": a.get("note")} for a in answers]


def _due(raw: Any, form: StageForm) -> dict[str, Any]:
    return {
        "record_id": str(raw["id"]),
        "key": str(raw["key"]),
        "stage": form.stage,
        "form_code": form.form_code,
        "kind": MY_ROWS_KIND,
    }


def source() -> FormSource:
    """The entry point ``throughline.form_sources`` names for ``permits.Permit``."""
    return PermitFormSource()
