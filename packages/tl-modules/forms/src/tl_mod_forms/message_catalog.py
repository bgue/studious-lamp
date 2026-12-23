"""The forms side of a fill by message (P2-SITEFORMS-S6; ADR-0037 d2; design 5.3, 5.4).

``catalog()`` answers the ``FillCatalog`` seam of ``tl_core.channels.formfill`` for the person a
binding belongs to: ``FORMS`` lists their own ``my_forms`` rows that allow message (at most five),
``FILL`` opens one, ``SAVE`` builds its one ``SaveFormDraft``. It imports no permits, assign or
route code (README D16): a form that names a record (a ``key``), a bound, stage, issue or
revalidation form, an intake template, a form with an answer class or with a required photo,
signature or lookup question, a web-only template and a template that is not Published all answer
the form's web path, and a form the person has no row for is the same answer as one that does not
exist (``Refused("none")``). ``open_form`` never trusts ``links.message`` of a row (it is also true
for an intake template): the template is read again as the viewer and checked in full, and
``reload`` makes the same checks on every message of the fill.

Keyed open (P2-SITEFORMS-S7). A form that is not one of the person's own rows is asked of the form
sources (``tl_core.forms.registry``): a source with ``message_entry(conn, scope, form_code)`` says
whether the code is a request form (``raise``: ``FILL <code>`` raises a record of a kind), a stage
form (``stage``: ``FILL <code> <record key>`` fills the sign-on or hand-back of an existing record,
the key read as the person: hidden is missing) or one only the web fills (``web``). Everything else,
and anything unavailable to the person, is the one ``Refused("none")`` (nothing is written and the
bytes are those of a form that does not exist). The target stored with the fill holds ids and fixed
words only (``formfill.store.TARGET_KEYS``).

Read as the binding's own account. ``today`` is each project's site day at the injected ``now``.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Final
from urllib.parse import quote

from pydantic import ValidationError
from sqlalchemy import Connection, text
from tl_core import confidentiality, sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.queries import find_account
from tl_core.channels.formfill import limits
from tl_core.channels.formfill.catalog import Built, Finish, ListedForm, OpenedForm, Refused
from tl_core.channels.formfill.store import MAX_LIST
from tl_core.channels.notify.send import Bound
from tl_core.forms.message import message_problems
from tl_core.forms.registry import load_form_sources
from tl_core.forms.types import FormBinding
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError, RetryableTransactionError

from tl_mod_forms import bound
from tl_mod_forms.commands import SaveFormDraft, SubmitForm
from tl_mod_forms.errors import FormAnswersError, FormRuleError, FormStateError
from tl_mod_forms.my_forms import MyFormRow, my_forms
from tl_mod_forms.names import DISTRIBUTION_VIEW, PUBLISHED, TEMPLATE_TABLE
from tl_mod_forms.views import json_list, template_detail

_WEB = re.compile(r"/web/forms/t/([A-Za-z0-9]{1,40})\?project=([A-Za-z0-9_.-]{1,64})(?:&|$)")
_SCOPES: Final = 20  # projects read for one list
_ROWS: Final = 100
log = logging.getLogger(__name__)


def _account(conn: Connection, binding: Bound) -> str | None:
    """The actor of the binding's account, or ``None`` when that account is not active."""
    found = conn.execute(
        text("SELECT account FROM cur_channel_binding WHERE id = :i"), {"i": binding.id}
    ).first()
    if found is None:
        return None
    actor = str(found.account)
    held = find_account(conn, username=actor.removeprefix("user:"))
    return actor if held is not None and held.status == "active" else None


def _viewer(conn: Connection, binding: Bound) -> confidentiality.Viewer | None:
    actor = _account(conn, binding)
    if actor is None or not actor.startswith("user:"):
        return None
    return confidentiality.viewer_for_actor(conn, actor)


def _scopes(conn: Connection, viewer: confidentiality.Viewer) -> list[str]:
    visible, extra = confidentiality.not_hidden_each("v.id", viewer)
    found = conn.execute(
        text(
            f"SELECT DISTINCT v.scope FROM {DISTRIBUTION_VIEW} v "
            f"WHERE v.voided = :no AND v.withdrawn_at IS NULL AND {visible} "
            "ORDER BY v.scope"
        ),
        {"no": False, **extra},
    )
    return [str(r.scope) for r in found]


def _own(
    conn: Connection, viewer: confidentiality.Viewer, now: datetime
) -> list[tuple[str, MyFormRow]]:
    """Every row of the viewer's own forms (distributions and drafts), by project, in list order."""
    out: list[tuple[str, MyFormRow]] = []
    scopes = _scopes(conn, viewer)
    left = 0
    for scope in scopes[:_SCOPES]:
        local = sitetime.site_now(conn, scope, now)
        page = my_forms(conn, viewer, local.date(), local, scope=scope, limit=_ROWS)
        left += page.total - len(page.rows)
        out += [
            (scope, r) for r in page.rows if r.kind in ("distribution", "draft") and r.form_code
        ]
    if left or len(scopes) > _SCOPES:  # counts only: no name, key or title
        log.warning(
            "a person's forms by message are cut: %d rows left out, %d of %d projects read",
            left,
            min(len(scopes), _SCOPES),
            len(scopes),
        )
    return out


def _unfit(conn: Connection, fields: list[dict[str, Any]]) -> bool:
    """Whether a message cannot fill ``fields``: the template rules of ``message_problems`` with
    the limits of the settings, and no required lookup question."""
    if message_problems(
        fields,
        answer_class=None,
        max_fields=limits.max_fields(conn),
        max_text_fields=limits.max_text_fields(conn),
    ):
        return True
    return any(f.get("required") is True and f.get("kind") == "record" for f in fields)


def _web_path(template_id: str, scope: str) -> str:
    return f"/web/forms/t/{template_id}?project={scope.removeprefix('project:')}"


def _opened(
    conn: Connection,
    viewer: confidentiality.Viewer,
    template_id: str,
    scope: str,
    code: str,
) -> OpenedForm | None:
    """The template as a form a message can answer, or ``None`` (every check, as the viewer)."""
    detail = template_detail(conn, template_id, viewer=viewer)
    if detail is None:
        return None
    row = detail.row
    if row.state != PUBLISHED or row.bound_record_type is not None or row.intake is not None:
        return None
    if row.answer_class is not None or row.format_version not in (1, 2, 3):
        return None
    held = conn.execute(
        text(f"SELECT channels_json FROM {TEMPLATE_TABLE} WHERE id = :i"), {"i": template_id}
    ).first()
    if held is None or "message" not in json_list(held.channels_json):
        return None
    if _unfit(conn, detail.fields):
        return None
    pin: dict[str, Any] = {
        "template_id": template_id,
        "version": row.version,
        "fmt": row.format_version,
        "scope": scope,
        "code": code,
    }
    return OpenedForm(pin, detail.fields, {}, _web_path(template_id, scope))


_KEY_ROWS = text(
    "SELECT r.id AS id, r.scope AS scope FROM cur_core_record r "
    "WHERE r.key = :key AND r.voided = :no AND "
)
_SEEN_SCOPES = text(
    "SELECT DISTINCT r.scope AS scope FROM cur_core_record r "
    "WHERE r.voided = :no AND r.scope LIKE 'project:%' AND "
)


def _entry(conn: Connection, scope: str, code: str) -> tuple[str, dict[str, str]] | None:
    """``(record type, entry)`` of what a form source says ``FILL <code>`` opens in ``scope``."""
    for record_type, produced in load_form_sources().items():
        asked = getattr(produced, "message_entry", None)
        found = None if asked is None else asked(conn, scope, code)
        if isinstance(found, dict) and found.get("mode") in ("raise", "stage", "web"):
            return record_type, {str(k): str(v) for k, v in found.items()}  # pyright: ignore
    return None


def _record_of(
    conn: Connection, viewer: confidentiality.Viewer, key: str
) -> tuple[str, str] | None:
    """``(id, scope)`` of the one record the viewer can read with this key; hidden, missing and
    ambiguous are all ``None``."""
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    with confidentiality.use_viewer(viewer):
        rows = conn.execute(
            text(f"{_KEY_ROWS.text}{visible} ORDER BY r.id LIMIT 2"),
            {"key": key, "no": False, **extra},
        ).all()
    return (str(rows[0].id), str(rows[0].scope)) if len(rows) == 1 else None


def _seen_scopes(conn: Connection, viewer: confidentiality.Viewer) -> list[str]:
    """Every project the viewer can read a record in, by name (where a raise may be meant). Not
    capped here: the request word is asked first, and two fits end the search."""
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    with confidentiality.use_viewer(viewer):
        rows = conn.execute(
            text(f"{_SEEN_SCOPES.text}{visible} ORDER BY r.scope"),
            {"no": False, **extra},
        )
        return [str(r.scope) for r in rows]


def _as_opened(
    conn: Connection,
    viewer: confidentiality.Viewer,
    binding: FormBinding | None,
    pin_more: dict[str, Any],
    web_path: str,
) -> OpenedForm | None:
    """A keyed binding as a form a message can answer (``None``: unavailable, or not fit). The pin
    names the form and its target by ids and fixed words, so ``reload`` can find it again."""
    if binding is None or not binding.available or binding.template is None:
        return None
    fields = bound.fields_of(conn, binding, viewer)
    if not fields or _unfit(conn, fields):
        return None
    pin: dict[str, Any] = {
        **pin_more,
        "fmt": binding.template.fmt,
        "version": binding.template.version,
        "template_hash": binding.template.content_hash,
    }
    target = {k: v for k, v in pin_more.items() if k in ("mode", "kind", "stage", "record_id")}
    target["command"] = str(binding.command)
    if binding.expected_version is not None:
        target["expected_version"] = binding.expected_version
    return OpenedForm(pin, fields, target, web_path)


def _stage_path(scope: str, key: str, stage: str) -> str:
    project = quote(scope.removeprefix("project:"), safe="")
    return f"/web/forms/for/{quote(key, safe='')}?project={project}&stage={stage}"


def _raise_path(scope: str, command: str) -> str:
    return f"/web/p/{quote(scope.removeprefix('project:'), safe='')}/new/{command}"


def _keyed_binding(
    conn: Connection,
    viewer: confidentiality.Viewer,
    record_type: str,
    pin: dict[str, Any],
    now: datetime,
) -> FormBinding | None:
    """The binding a keyed pin names, as the viewer (``None``: it cannot be had, or the person
    does not hold the command's word in its project: a project where they cannot send is no
    candidate, the same check ``bound`` makes before anything else)."""
    made: FormBinding | None = None
    if pin.get("mode") == "raise":
        made = bound.raise_binding_of(
            conn, record_type, str(pin["kind"]), scope=str(pin["scope"]), now=now, viewer=viewer
        )
    elif pin.get("mode") == "stage":
        made = bound.binding_of(
            conn, str(pin["record_id"]), now=now, viewer=viewer, stage=str(pin["stage"])
        )
        scope = conn.execute(
            text("SELECT scope FROM cur_core_record WHERE id = :i"), {"i": pin["record_id"]}
        ).scalar_one_or_none()
        if scope != pin["scope"]:
            return None
    if made is None:
        return None
    held = bound.holds_command(
        conn, made, actor=viewer.actor, scope=str(pin["scope"]), source="form"
    )
    return made if held else None


def _int(pin: dict[str, Any]) -> int | None:
    v = pin.get("version")
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _keyed_binding_of(
    conn: Connection, viewer: confidentiality.Viewer, pin: dict[str, Any], now: datetime
) -> FormBinding | None:
    """The binding a keyed pin names, if the source still says the code opens the same thing."""
    scope, code = pin.get("scope"), pin.get("code")
    if not isinstance(scope, str) or not isinstance(code, str):
        return None
    found = _entry(conn, scope, code)
    if found is None:
        return None
    record_type, entry = found
    if any(entry.get(k) != pin.get(k) for k in ("mode", "kind", "stage")):
        return None
    return _keyed_binding(conn, viewer, record_type, pin, now)


def _keyed_again(
    conn: Connection, viewer: confidentiality.Viewer, pin: dict[str, Any], now: datetime
) -> OpenedForm | None:
    made = _keyed_binding_of(conn, viewer, pin, now)
    if made is None:
        return None
    scope = str(pin["scope"])
    if pin["mode"] == "raise":
        path = _raise_path(scope, str(made.command))
    else:
        path = _stage_path(scope, made.key, str(pin.get("stage")))
    keep = {k: pin[k] for k in _PIN_KEYS if k in pin}
    opened = _as_opened(conn, viewer, made, keep, path)
    same = opened is not None and all(
        opened.pin.get(k) == pin.get(k) for k in ("fmt", "version", "template_hash")
    )
    return opened if same else None


def _keyed(
    conn: Connection, viewer: confidentiality.Viewer, code: str, key: str | None, now: datetime
) -> OpenedForm | Refused:
    """``FILL <code>`` and ``FILL <code> <key>`` for a form that is not one of the person's rows."""
    if key is None:  # a request form: the one project where it can be raised, else the link
        fits: list[OpenedForm] = []
        for scope in _seen_scopes(conn, viewer):
            found = _entry(conn, scope, code)
            if found is None or found[1]["mode"] != "raise":
                continue
            pin: dict[str, Any] = {"mode": "raise", "kind": found[1]["kind"], "scope": scope}
            pin["code"] = code
            made = _keyed_binding(conn, viewer, found[0], pin, now)
            if made is None:
                continue
            opened = _as_opened(conn, viewer, made, pin, _raise_path(scope, str(made.command)))
            if opened is not None:
                fits.append(opened)
            if len(fits) > 1:  # the cap: one project is named, or none is guessed
                break
        if len(fits) == 1:
            return fits[0]
        # none: the one answer of a form that does not exist; several: no guessing which project
        return Refused("none") if not fits else Refused("link", _MANY)
    record = _record_of(conn, viewer, key)
    if record is None:
        return Refused("none")
    record_id, scope = record
    found = _entry(conn, scope, code)
    if found is None:
        return Refused("none")
    record_type, entry = found
    if entry["mode"] == "web":  # an issue form: the person may read the record, the web fills it
        project = quote(scope.removeprefix("project:"), safe="")
        return Refused("link", f"/web/forms/for/{quote(key, safe='')}?project={project}")
    if entry["mode"] != "stage":
        return Refused("none")
    pin = {"mode": "stage", "stage": entry["stage"], "scope": scope, "code": code}
    pin["record_id"] = record_id
    made = _keyed_binding(conn, viewer, record_type, pin, now)
    opened = _as_opened(conn, viewer, made, pin, _stage_path(scope, key, entry["stage"]))
    return opened if opened is not None else Refused("none")


#: What ``bound.command_of`` and the typed command's own model refuse. Any other error is a bug and
#: is raised (the claim rolls back and it is logged), not read as a permanent silent refusal.
_REFUSED: Final = (
    FormRuleError,
    FormStateError,
    FormAnswersError,
    ForbiddenError,
    RecordNotFoundError,
    ValidationError,
)
_MANY: Final = "/web/forms/my"  # the person's own page, when a request could go to two projects
_PIN_KEYS: Final = ("mode", "kind", "stage", "scope", "code", "record_id")


class MessageCatalog:
    """``FillCatalog`` for general forms; ``finish`` is S7's (``None``: the fill ends in a link)."""

    finish: Finish | None = None

    def listing(self, conn: Connection, binding: Bound, now: datetime) -> list[ListedForm]:
        viewer = _viewer(conn, binding)
        if viewer is None:
            return []
        rows = [(s, r) for s, r in _own(conn, viewer, now) if r.links.message]
        return [ListedForm(str(r.form_code), r.key, r.due_time, s) for s, r in rows][:MAX_LIST]

    def open_form(
        self,
        conn: Connection,
        binding: Bound,
        target: str,
        key: str | None,
        now: datetime,
        row: ListedForm | None = None,
    ) -> OpenedForm | Refused:
        viewer = _viewer(conn, binding)
        if viewer is None:
            return Refused("none")
        mine = [(scope, r) for scope, r in _own(conn, viewer, now) if r.form_code == target]
        if row is not None:  # the row a number meant: that one, or nothing
            mine = [(s, r) for s, r in mine if (s, r.key) == (row.scope, row.key)]
            mine = [(s, r) for s, r in mine if r.links.message]
            if not mine:
                return Refused("none")
        if not mine:  # not one of the person's own rows: a request or stage form of a source
            return _keyed(conn, viewer, target, key, now)
        texted = [(s, r) for s, r in mine if r.links.message]
        if row is None and key is None and len(texted) > 1:
            # which one is meant is the person's choice; rows past the list have only the web
            shown = {r.code for r in self.listing(conn, binding, now)}
            return Refused("list") if target in shown else Refused("link", _MANY)
        scope, own = (texted or mine)[0]
        found = _WEB.match(own.links.web)
        if found is None:
            return Refused("none")
        if key is not None or not own.links.message:
            return Refused("link", own.links.web)
        opened = _opened(conn, viewer, found.group(1), scope, target)
        return opened if opened is not None else Refused("link", own.links.web)

    def reload(
        self, conn: Connection, binding: Bound, pin: dict[str, Any], now: datetime
    ) -> OpenedForm | None:
        viewer = _viewer(conn, binding)
        template_id, scope, code = pin.get("template_id"), pin.get("scope"), pin.get("code")
        if viewer is None:
            return None
        if "mode" in pin:
            return _keyed_again(conn, viewer, pin, now)
        if not all(isinstance(v, str) for v in (template_id, scope, code)):
            return None
        opened = _opened(conn, viewer, str(template_id), str(scope), str(code))
        if opened is None or opened.pin.get("fmt") != pin.get("fmt"):
            return None
        return opened

    def build(
        self,
        conn: Connection,
        binding: Bound,
        pin: dict[str, Any],
        target: dict[str, Any],
        answers: list[dict[str, Any]],
        now: datetime,
    ) -> Built | None:
        actor, viewer = _account(conn, binding), _viewer(conn, binding)
        scope, code = str(pin.get("scope", "")), str(pin.get("code", ""))
        sent = [{"q": a["q"], "value": a["value"], "note": a.get("note")} for a in answers]
        try:
            if actor is None or viewer is None:
                return None
            if "mode" not in pin:  # a general form: SubmitForm of its template
                opened = _opened(conn, viewer, str(pin.get("template_id")), scope, code)
                if opened is None or opened.pin.get("version") != pin.get("version"):
                    return None
                submit = SubmitForm(
                    actor=actor,
                    source="form",
                    scope=scope,
                    template_id=str(pin["template_id"]),
                    answers=sent,
                )
                return Built(submit, None, code, int(opened.pin["version"]))
            made = _keyed_binding_of(conn, viewer, pin, now)
            if made is None:
                return None
            command = bound.command_of(
                conn, made, sent, actor=actor, scope=scope, source="form", viewer=viewer
            )
            record = pin.get("record_id")
            return Built(command, record if isinstance(record, str) else None, code, _int(pin))
        except RetryableTransactionError:
            raise
        except _REFUSED:  # what the checks of ``bound`` refuse: it cannot be sent, no reason kept
            return None

    def save_draft(
        self, conn: Connection, binding: Bound, opened: OpenedForm, answers: list[dict[str, Any]]
    ) -> Command | None:
        actor = _account(conn, binding)
        pin = opened.pin
        if actor is None or opened.target:  # a bound or stage form has a target: not a draft
            return None
        return SaveFormDraft(
            actor=actor,
            source="form",
            scope=str(pin["scope"]),
            template_id=str(pin["template_id"]),
            answers=[{"q": a["q"], "value": a["value"]} for a in answers],
        )


def catalog() -> MessageCatalog:
    """The catalog the caller of ``formfill.bind`` passes in."""
    return MessageCatalog()


__all__ = ["MessageCatalog", "catalog"]
