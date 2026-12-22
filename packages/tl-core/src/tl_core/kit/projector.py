"""One projector for a kit module, driven by its ``EventIR`` rows (piece S2)."""

from __future__ import annotations

from sqlalchemy import Connection
from tl_schema.kit.ir import KitModule

from tl_core.kit.hooks import KitHooks
from tl_core.ledger import Event


class KitProjector:
    """The ``Projector`` of ``kit``. ``name`` is ``kit.projector``; ``handles`` the event types."""

    name: str
    handles: frozenset[str]

    def __init__(self, kit: KitModule, hooks: KitHooks | None = None) -> None:
        raise NotImplementedError("S2")

    def ddl(self, dialect: str) -> list[str]:
        """The table and the view of every record, in the order of ``kit.records``."""
        raise NotImplementedError("S2")

    def apply(self, conn: Connection, event: Event) -> None:
        raise NotImplementedError("S2")

    def reset(self, conn: Connection) -> None:
        """Empty every table a record or an op names, children before parents."""
        raise NotImplementedError("S2")
