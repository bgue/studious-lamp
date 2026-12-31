"""The reconfiguration seam (D17): a revise names the fields it changed, and an item whose live
traveler chose its steps from one of them is flagged ``reconfig_due``.

The flag is one ``Item.ReconfigFlagged`` on the item's own stream; the traveler is not touched.
A new traveler of the item or a reconfigure of its traveler clears the flag (``projectors/``).
``SetPsetValues`` does not call this (Q18): a value set that way flags nothing.

When the traveler's route no longer resolves, what its ``when``s read is not known: every changed
input then flags the item, so that a person looks.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import text
from tl_core.kit.common import silent, version_of
from tl_core.ledger import Event, NewEvent
from tl_core.routes import RouteDef
from tl_core.uow import UnitOfWork
from tl_mod_route.subject_reads import live_step_states

from tl_mod_techreg.names import ITEM, ITEM_RECONFIG_FLAGGED

#: Read on the transaction's own connection: ``Ledger.read_stream`` does not see it.
_LAST_EVENT = text(
    "SELECT scope, actor, source, correlation_id, causation_id FROM events "
    "WHERE stream_id = :id ORDER BY stream_version DESC LIMIT 1"
)


def _names(node: Any, found: set[str]) -> None:
    """Add to ``found`` the ``q`` of every comparison of the condition ``node``."""
    if not isinstance(node, dict):
        return
    condition = cast("dict[str, Any]", node)
    for combinator in ("all", "any"):
        for child in condition.get(combinator, ()):
            _names(child, found)
    _names(condition.get("not"), found)
    if "q" in condition:
        found.add(str(condition["q"]))


def condition_inputs(route: RouteDef) -> set[str]:
    """The names every ``when`` of ``route`` reads."""
    found: set[str] = set()
    for step in route.steps:
        _names(step.when, found)
    return found


def flag_reconfig(uow: UnitOfWork, item_id: str, inputs: tuple[str, ...]) -> list[Event]:
    """``inputs``: the sorted names of the changed fields. Called in the unit of work of the revise,
    after its events, with the item already read as the current viewer: the flag takes the actor,
    scope, source and correlation of the item's last event. Returns the events it appended, for the
    command's result."""
    conn = uow.conn()
    live = live_step_states(conn, [item_id]).get(item_id)
    if live is None:
        return []
    changed = set(inputs)
    meet = sorted(changed if live.route is None else condition_inputs(live.route) & changed)
    if not meet:
        return []
    cause = conn.execute(_LAST_EVENT, {"id": item_id}).one()
    payload = {"record_id": item_id, "traveler_id": live.traveler_id, "inputs": meet}
    done = uow.append(
        stream_id=item_id,
        stream_type=ITEM,
        scope=cause.scope,
        expected_version=version_of(conn, item_id),
        events=[NewEvent(event_type=ITEM_RECONFIG_FLAGGED, payload=silent(payload))],
        actor=cause.actor,
        source=cause.source,
        correlation_id=cause.correlation_id,
        causation_id=cause.causation_id,
    )
    return list(done.events)
