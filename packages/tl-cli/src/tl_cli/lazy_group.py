"""A root sub-group that is imported when something first looks inside it (start time).

The root lists it by the name and help text given here, so ``tl --help`` imports nothing of it.
Naming it on the command line swaps in the real group before the root callback runs; anything that
walks ``commands`` loads it too.
"""

from __future__ import annotations

from collections.abc import Callable, MutableMapping
from typing import Any

import typer
from typer.core import TyperGroup
from typer.main import get_group


class LazyGroup(TyperGroup):
    """The stand-in. ``build`` returns the real typer app."""

    build: Callable[[], typer.Typer]
    _real: TyperGroup | None = None

    def loaded(self) -> TyperGroup:
        """The real group, built the same way the root would have built it."""
        if self._real is None:
            holder = typer.Typer()
            holder.add_typer(self.build(), name=self.name)
            real = get_group(holder).commands[str(self.name)]
            assert isinstance(real, TyperGroup)
            self._real = real
        return self._real

    @property
    def unloaded(self) -> bool:
        return self._real is None

    @property
    def commands(self) -> MutableMapping[str, Any]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self.loaded().commands

    @commands.setter
    def commands(self, value: object) -> None:
        """click sets it while making the group; the stand-in holds no commands of its own."""


def lazy_group(help_text: str, build: Callable[[], typer.Typer]) -> typer.Typer:
    """What to ``add_typer`` for a group that ``build`` imports."""
    made = type("_LazyGroup", (LazyGroup,), {"build": staticmethod(build)})
    return typer.Typer(cls=made, help=help_text, no_args_is_help=True)
