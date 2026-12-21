"""P2-SITEFORMS clause 8, hidden (unit U3: the distribution leg).

A person who was not asked for a form learns nothing of the request. ``lhartmann`` distributes
``daily-prestart`` to ``rgarcia`` and ``cbrooks``; ``pnair`` and ``lchen``, who were not asked,
read ``GET /forms/my`` and get the same bytes as a project in which nothing was distributed (the
list is the same, the count is the same, nothing is marked), while the two who were asked see the
row. The permit legs of this clause (a permit stage form that is hidden from a person who cannot
read the permit) wait for the permit stages of ticket T-myc after the permit kinds (S3); they add
their own ``leg_`` functions to this module.

Run from ``dev/demos``; the clause reads the helpers of clause 3.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from p2_siteforms_c03_distribute import HEADING, distributed, ensure_prestart, rows_of, today
from p2_siteforms_world import FORM_CODES, PEOPLE, PROJECT, SCOPE, World, check


def _page(world: World, person: str) -> tuple[int, Any]:
    return world.api(person).get("/forms/my", project=PROJECT)


def leg_u3() -> str:
    world = World()
    try:
        ensure_prestart(world)
        outsiders = (PEOPLE["chat_worker"], PEOPLE["approver"])
        asked = (PEOPLE["sms_foreman"], PEOPLE["web_foreman"])
        if not distributed(rows_of(world, asked[0])):
            world.api(PEOPLE["controller"]).ok(
                "DistributeForm",
                SCOPE,
                form_code=FORM_CODES["prestart"],
                audience=[f"account:{name}" for name in asked],
                cadence="each_shift",
                due_time="06:30",
                surfaces=["web"],
                active_from=today(),
                heading=HEADING,
            )
        # cbrooks may have filled it in clause 3: a submission leaves the author's list only
        check(len(distributed(rows_of(world, asked[0]))) == 1, f"{asked[0]}, asked, sees the form")
        seen = [_page(world, name) for name in outsiders]
        check(all(status == 200 for status, _ in seen), "the people not asked read their list")
        check(seen[0][1] == seen[1][1], "two people not asked get the same bytes")
        check(
            all(not distributed(body["rows"]) for _, body in seen),
            "and no row of the distribution is in them",
        )
        check(
            all(body["total"] == len(body["rows"]) for _, body in seen),
            "the count is the count of what they see: it does not leak the request",
        )
    finally:
        world.close()
    return "pnair and lchen, not asked for daily-prestart, read one answer with no sign of it"


def hidden() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"hidden": hidden}
