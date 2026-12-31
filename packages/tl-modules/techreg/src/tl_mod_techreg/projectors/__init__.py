"""The register's projector: the kit's, and the events of another module it follows.

``Traveler.Created`` or ``Traveler.Reconfigured`` for a ``techreg.Item`` sets the item's
``reconfig_due`` to false: the traveler chose its steps from the values of today. Nothing else
clears the flag. It is the same projector that sets it, so that a rebuild of this projector alone
keeps the order of the two.

Only that column is written, by item id, and nothing is read. The envelope, the version,
``updated_at`` and ``last_seq`` stay, because the item did not change. The flag going out does say
that there is a new traveler. That is safe: a traveler has the class of its item
(``Item.ClassSet``), so whoever reads the item may read the traveler.
"""

from __future__ import annotations

from sqlalchemy import Connection, text
from tl_core.kit.hooks import KitHooks
from tl_core.kit.projector import KitProjector
from tl_core.ledger import Event
from tl_mod_route.names import TRAVELER_CREATED, TRAVELER_RECONFIGURED
from tl_schema.kit.ir import KitModule

from tl_mod_techreg.names import ITEM, ITEM_TABLE

_TRAVELER_CHOSE = frozenset({TRAVELER_CREATED, TRAVELER_RECONFIGURED})
_CLEAR = text(f"UPDATE {ITEM_TABLE} SET reconfig_due = :no WHERE id = :id")


class RegisterProjector(KitProjector):
    def __init__(self, kit: KitModule, hooks: KitHooks | None = None) -> None:
        super().__init__(kit, hooks)
        self.handles = self.handles | _TRAVELER_CHOSE

    def apply(self, conn: Connection, event: Event) -> None:
        if event.event_type not in _TRAVELER_CHOSE:
            super().apply(conn, event)
        elif event.payload["subject_type"] == ITEM:
            conn.execute(_CLEAR, {"id": event.payload["subject_id"], "no": False})
