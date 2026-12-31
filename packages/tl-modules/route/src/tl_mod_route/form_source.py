"""The form source of a traveler (P2-SITEFORMS S8, decision D16 and Q6 option A).

Forms import neither route nor assign: the step-evidence forms due from a person reach ``my forms``
(leg b) through the one optional method this source has, ``my_rows``, found by ``tl_mod_forms``
with ``getattr`` over ``load_form_sources()``. The source offers no form on a traveler itself:
``binding`` answers ``None`` always, so ``GET /forms/for/<traveler key>`` stays the one 404 it is
for a key that does not exist.

``my_rows(conn, viewer, now, scope)`` answers, for a person who holds ``route.view`` in a project
scope, one row for each step line that is due of a working assignment (Accepted, On the way, On
site) that is theirs or that a crew of theirs holds: a crew assignment reaches each member whose
span of the crew covers the
site day of ``now`` (the first and the last day count; a crew is a set of people, not one
assignee). Each member keeps their own row until they submit it, or the step is recorded:

- the traveler is in the scope, Open or In progress, not voided, and the viewer can read it (the
  class filter is part of the one statement, before the cap and before any count; a hidden
  traveler is missing, not marked);
- the route step has evidence (``evidence.form``, ``version``) and is not yet recorded (its
  effective state is ``not_ready`` or ``ready``);
- the viewer has no submission of that form at that version about the traveler (a draft, a voided
  or a discarded submission does not count; someone else's submission does not either);
- the form has a Published general template at that version (the row opens it by id).

The rows are ``record_id`` (traveler), ``key`` (its number), ``stage`` (the step key),
``form_code``, ``kind`` (``step``) and ``web`` (the fill page with the traveler as the subject).
A line is read for the cap (``MY_ROWS_LIMIT``) in order of traveler key and step key. A route that
cannot be loaded (a retired package, a changed hash) skips that traveler. Nothing here reads a
title, a step text or any record text.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any, Final
from urllib.parse import quote

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality, sitetime
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.forms.types import FormBinding, FormSource

from tl_mod_route import MODULE
from tl_mod_route.errors import RouteRuleError
from tl_mod_route.names import (
    ASSIGNMENT_LINE_TABLE,
    ASSIGNMENT_TABLE,
    ASSIGNMENT_WORKING_STATES,
    CREW_MEMBER_TABLE,
    IN_PROGRESS,
    NOT_READY,
    OPEN,
    READY,
    SUBMISSION_TABLE,
    TEMPLATE_TABLE,
    TRAVELER,
    TRAVELER_TABLE,
    VIEW,
)
from tl_mod_route.readiness import load_row, views_of
from tl_mod_route.route_source import route_of, specs_for, step_def

VIEW_WORD: Final = VIEW
#: The most step lines read for one person (the viewer's filter comes first).
MY_ROWS_LIMIT: Final = 100
MY_ROWS_KIND: Final = "step"
_PROJECT: Final = "project:"
_PUBLISHED: Final = "Published"

_LINES = (
    "SELECT t.id AS traveler_id, tr.key AS traveler_key, l.step_key AS step_key "
    f"FROM {ASSIGNMENT_LINE_TABLE} l JOIN {ASSIGNMENT_TABLE} a ON a.id = l.assignment_id "
    "JOIN cur_core_record ar ON ar.id = a.id "
    f"JOIN {TRAVELER_TABLE} t ON t.id = l.traveler_id JOIN cur_core_record tr ON tr.id = t.id "
    "WHERE (a.assignee_id = :actor OR (a.assignee_kind = 'crew' AND EXISTS ("
    f"SELECT 1 FROM {CREW_MEMBER_TABLE} m WHERE m.crew_id = a.assignee_id AND m.account = :actor "
    "AND m.from_day <= :day AND (m.to_day IS NULL OR m.to_day >= :day)))) "
    "AND a.scope = :scope AND ar.status IN :accepted "
    "AND ar.voided = :no AND l.kind = 'step' AND t.scope = :scope AND tr.voided = :no "
    "AND COALESCE(tr.status, :open) IN (:open, :progress) AND {visible} "
    "ORDER BY tr.key, l.step_key LIMIT :cap"
)
_SUBMITTED = (
    f"SELECT s.subject_id AS subject FROM {SUBMISSION_TABLE} s "
    f"JOIN {TEMPLATE_TABLE} t ON t.id = s.template_id JOIN cur_core_record r ON r.id = s.id "
    "WHERE s.author = :actor AND s.scope = :scope AND t.form_code = :code "
    "AND s.template_version = :version AND s.submitted_on IS NOT NULL AND r.voided = :no "
    "AND COALESCE(r.status, '') NOT IN ('Voided', 'Discarded') AND s.subject_id IN :ids "
    "AND {visible}"
)
_TEMPLATE = text(
    f"SELECT t.id AS id FROM {TEMPLATE_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.form_code = :code AND t.template_version = :version AND r.status = :published "
    "AND r.voided = :no AND t.bound_record_type IS NULL AND t.intake IS NULL "
    "ORDER BY t.id DESC LIMIT 1"
)


def _view_word_held(conn: Connection, actor: str, scope: str) -> bool:
    """Whether ``actor`` holds ``route.view`` in ``scope`` (fail closed)."""
    try:
        return holds_word(
            conn,
            holder_for_actor(conn, actor),
            scope=scope,
            module=MODULE,
            word=normalise_word(VIEW_WORD),
        )
    except Exception:
        return False


def _web(template: str, project: str, key: str) -> str:
    return (
        f"/web/forms/t/{quote(template, safe='')}?project={quote(project, safe='')}"
        f"&subject={quote(key, safe='')}"
    )


class RouteFormSource:
    """The record type ``route.Traveler`` offers no form of its own; it reports the due ones."""

    record_type = TRAVELER
    view_word = VIEW_WORD

    def binding(
        self, conn: Connection, record_id: str, viewer: confidentiality.Viewer, now: datetime
    ) -> FormBinding | None:
        """Always ``None``: a traveler has no form to fill by its key."""
        return None

    def my_rows(
        self, conn: Connection, viewer: confidentiality.Viewer, now: datetime, scope: str
    ) -> list[dict[str, Any]]:
        """The step-evidence forms due from ``viewer`` in ``scope`` (see the module text)."""
        if not viewer.actor.startswith("user:") or not scope.startswith(_PROJECT):
            return []
        if not _view_word_held(conn, viewer.actor, scope):
            return []
        project = scope.removeprefix(_PROJECT)
        day = sitetime.site_day(conn, scope, now).isoformat()
        visible, extra = confidentiality.not_hidden("t.id", viewer)
        statement = text(_LINES.replace("{visible}", visible)).bindparams(
            bindparam("accepted", expanding=True)
        )
        with confidentiality.use_viewer(viewer):
            lines = (
                conn.execute(
                    statement,
                    {
                        "actor": viewer.actor,
                        "scope": scope,
                        "day": day,
                        "accepted": list(ASSIGNMENT_WORKING_STATES),
                        "no": False,
                        "open": OPEN,
                        "progress": IN_PROGRESS,
                        "cap": MY_ROWS_LIMIT,
                        **extra,
                    },
                )
                .mappings()
                .all()
            )
            due = self._due(conn, lines)
            submitted = self._submitted(conn, viewer, scope, due)
            templates: dict[tuple[str, int], str | None] = {}
            rows: list[dict[str, Any]] = []
            for traveler_id, key, step, form, version in due:
                if traveler_id in submitted.get((form, version), frozenset()):
                    continue
                if (form, version) not in templates:
                    found = conn.execute(
                        _TEMPLATE,
                        {"code": form, "version": version, "published": _PUBLISHED, "no": False},
                    ).first()
                    templates[(form, version)] = None if found is None else str(found[0])
                template = templates[(form, version)]
                if template is None:
                    continue
                rows.append(
                    {
                        "record_id": traveler_id,
                        "key": key,
                        "stage": step,
                        "form_code": form,
                        "kind": MY_ROWS_KIND,
                        "web": _web(template, project, key),
                    }
                )
        return rows[:MY_ROWS_LIMIT]

    @staticmethod
    def _due(conn: Connection, lines: Iterable[Any]) -> list[tuple[str, str, str, str, int]]:
        """The lines whose step needs evidence and is not yet recorded: ``(traveler id, key, step
        key, form code, version)``. Each traveler is read once; one whose route cannot be loaded
        is skipped."""
        views: dict[str, dict[str, str] | None] = {}
        routes: dict[str, Any] = {}
        due: list[tuple[str, str, str, str, int]] = []
        for line in lines:
            traveler_id = str(line["traveler_id"])
            if traveler_id not in views:
                views[traveler_id] = None
                traveler = load_row(conn, traveler_id)
                if traveler is not None:
                    try:
                        route = route_of(traveler)
                        included = {str(s["key"]) for s in traveler.steps if s.get("included")}
                        found = views_of(conn, traveler, specs_for(route, included))
                    except RouteRuleError:
                        pass
                    else:
                        routes[traveler_id] = route
                        views[traveler_id] = {v.key: v.state for v in found}
            states = views[traveler_id]
            if states is None:
                continue
            step = str(line["step_key"])
            definition = step_def(routes[traveler_id], step)
            if definition is None or definition.evidence is None:
                continue
            if states.get(step) not in (NOT_READY, READY):
                continue
            due.append(
                (
                    traveler_id,
                    str(line["traveler_key"]),
                    step,
                    str(definition.evidence.form),
                    int(definition.evidence.version),
                )
            )
        return due

    @staticmethod
    def _submitted(
        conn: Connection,
        viewer: confidentiality.Viewer,
        scope: str,
        due: list[tuple[str, str, str, str, int]],
    ) -> dict[tuple[str, int], frozenset[str]]:
        """Per ``(form code, version)``, the travelers the viewer has submitted that form for."""
        found: dict[tuple[str, int], frozenset[str]] = {}
        wanted: dict[tuple[str, int], set[str]] = {}
        for traveler_id, _key, _step, form, version in due:
            wanted.setdefault((form, version), set()).add(traveler_id)
        visible, extra = confidentiality.not_hidden_each("s.id", viewer)
        statement = text(_SUBMITTED.replace("{visible}", visible)).bindparams(
            bindparam("ids", expanding=True)
        )
        for (form, version), ids in sorted(wanted.items()):
            found[(form, version)] = frozenset(
                str(r["subject"])
                for r in conn.execute(
                    statement,
                    {
                        "actor": viewer.actor,
                        "scope": scope,
                        "code": form,
                        "version": version,
                        "no": False,
                        "ids": sorted(ids),
                        **extra,
                    },
                ).mappings()
            )
        return found


def source() -> FormSource:
    """The entry point ``throughline.form_sources`` names for ``route.Traveler``."""
    return RouteFormSource()
