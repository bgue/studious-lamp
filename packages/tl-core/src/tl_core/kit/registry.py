"""The registers and commands of the installed kit modules (piece S4): what a screen looks up."""

from __future__ import annotations

from dataclasses import dataclass

from tl_schema.kit.ir import CommandIR, KitModule, RecordIR

from tl_core.kit.reads import check_record
from tl_core.modules import ModuleLoadError, load_modules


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


def _kits() -> list[tuple[str, KitModule]]:
    """The installed kit modules by module name, read each call so ``use_modules`` is honoured."""
    found = [(spec.name, spec.kit) for spec in load_modules() if spec.kit is not None]
    return sorted(found, key=lambda pair: pair[0])


def registers() -> tuple[Register, ...]:
    """Every record with a slug, by module name then declaration. Two of one slug: a
    ``ModuleLoadError`` that names both modules."""
    found: list[Register] = []
    owners: dict[str, str] = {}
    for module, kit in _kits():
        for record in kit.records:
            if not record.slug:
                continue
            if record.slug in owners:
                raise ModuleLoadError(
                    f"register {record.slug!r} is declared by module {owners[record.slug]!r} "
                    f"and module {module!r}"
                )
            check_record(record)
            owners[record.slug] = module
            found.append(Register(kit=kit, record=record))
    return tuple(found)


def find_register(slug: str) -> Register | None:
    return next((r for r in registers() if r.record.slug == slug), None)


def find_command(name: str) -> tuple[Register | None, CommandIR] | None:
    """The kit command ``name`` with its record's register (``None`` when it has no slug)."""
    for _, kit in _kits():
        for command in kit.commands:
            if command.name == name:
                slug = kit.record(command.record).slug
                return (find_register(slug) if slug else None), command
    return None
