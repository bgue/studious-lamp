"""What only the module's author knows, for the conformance suite (``tl_testkit.kit``).

Imported by the tests only: ``tl_testkit`` is no runtime dependency of the module. ``provider``
installs the company fixtures and the completions package of the demo project as the process's
schema provider, so ``subsystem-turnover`` is in force.
"""

from __future__ import annotations

import itertools
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tl_adapters.db import open_uow
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.util import new_ulid
from tl_mod_engineering.document import load_standards_file
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_mod_engineering.loader import load_standards
from tl_testkit.kit.conformance import KitCase
from tl_testkit.kit.world import KitWorld

from tl_mod_completions.module import spec

REPO = Path(__file__).resolve().parents[5]
FIXTURES = REPO / "schema" / "fixtures"
PACKAGE = "co.acme.completions@1.0.0"
PACKAGE_FILE = REPO / "dev" / "seed" / "demo_project" / "data" / f"{PACKAGE}.yaml"
STANDARDS = FIXTURES / "standards" / "co.acme.standards@1.0.0.yaml"


@contextmanager
def provider(tmp: Path) -> Iterator[Path]:
    """The company fixtures plus the completions package, as the process-wide schema provider."""
    directory = tmp / "schema"
    directory.mkdir()
    for path in [*FIXTURES.glob("*.yaml"), PACKAGE_FILE]:
        shutil.copy(path, directory / path.name)
    with use_provider(DirectorySchemaProvider(directory)):
        yield directory


#: One system for each ledger and project: ``KitCase.answers`` are asked between two event
#: counts, so the parent of a subsystem is made before, not when it is asked for.
_SYSTEMS: dict[tuple[str, str], str] = {}


def _system(world: KitWorld) -> str:
    key = (str(world.db), world.scope)
    if key not in _SYSTEMS:
        made = world.call("CreateSystem", kind="system", key=f"S-{new_ulid()}", title="Water")
        _SYSTEMS[key] = str(made.stream_id)
    return _SYSTEMS[key]


def _make(world: KitWorld) -> str:
    """A subsystem under a system: its record page has a parent and it has a traveler."""
    made = world.call(
        "CreateSystem",
        kind="subsystem",
        key=f"SS-{new_ulid()}",
        title="Pumps",
        parent_id=_system(world),
    )
    return str(made.stream_id)


#: The number the next ``tags`` answer names, and the ledgers that hold the tag classes.
_NUMBER: dict[tuple[str, str], str] = {}
_LOADED: set[str] = set()
_SEQUENCE = itertools.count(1)


def _pump(world: KitWorld, record_id: str) -> None:
    """A new pump tag for ``record_id``, made before the command (answers write no event)."""
    if str(world.db) not in _LOADED:
        _LOADED.add(str(world.db))
        with open_uow(world.db) as uow:
            load_standards(uow, load_standards_file(STANDARDS), actor="user:seed", source="test")
    number = f"47-P-{next(_SEQUENCE):04d}"
    cmd = CreateTag(
        actor="user:lead", source="test", scope=world.scope, number=number, class_code="Pump"
    )
    with open_uow(world.db) as uow:
        handle_create_tag(uow, cmd)
    _NUMBER[str(world.db), world.scope] = number


def _member(world: KitWorld, record_id: str) -> None:
    _pump(world, record_id)
    world.call("AssignMembers", system=record_id, tags=_tags(world))


def _tags(world: KitWorld) -> str:
    return _NUMBER[str(world.db), world.scope]


_ACTS = ("AssignMembers", "RemoveMembers", "GenerateItrs")
_ELSEWHERE = "the command writes links or travelers, never the system's stream"
_NO_STATE = "a system has no states, and the kit offers an act by its state"


CASE = KitCase(
    spec=spec,
    make=_make,
    answers={
        "CreateSystem": {
            "kind": "subsystem",
            "key": lambda world: f"SS-{new_ulid()}",
            "title": "Pumps",
            "parent_id": _system,
        },
        "AssignMembers": {"tags": _tags},
        "RemoveMembers": {"tags": _tags, "reason": "moved"},
        "GenerateItrs": {},
    },
    paths={},
    before={"AssignMembers": _pump, "RemoveMembers": _member, "GenerateItrs": _member},
    exempt={
        "CreateSystem.parent_id": "a system names no subject: nothing hides one (ADR-0090 d9)",
        **{f"{name} version": _ELSEWHERE for name in _ACTS},
        **{f"{name} offers": _NO_STATE for name in _ACTS},
    },
)
