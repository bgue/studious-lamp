"""The reconfiguration seam (D17): a revise names the fields it changed. It does nothing yet;
P2-REGISTER-S4 writes ``Item.ReconfigFlagged`` here when a traveler reads one of them."""

from __future__ import annotations

from tl_core.uow import UnitOfWork


def flag_reconfig(uow: UnitOfWork, item_id: str, inputs: tuple[str, ...]) -> None:
    """``inputs``: the sorted names of the changed fields."""
