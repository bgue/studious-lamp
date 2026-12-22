"""``ModuleSpec`` from a ``KitModule`` (piece S3): what a kit module's ``module.py`` calls."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from tl_schema.kit.ir import KitModule

from tl_core.kit.engine import KitRow
from tl_core.kit.hooks import KitHooks
from tl_core.modules import ModuleSpec


def module_spec(
    kit: KitModule,
    rows: Sequence[KitRow],
    *,
    commands: str,  # the ref of ``rows``: "tl_mod_scaffold.module:COMMANDS"
    hooks: KitHooks | None = None,
    **overrides: Any,
) -> ModuleSpec:
    """The spec of a kit module: record types, the kit projector, generic commands and their
    closed-state guard, command words, actions, proposable rows, the confidential source of an
    ``own_class`` record. ``overrides`` replace a field (``reports=``, ``read_routers=``)."""
    raise NotImplementedError("S3")
