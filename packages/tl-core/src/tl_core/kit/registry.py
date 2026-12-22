"""The registers and commands of the installed kit modules (piece S4): what a screen looks up."""

from __future__ import annotations

from dataclasses import dataclass

from tl_schema.kit.ir import CommandIR, KitModule, RecordIR


@dataclass(frozen=True)
class Register:
    kit: KitModule
    record: RecordIR

    #: A ``custom`` command counts as an act when it has a target, else as a create.
    @property
    def acts(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.kit.commands if c.record == self.record.name and c.target)

    @property
    def creates(self) -> tuple[CommandIR, ...]:
        return tuple(c for c in self.kit.commands if c.record == self.record.name and not c.target)


def registers() -> tuple[Register, ...]:
    """Every record with a slug, by module name then declaration. Two of one slug: a
    ``ModuleLoadError`` that names both modules."""
    raise NotImplementedError("S4")


def find_register(slug: str) -> Register | None:
    raise NotImplementedError("S4")


def find_command(name: str) -> tuple[Register | None, CommandIR] | None:
    """The kit command ``name`` with its record's register (``None`` when it has no slug)."""
    raise NotImplementedError("S4")
