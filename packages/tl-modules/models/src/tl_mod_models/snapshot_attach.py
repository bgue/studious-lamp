"""The seam where a snapshot joins a viewpoint (P2-MOD3 S1; S2 replaces the body only).

``CreateFromFragment`` and ``AttachView`` take a ``snapshot_upload_id``: the id the web upload route
answered for a snapshot. The file kind and the slot it fills do not exist yet, so in S1 this
function refuses, with one fixed text, and the whole unit of work rolls back with nothing written.
S2 adds the kind and the slot and replaces the body; the handlers do not change.
"""

from __future__ import annotations

from typing import Final

from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork

from tl_mod_models.errors import ModelsRuleError

SNAPSHOT_NOT_AVAILABLE: Final = "a snapshot cannot be attached to a viewpoint yet"


def attach_snapshot(uow: UnitOfWork, ctx: Command, viewpoint_id: str, upload_id: str) -> None:
    """Attach the uploaded snapshot ``upload_id`` to the viewpoint ``viewpoint_id`` (S2)."""
    del uow, ctx, viewpoint_id, upload_id
    raise ModelsRuleError(SNAPSHOT_NOT_AVAILABLE)
