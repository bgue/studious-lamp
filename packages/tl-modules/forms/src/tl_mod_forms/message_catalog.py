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

Read as the binding's own account. ``today`` is the UTC date of the injected ``now``.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.channels.formfill.catalog import Finish, ListedForm, OpenedForm, Refused
from tl_core.channels.formfill.store import MAX_LIST
from tl_core.channels.notify.send import Bound
from tl_core.forms.message import message_problems
from tl_core.services.commands import Command

from tl_mod_forms.commands import SaveFormDraft
from tl_mod_forms.my_forms import MyFormRow, my_forms
from tl_mod_forms.names import DISTRIBUTION_VIEW, PUBLISHED, TEMPLATE_TABLE
from tl_mod_forms.views import json_list, template_detail

_WEB = re.compile(r"/web/forms/t/([A-Za-z0-9]{1,40})\?project=([A-Za-z0-9_.-]{1,64})(?:&|$)")
_SCOPES: Final = 20  # projects read for one list
_ROWS: Final = 100


def _account(conn: Connection, binding: Bound) -> str | None:
    found = conn.execute(
        text("SELECT account FROM cur_channel_binding WHERE id = :i"), {"i": binding.id}
    ).first()
    return None if found is None else str(found.account)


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
            "ORDER BY v.scope LIMIT :cap"
        ),
        {"no": False, "cap": _SCOPES, **extra},
    )
    return [str(r.scope) for r in found]


def _own(
    conn: Connection, viewer: confidentiality.Viewer, now: datetime
) -> list[tuple[str, MyFormRow]]:
    """Every row of the viewer's own forms (distributions and drafts), by project, in list order."""
    out: list[tuple[str, MyFormRow]] = []
    for scope in _scopes(conn, viewer):
        page = my_forms(conn, viewer, now.date(), now, scope=scope, limit=_ROWS)
        out += [
            (scope, r) for r in page.rows if r.kind in ("distribution", "draft") and r.form_code
        ]
    return out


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
    if message_problems(detail.fields, answer_class=None):
        return None
    if any(f.get("required") is True and f.get("kind") == "record" for f in detail.fields):
        return None
    pin: dict[str, Any] = {
        "template_id": template_id,
        "version": row.version,
        "fmt": row.format_version,
        "scope": scope,
        "code": code,
    }
    return OpenedForm(pin, detail.fields, {}, _web_path(template_id, scope))


class MessageCatalog:
    """``FillCatalog`` for general forms; ``finish`` is S7's (``None``: the fill ends in a link)."""

    finish: Finish | None = None

    def listing(self, conn: Connection, binding: Bound, now: datetime) -> list[ListedForm]:
        viewer = _viewer(conn, binding)
        if viewer is None:
            return []
        rows = [r for _, r in _own(conn, viewer, now) if r.links.message]
        return [ListedForm(str(r.form_code), r.key, r.due_time) for r in rows][:MAX_LIST]

    def open_form(
        self, conn: Connection, binding: Bound, target: str, key: str | None, now: datetime
    ) -> OpenedForm | Refused:
        viewer = _viewer(conn, binding)
        if viewer is None:
            return Refused("none")
        mine = [(scope, r) for scope, r in _own(conn, viewer, now) if r.form_code == target]
        if not mine:
            return Refused("none")
        scope, row = mine[0]
        found = _WEB.match(row.links.web)
        if found is None:
            return Refused("none")
        if key is not None or not row.links.message:
            return Refused("link", row.links.web)
        opened = _opened(conn, viewer, found.group(1), scope, target)
        return opened if opened is not None else Refused("link", row.links.web)

    def reload(
        self, conn: Connection, binding: Bound, pin: dict[str, Any], now: datetime
    ) -> OpenedForm | None:
        viewer = _viewer(conn, binding)
        template_id, scope, code = pin.get("template_id"), pin.get("scope"), pin.get("code")
        if viewer is None or not all(isinstance(v, str) for v in (template_id, scope, code)):
            return None
        opened = _opened(conn, viewer, str(template_id), str(scope), str(code))
        if opened is None or opened.pin.get("fmt") != pin.get("fmt"):
            return None
        return opened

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
