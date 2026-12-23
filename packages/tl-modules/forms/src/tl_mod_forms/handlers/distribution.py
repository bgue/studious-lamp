"""Distribution commands: ask people for a form, and withdraw the request (ADR-0080 decision 2).

``DistributeForm`` checks, in this order, each with one fixed text: the scope is a project; the
audience (one to 20 entries, each in the grammar, each naming a known role, word or active person:
the same words for an unknown and an inactive account); the window of days; the form (not one a
record's own step names; a Published general version of the code, or the pinned one); the channel
(``message`` only when that template holds it). It writes ``Record.Created`` with the key
``P123-FDS-0001`` and ``Distribution.Issued``,
which carries the entries as typed, never the people they name. A distribution names no record, so
it has no subject and no hidden check.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text
from tl_core import confidentiality
from tl_core.ledger import NewEvent
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork

from tl_mod_forms.audience import MAX_AUDIENCE, entry_known, parse_entry
from tl_mod_forms.errors import (
    MSG_ACTIVE_WINDOW,
    MSG_AUDIENCE_GRAMMAR,
    MSG_AUDIENCE_SIZE,
    MSG_AUDIENCE_UNKNOWN,
    MSG_MESSAGE_CHANNEL,
    MSG_NO_PUBLISHED_FORM,
    MSG_UNKNOWN,
    MSG_VERSION_NOT_PUBLISHED,
    FormRuleError,
    FormStateError,
)
from tl_mod_forms.handlers.common import (
    append,
    correlated,
    jsonl,
    require_general_code,
    require_project,
    require_version,
    silent,
)
from tl_mod_forms.names import (
    DISTRIBUTION,
    DISTRIBUTION_ISSUED,
    DISTRIBUTION_TABLE,
    DISTRIBUTION_WITHDRAWN,
    PUBLISHED,
    TEMPLATE_TABLE,
)

if TYPE_CHECKING:
    from tl_mod_forms.commands import DistributeForm, WithdrawDistribution

_ENVELOPE_SQL = text("SELECT id, scope, type, voided FROM cur_core_record WHERE id = :id")
_ROW_SQL = text(f"SELECT * FROM {DISTRIBUTION_TABLE} WHERE id = :id")
_PUBLISHED_SQL = text(
    f"SELECT t.id, t.template_version, t.channels_json, t.bound_record_type, t.intake "
    f"FROM {TEMPLATE_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.form_code = :code AND r.status = :published AND r.voided = :no "
    "ORDER BY t.template_version DESC"
)
_ACTIVE = "Active"
_WITHDRAWN = "Withdrawn"


def _check_audience(uow: UnitOfWork, entries: list[str]) -> list[str]:
    """The entries, each once, in the order given; the three fixed refusals otherwise."""
    kept = list(dict.fromkeys(entries))
    if not 1 <= len(kept) <= MAX_AUDIENCE:
        raise FormRuleError(MSG_AUDIENCE_SIZE)
    conn = uow.conn()
    for entry in kept:
        parsed = parse_entry(entry)
        if parsed is None:
            raise FormRuleError(MSG_AUDIENCE_GRAMMAR)
        if not entry_known(conn, *parsed):
            raise FormRuleError(MSG_AUDIENCE_UNKNOWN)
    return kept


def _published_channels(uow: UnitOfWork, cmd: DistributeForm) -> list[str]:
    """The channels of the version the distribution serves: the newest Published general version of
    the code, or the pinned one. ``FormRuleError`` when there is none."""
    rows = [
        r
        for r in uow.conn()
        .execute(_PUBLISHED_SQL, {"code": cmd.form_code, "published": PUBLISHED, "no": False})
        .mappings()
        # a bound or public form is not filled from a list (``_require_fillable``)
        if r["bound_record_type"] is None and r["intake"] is None
    ]
    if not rows:
        raise FormRuleError(MSG_NO_PUBLISHED_FORM)
    if cmd.version_policy == "latest":
        chosen = rows[0]
    else:
        pinned = [r for r in rows if int(r["template_version"]) == cmd.version_policy]
        if not pinned:
            raise FormRuleError(MSG_VERSION_NOT_PUBLISHED)
        chosen = pinned[0]
    return list(jsonl(chosen["channels_json"], ["web"]))


def handle_distribute_form(uow: UnitOfWork, cmd: DistributeForm) -> CommandResult:
    """Issue a distribution: project scope, the key ``P123-FDS-0001``."""
    require_project(cmd)
    cmd = correlated(cmd)
    audience = _check_audience(uow, cmd.audience)
    if cmd.active_until is not None and cmd.active_until < cmd.active_from:
        raise FormRuleError(MSG_ACTIVE_WINDOW)
    require_general_code(uow, cmd.scope, cmd.form_code)
    channels = _published_channels(uow, cmd)
    if "message" in cmd.surfaces and "message" not in channels:
        raise FormRuleError(MSG_MESSAGE_CHANNEL)
    issued = NewEvent(
        event_type=DISTRIBUTION_ISSUED,
        payload=silent(
            {
                "form_code": cmd.form_code,
                "version_policy": str(cmd.version_policy),
                "audience": audience,
                "cadence": cmd.cadence,
                "due_time": cmd.due_time,
                "surfaces": list(cmd.surfaces),
                "active_from": cmd.active_from.isoformat(),
                "active_until": None if cmd.active_until is None else cmd.active_until.isoformat(),
                "heading": cmd.heading,
            }
        ),
    )
    return create_module_record(
        uow,
        cmd,
        record_type=DISTRIBUTION,
        title=cmd.heading,
        key=None,
        extra_events=[issued],
    )


def handle_withdraw_distribution(uow: UnitOfWork, cmd: WithdrawDistribution) -> CommandResult:
    """An Active distribution to Withdrawn. A distribution of another project, an absent id and
    another type answer ``MSG_UNKNOWN``; a withdrawn one is a state error."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    try:
        confidentiality.require_visible(conn, cmd.distribution_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(MSG_UNKNOWN) from None
    env = conn.execute(_ENVELOPE_SQL, {"id": cmd.distribution_id}).first()
    row = conn.execute(_ROW_SQL, {"id": cmd.distribution_id}).mappings().first()
    if (
        env is None
        or row is None
        or env.type != DISTRIBUTION
        or env.scope != cmd.scope
        or bool(env.voided)
    ):
        raise RecordNotFoundError(MSG_UNKNOWN)
    if row["withdrawn_at"] is not None:
        raise FormStateError(
            f"a distribution that is {_WITHDRAWN} does not take WithdrawDistribution; "
            f"it needs {_ACTIVE}"
        )
    require_version(uow, cmd.distribution_id, cmd.expected_version)
    done = append(
        uow,
        cmd,
        cmd.distribution_id,
        DISTRIBUTION,
        [NewEvent(event_type=DISTRIBUTION_WITHDRAWN, payload=silent({}))],
    )
    return CommandResult(
        stream_id=cmd.distribution_id,
        key=None,
        version=done.new_version,
        events=done.events,
    )
