"""My forms: what is due from one person, in one read (ADR-0080 decision 2; design 4.3).

``my_forms`` is the union of (a) the distributions whose audience holds the viewer, active today
and not yet submitted by them in the period, (b) and (c) the rows each registered form source
reports through its optional ``my_rows`` (the step-evidence forms of open assignments, the permit
stages), and (d) the viewer's own drafts, in that order. A source's rows come already filtered by
the viewer; this module adds nothing to that filter and reads no record text.

Read as the given viewer and filtered before any limit and count: a row is in ``total`` only if the
viewer would be shown it. ``today`` and ``now`` come in, as the site's day and site time
(``tl_core.sitetime``); nothing here reads the clock (L-P1-UX-3).
The period of a distribution is the day of ``today`` (``daily``), the shift that holds ``now``
(``each_shift``, from the settings ``permits.shift_start`` and ``permits.shift_hours``) or all time
(``once``). A person has submitted it when they submitted any version of the form code in the period
(matched by ``form_code``, L-P2-RT1-7). The function closes itself to a viewer who is not a person.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final, Literal
from urllib.parse import quote

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality, sitetime
from tl_core.auth.queries import list_accounts
from tl_core.forms.registry import load_form_sources
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of

from tl_mod_forms.audience import resolve_audience
from tl_mod_forms.names import (
    DISTRIBUTION_VIEW,
    DRAFT,
    PUBLISHED,
    SUBMISSION_VIEW,
    TEMPLATE_TABLE,
)
from tl_mod_forms.views import MAX_LIMIT, MIN_LIMIT, Page, json_list

#: The settings that say where a shift starts and how long it lasts (read as ``permits`` does).
SHIFT_START: Final = "permits.shift_start"
SHIFT_HOURS: Final = "permits.shift_hours"
Kind = Literal["distribution", "step", "draft"]
_ROW_LIMIT: Final = 1000
_BATCH: Final = 1000  # distributions read per query while looking for the viewer's own
_DAY = timedelta(days=1)
_SOURCE_ROW_LIMIT: Final = 1000  # source rows kept in all, across every form source
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class MyFormLinks:
    """Where the row opens: the web path, and whether the form may also be sent by message."""

    web: str
    message: bool


@dataclass(frozen=True)
class MyFormRow:
    """One thing due from the viewer. ``label`` is the controller's heading (a distribution), the
    form's title (a draft) or a record key (a step); never text from a record the viewer cannot
    read. ``key`` is the record key of a distribution; a draft has none."""

    kind: Kind
    form_code: str | None
    label: str
    due_time: str | None
    links: MyFormLinks
    key: str | None = None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _moment(value: Any) -> datetime:
    """An event's ``recorded_at`` as an aware datetime (SQLite text, Postgres datetime)."""
    if isinstance(value, datetime):
        return _aware(value)
    return _aware(datetime.fromisoformat(str(value).replace("Z", "+00:00")))


def shift_window(now: datetime, start: str, hours: int) -> tuple[datetime, datetime]:
    """The shift that holds ``now`` as ``[begin, end)``, on the wall clock of ``now``'s zone and
    in that zone: blocks of ``hours`` counted from the latest
    ``start`` (``HH:MM``) at or before ``now``; the last block before the next start is cut short
    when ``hours`` does not divide 24 (the rule ``permits`` applies to a permit's validity)."""
    now = _aware(now)
    hour, minute = (int(part) for part in start.split(":"))
    block = timedelta(hours=hours)

    def on_the_wall(wall: datetime) -> tuple[datetime, datetime]:
        day_start = wall.replace(hour=hour, minute=minute, second=0, microsecond=0)
        anchor = day_start if wall >= day_start else day_start - _DAY
        begin = anchor + (wall - anchor) // block * block
        return begin, min(begin + block, anchor + _DAY)

    begin, end = sitetime.wall_block(now, on_the_wall)
    return begin.astimezone(now.tzinfo), end.astimezone(now.tzinfo)


def period_of(
    cadence: str, today: date, now: datetime, shift_start: str, shift_hours: int
) -> tuple[datetime, datetime] | None:
    """The window a submission counts in: the day, the shift, or ``None`` (``once``: ever)."""
    if cadence == "once":
        return None
    zone = _aware(now).tzinfo
    if cadence == "daily":
        begin = datetime.combine(today, time.min, tzinfo=zone)
        return begin, begin + _DAY
    return shift_window(now, shift_start, shift_hours)


def _submitted_at(
    conn: Connection, viewer: confidentiality.Viewer, codes: Sequence[str], scope: str
) -> dict[str, list[datetime]]:
    """When the viewer submitted each form code (any version), in ``scope``, under their viewer. A
    voided or discarded submission is not a submission."""
    if not codes:
        return {}
    visible, extra = confidentiality.not_hidden_each("s.id", viewer)
    statement = text(
        "SELECT t.form_code AS code, e.recorded_at AS at "
        f"FROM {SUBMISSION_VIEW} s JOIN {TEMPLATE_TABLE} t ON t.id = s.template_id "
        "JOIN events e ON e.stream_id = s.id AND e.event_type = 'Submission.Submitted' "
        "WHERE s.scope = :scope AND s.author = :actor AND s.voided = :no "
        "AND COALESCE(s.status, :draft) NOT IN ('Voided', 'Discarded') "
        f"AND t.form_code IN :codes AND {visible}"
    ).bindparams(bindparam("codes", expanding=True))
    found: dict[str, list[datetime]] = {}
    params = {
        "scope": scope,
        "actor": viewer.actor,
        "no": False,
        "draft": DRAFT,
        "codes": list(codes),
        **extra,
    }
    for row in conn.execute(statement, params):
        found.setdefault(str(row.code), []).append(_moment(row.at))
    return found


def _newest_published(
    conn: Connection, codes: Sequence[str]
) -> dict[str, list[tuple[int, str, bool]]]:
    """Per form code, the Published general versions newest first: ``(version, id, message)``."""
    if not codes:
        return {}
    statement = text(
        "SELECT t.form_code AS code, t.template_version AS version, t.id AS id, "
        "t.channels_json AS channels, t.bound_record_type AS bound, t.intake AS intake "
        f"FROM {TEMPLATE_TABLE} t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code IN :codes AND r.status = :published AND r.voided = :no "
        "ORDER BY t.form_code, t.template_version DESC"
    ).bindparams(bindparam("codes", expanding=True))
    found: dict[str, list[tuple[int, str, bool]]] = {}
    for row in conn.execute(statement, {"codes": list(codes), "published": PUBLISHED, "no": False}):
        if row.bound is not None or row.intake is not None:
            continue
        channels = [c for c in json_list(row.channels) if isinstance(c, str)]
        found.setdefault(str(row.code), []).append(
            (int(row.version), str(row.id), "message" in channels)
        )
    return found


def _web_path(template_id: str, scope: str, draft: str | None = None) -> str:
    project = scope.removeprefix("project:")
    extra = "" if draft is None else f"&draft={draft}"
    return f"/web/forms/t/{template_id}?project={project}{extra}"


def _distribution_rows(
    conn: Connection,
    viewer: confidentiality.Viewer,
    scope: str,
    today: date,
    now: datetime,
) -> list[MyFormRow]:
    visible, extra = confidentiality.not_hidden_each("v.id", viewer)
    day = today.isoformat()
    statement = text(
        "SELECT v.key, v.form_code, v.version_policy, v.audience_json, v.cadence, v.due_time, "
        f"v.surfaces_json, v.heading FROM {DISTRIBUTION_VIEW} v "
        "WHERE v.scope = :scope AND v.voided = :no AND v.withdrawn_at IS NULL "
        "AND v.active_from <= :day AND (v.active_until IS NULL OR v.active_until >= :day) "
        f"AND {visible} ORDER BY v.due_time IS NULL, v.due_time, v.heading, v.key "
        "LIMIT :cap OFFSET :skip"
    )
    me = viewer.actor.removeprefix("user:")
    # the account list is read once for the request, not once per distribution
    accounts = list_accounts(conn)
    # the cap bounds the rows that name the viewer, not the rows read: the audience is decided
    # before the cap, in batches, so a distribution late in the order is still found
    mine: list[Any] = []
    skip = 0
    while len(mine) < _ROW_LIMIT:
        batch = conn.execute(
            statement,
            {"scope": scope, "no": False, "day": day, "cap": _BATCH, "skip": skip, **extra},
        ).all()
        for c in batch:
            if me in resolve_audience(
                conn, json_list(c.audience_json), scope, only={me}, accounts=accounts
            ):
                mine.append(c)
                if len(mine) == _ROW_LIMIT:
                    break
        if len(batch) < _BATCH:
            break
        skip += _BATCH
    if not mine:
        return []
    codes = sorted({str(c.form_code) for c in mine})
    published = _newest_published(conn, codes)
    submitted = _submitted_at(conn, viewer, codes, scope)
    project = project_of_scope(scope)
    start = str(value_of(conn, SHIFT_START, project=project))
    hours = int(value_of(conn, SHIFT_HOURS, project=project))
    rows: list[MyFormRow] = []
    for c in mine:
        window = period_of(str(c.cadence), today, now, start, hours)
        done = submitted.get(str(c.form_code), [])
        if any(window is None or window[0] <= at < window[1] for at in done):
            continue
        versions = published.get(str(c.form_code), [])
        pin = None if c.version_policy == "latest" else int(c.version_policy)
        chosen = next((v for v in versions if pin is None or v[0] == pin), None)
        if chosen is None:  # no published version to fill: nothing to open
            continue
        surfaces = [s for s in json_list(c.surfaces_json) if isinstance(s, str)]
        rows.append(
            MyFormRow(
                kind="distribution",
                form_code=str(c.form_code),
                label=str(c.heading),
                due_time=None if c.due_time is None else str(c.due_time),
                links=MyFormLinks(
                    web=_web_path(chosen[1], scope), message="message" in surfaces and chosen[2]
                ),
                key=None if c.key is None else str(c.key),
            )
        )
    return rows


def _message_by_code(conn: Connection, codes: Sequence[str]) -> dict[str, bool]:
    """Per form code, whether its newest Published template lists ``message``. Bound templates
    count here (unlike ``_newest_published``): one query per code."""
    found: dict[str, bool] = {}
    for code in codes:
        row = conn.execute(
            text(
                "SELECT t.channels_json AS channels "
                f"FROM {TEMPLATE_TABLE} t JOIN cur_core_record r ON r.id = t.id "
                "WHERE t.form_code = :code AND r.status = :published AND r.voided = :no "
                "ORDER BY t.template_version DESC LIMIT 1"
            ),
            {"code": code, "published": PUBLISHED, "no": False},
        ).first()
        channels = [] if row is None else json_list(row.channels)
        found[code] = "message" in [c for c in channels if isinstance(c, str)]
    return found


def _source_rows(
    conn: Connection, viewer: confidentiality.Viewer, now: datetime, scope: str
) -> list[MyFormRow]:
    """The rows each form source reports for ``viewer`` (legs b and c), in record type order. A
    source whose ``my_rows`` raises is skipped (its exception type is logged, never its message);
    a row without a string ``key`` and ``form_code`` is skipped; at most ``_SOURCE_ROW_LIMIT`` rows
    are kept."""
    project = scope.removeprefix("project:")
    kept: list[tuple[str, dict[str, Any]]] = []
    for record_type, source in load_form_sources().items():
        method: Any = getattr(source, "my_rows", None)
        if not callable(method):
            continue
        try:
            found: Any = method(conn, viewer, now, scope)
            produced = list(found)
        except Exception as exc:
            log.warning("form source %r my_rows failed: %s", record_type, type(exc).__name__)
            continue
        for row in produced:
            if len(kept) == _SOURCE_ROW_LIMIT:
                break
            if not isinstance(row, dict):
                continue
            if isinstance(row.get("key"), str) and isinstance(row.get("form_code"), str):
                kept.append((record_type, row))
    if not kept:
        return []
    messages = _message_by_code(conn, sorted({str(r["form_code"]) for _, r in kept}))
    rows: list[MyFormRow] = []
    for _, raw in kept:
        key = str(raw["key"])
        code = str(raw["form_code"])
        stage = raw.get("stage")
        stage = stage if isinstance(stage, str) and stage else None
        web = raw.get("web")
        if isinstance(web, str) and web.startswith("/web/"):
            path = web
        else:
            path = f"/web/forms/for/{quote(key, safe='')}?project={quote(project, safe='')}"
            if stage is not None:
                path += f"&stage={quote(stage, safe='')}"
        rows.append(
            MyFormRow(
                kind="step",
                form_code=code,
                label=key,
                due_time=None,
                links=MyFormLinks(web=path, message=messages.get(code, False)),
                key=key,
            )
        )
    return rows


def _draft_rows(conn: Connection, viewer: confidentiality.Viewer, scope: str) -> list[MyFormRow]:
    visible, extra = confidentiality.not_hidden_each("v.id", viewer)
    found = conn.execute(
        text(
            "SELECT v.id, v.title, v.template_id, t.form_code AS code, t.channels_json AS channels "
            f"FROM {SUBMISSION_VIEW} v JOIN {TEMPLATE_TABLE} t ON t.id = v.template_id "
            "WHERE v.scope = :scope AND v.author = :actor AND v.voided = :no "
            "AND COALESCE(v.status, :draft) = :draft AND v.submitted_on IS NULL "
            "AND t.bound_record_type IS NULL AND t.intake IS NULL "
            f"AND {visible} ORDER BY v.updated_at DESC, v.id LIMIT :cap"
        ),
        {
            "scope": scope,
            "actor": viewer.actor,
            "no": False,
            "draft": DRAFT,
            "cap": _ROW_LIMIT,
            **extra,
        },
    ).all()
    return [
        MyFormRow(
            kind="draft",
            form_code=None if d.code is None else str(d.code),
            label=str(d.title),
            due_time=None,
            links=MyFormLinks(
                web=_web_path(str(d.template_id), scope, str(d.id)),
                message=False,
            ),
        )
        for d in found
    ]


def my_forms(
    conn: Connection,
    viewer: confidentiality.Viewer,
    today: date,
    now: datetime,
    *,
    scope: str,
    limit: int = 100,
    offset: int = 0,
) -> Page[MyFormRow]:
    """What is due from ``viewer`` in project ``scope``: the distributions asked of them, the form
    sources' rows, then their own drafts. ``total`` counts the rows they are shown, before ``limit``
    and ``offset``. A viewer who is not a person (an agent, nobody) is shown nothing."""
    if not viewer.actor.startswith("user:") or viewer.system:
        return Page(rows=[], total=0)
    rows = [
        *_distribution_rows(conn, viewer, scope, today, now),
        *_source_rows(conn, viewer, now, scope),
        *_draft_rows(conn, viewer, scope),
    ]
    size = min(max(int(limit), MIN_LIMIT), MAX_LIMIT)
    start = max(int(offset), 0)
    return Page(rows=rows[start : start + size], total=len(rows))
