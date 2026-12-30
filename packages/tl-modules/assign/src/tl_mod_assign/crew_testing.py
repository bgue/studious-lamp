"""What only the module's author knows, for the conformance suite (``tl_testkit.kit``).

Imported by the tests only: ``tl_testkit`` is no runtime dependency of the module. The case covers
the crew; the assignment is hand-written and has its own tests.
"""

from __future__ import annotations

from tl_core.util import new_ulid
from tl_testkit.kit.conformance import KitCase
from tl_testkit.kit.world import KitWorld

from tl_mod_assign.module import spec


def _make(world: KitWorld) -> str:
    """A crew of two, its lead the foreman."""
    made = world.call(
        "FormCrew",
        name=f"Crew {new_ulid()}",
        members="user:lead, user:worker",
        foreman="user:lead",
    )
    return str(made.stream_id)


CASE = KitCase(
    spec=spec,
    make=_make,
    answers={
        "FormCrew": {
            "name": lambda world: f"Crew {new_ulid()}",
            "members": "user:lead\nuser:worker",
            "foreman": "user:lead",
        },
        "AddCrewMember": {"member": "user:reader"},
        "EndCrewMember": {"member": "user:worker"},
        "SetForeman": {"member": "user:worker"},
        "DisbandCrew": {},
    },
    paths={"Disbanded": ("DisbandCrew",)},
)
