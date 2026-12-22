"""A register's presentation from its declaration, for the terminal and the web (piece S7).

Pure functions: no client call, no I/O, no ``textual`` import. The web takes them through
``tl_web.present``, so both screens say the same words.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tl_core.kit.reads import KitDetail
    from tl_core.kit.registry import Register

    from tl_tui.action_ui import ActionUi
    from tl_tui.create_ui import CreateUi
    from tl_tui.display import Labels
    from tl_tui.layout import Page


def action_rows(register: Register) -> Mapping[str, ActionUi]:
    """One row per act, by command name. Keys are given in declaration order: the first letter of
    the label that is free on this register and no log screen binds, else the next free letter."""
    raise NotImplementedError("S7")


def create_rows(register: Register) -> tuple[CreateUi, ...]:
    """One row per create; ``page`` is the register's slug."""
    raise NotImplementedError("S7")


def find_action(command: str) -> ActionUi | None:
    """The row of ``command``: ``ACTION_UI`` first, then the installed registers."""
    raise NotImplementedError("S7")


def find_create(command: str, variant: str) -> CreateUi | None:
    """The row of ``command``: ``CREATE_UI`` first, then the installed registers."""
    raise NotImplementedError("S7")


def columns(register: Register, list_name: str = "all") -> tuple[str, ...]:
    raise NotImplementedError("S7")


def drop_order(register: Register, list_name: str = "all") -> tuple[str, ...]:
    raise NotImplementedError("S7")


def cells(
    register: Register, row: Mapping[str, Any], labels: Labels, list_name: str = "all"
) -> tuple[str, ...]:
    """One text per column, by its kind (dates, actors, states and enums in plain words)."""
    raise NotImplementedError("S7")


def summary(
    register: Register,
    rows: Sequence[Mapping[str, Any]],
    total: int,
    filters: Mapping[str, str] | None = None,
) -> str:
    """``5 scaffolds: 2 In Use, 1 Modify``, and the filters that are set."""
    raise NotImplementedError("S7")


def page(
    register: Register, detail: KitDetail, labels: Labels, *, technical: bool, panel: bool = False
) -> Page:
    """The record's page: identity, state, the detail columns with a value, then the children."""
    raise NotImplementedError("S7")
