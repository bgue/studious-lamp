"""The scan card of a register item (P2-REGISTER-T10; the contract is ``tl_core.qr.types``).

A pure read under the viewer's class filter: the item first, then its parent and its successor,
each on its own. A hidden item answers ``None``, as a missing one does; a hidden parent or
successor leaves no line and nothing says so. A Void item still answers (with the stop banner),
since the person at the pipe must learn it; only a record with the envelope's ``voided`` flag is
left out, as on the other cards.

The type's label and its property sets (the ones the item type requires) come from the pack the
item names: that version when the project has it in force, else the version of the same pack name
that is. A type that version no longer has is shown by its code, with a ``Data`` line in place of
the properties. Without a pack of the name the card shows the type's code and no property.

An agent has no card (the register is closed to agents, D8): it answers as an unknown code.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final, cast

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.qr.types import (
    MAX_LABEL_CHARS,
    MAX_LINES,
    MAX_TITLE_CHARS,
    MAX_VALUE_CHARS,
    ScanCard,
    ScanCardProvider,
    ScanLine,
    Tone,
)
from tl_core.schema_provider import get_provider
from tl_schema.effective import EffectiveProperty

from tl_mod_techreg.names import ACTIVE, ITEM, ITEM_TABLE, SUPERSEDED, VIEW, VOID
from tl_mod_techreg.rules import package_of_item

#: As ``tl_tui.text.UNIT_LABELS`` (the module does not depend on the TUI; a test holds the two
#: equal). Another UCUM code is shown as it is.
UNIT_LABELS: Final = {"[in_i]": "in", "[ft_i]": "ft", "[psi]": "psi", "Cel": "°C", "mm": "mm"}
_NUMERIC: Final = frozenset({"int", "decimal", "quantity"})
_PROJECT: Final = "project:"
_AGENT: Final = "agent:"

_LOOKUP: Final = text(
    "SELECT r.scope, r.key, r.status, r.psets_json, t.item_type, t.pack, t.revision, "
    "t.parent_id, t.superseded_by, t.credit_qty, t.credit_unit, t.reconfig_due "
    f"FROM cur_core_record r JOIN {ITEM_TABLE} t ON t.id = r.id "
    "WHERE r.id = :id AND r.type = :type AND r.voided = :no"
)


def _key_of(
    conn: Connection, record_id: str | None, scope: str, viewer: confidentiality.Viewer
) -> str | None:
    """The key of another item of the project, ``None`` when there is none the viewer may read."""
    if record_id is None:
        return None
    visible, params = confidentiality.not_hidden_each("r.id", viewer)
    statement = text(
        "SELECT r.key FROM cur_core_record r WHERE r.id = :id AND r.type = :type "
        f"AND r.scope = :scope AND r.voided = :no AND {visible}"
    )
    values = {"id": record_id, "type": ITEM, "scope": scope, "no": False, **params}
    found = conn.execute(statement, values).scalar_one_or_none()
    return None if found is None else str(found)


def _banner(state: str, reconfig_due: bool) -> tuple[str, Tone]:
    if state == SUPERSEDED:
        return "SUPERSEDED - do not use", "stop"
    if state == VOID:
        return "VOID - do not use", "stop"
    if state != ACTIVE:
        return "NOT VALID", "stop"
    if reconfig_due:
        return "CHANGED - check before work", "caution"
    return "ACTIVE", "neutral"


def _shown(prop: EffectiveProperty, value: Any) -> str:
    """One property value as a person reads it; ``""`` for an empty one."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    labels = {entry.code: entry.label for entry in prop.enum_values or []}
    values = cast("list[Any]", value) if isinstance(value, list) else [value]
    found = ", ".join(labels.get(str(v), str(v)) for v in values)
    if found and prop.unit and prop.kind in _NUMERIC:
        return f"{found} {UNIT_LABELS.get(prop.unit, prop.unit)}"
    return found


def _properties(
    scope: str, psets: tuple[str, ...], stored: Mapping[str, Any]
) -> list[tuple[str, str]]:
    """Label and value of each property of the sets ``psets``, in the pack's order."""
    try:
        schema = get_provider().effective(scope)
    except Exception:  # a card never raises: a schema that cannot be composed shows no property
        return []
    pairs: list[tuple[str, str]] = []
    for name in psets:
        pset = schema.find_pset(name)
        values: Any = stored
        for part in name.split("."):
            values = cast("dict[str, Any]", values).get(part) if isinstance(values, dict) else None
        if pset is None or not isinstance(values, dict):
            continue
        held = cast("dict[str, Any]", values)
        for prop in sorted(pset.properties.values(), key=lambda p: p.order):
            pairs.append((prop.label, _shown(prop, held.get(prop.name))))
    return pairs


def _stored(raw: Any) -> Mapping[str, Any]:
    """``psets_json`` as an object (text on SQLite, decoded already on Postgres)."""
    found: Any = json.loads(raw) if isinstance(raw, str) else raw
    return cast("dict[str, Any]", found) if isinstance(found, dict) else {}


class ItemScanCard:
    """The scan card provider of ``techreg.Item``."""

    record_type = ITEM
    view_word = VIEW

    def card(
        self,
        conn: Connection,
        record_id: str,
        viewer: confidentiality.Viewer,
        now: datetime,
    ) -> ScanCard | None:
        if viewer.actor.startswith(_AGENT) or confidentiality.is_hidden(conn, record_id, viewer):
            return None
        row = conn.execute(_LOOKUP, {"id": record_id, "type": ITEM, "no": False}).first()
        if row is None:
            return None
        scope, key = str(row.scope), str(row.key)
        parent = _key_of(conn, row.parent_id, scope, viewer)
        successor = _key_of(conn, row.superseded_by, scope, viewer)
        doc = package_of_item(scope, str(row.pack))
        types = [] if doc is None else doc.item_types
        kind = next((i for i in types if i.key == row.item_type), None)
        credit = ""
        if row.credit_qty not in (None, ""):
            unit = str(row.credit_unit or "")
            credit = f"{row.credit_qty} {UNIT_LABELS.get(unit, unit)}".strip()
        pairs = [
            ("Revision", row.revision),
            ("Under", parent),
            ("Superseded by", successor),
            ("Credit", credit),
        ]
        if kind is not None:
            pairs += _properties(scope, tuple(kind.required_psets), _stored(row.psets_json))
        elif doc is not None:
            pairs.append(("Data", "see the item page"))
        lines = [
            ScanLine(label=label[:MAX_LABEL_CHARS], value=str(value)[:MAX_VALUE_CHARS])
            for label, value in pairs
            if value
        ]
        banner, tone = _banner(str(row.status or ACTIVE), bool(row.reconfig_due))
        label = str(row.item_type) if kind is None else kind.label
        open_path = None
        if scope.startswith(_PROJECT):
            open_path = f"/web/p/{scope.removeprefix(_PROJECT)}/records/{record_id}"
        return ScanCard(
            record_type=ITEM,
            key=key,
            title=f"{label} {key}"[:MAX_TITLE_CHARS],
            banner=banner,
            tone=tone,
            as_of=now,
            valid_until=None,
            lines=lines[:MAX_LINES],
            open_path=open_path,
        )


def provider() -> ScanCardProvider:
    """The entry point ``throughline.scan_cards`` names for ``techreg.Item``."""
    return ItemScanCard()
