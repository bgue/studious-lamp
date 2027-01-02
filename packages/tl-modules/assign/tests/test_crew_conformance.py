"""The crew under the conformance suite of the module kit (P2-RT2A S2).

The assignment is hand-written and has its own tests.
"""

from __future__ import annotations

from tl_core.util import new_ulid
from tl_mod_assign.module import spec
from tl_testkit.kit.conformance import KitCase, kit_tests
from tl_testkit.kit.world import KitWorld


def _make(world: KitWorld) -> str:
    """A crew of two, its lead the foreman."""
    made = world.call(
        "FormCrew",
        name=f"Crew {new_ulid()[-12:]}",
        members="user:lead, user:worker",
        foreman="user:lead",
    )
    return str(made.stream_id)


CASE = KitCase(
    spec=spec,
    make=_make,
    answers={
        "FormCrew": {
            "name": lambda world: f"Crew {new_ulid()[-12:]}",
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

TestConformance = kit_tests(CASE)
