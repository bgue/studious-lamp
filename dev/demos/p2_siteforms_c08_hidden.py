"""P2-SITEFORMS clause 8, hidden (unit U3: the distribution leg).

A person who was not asked for a form learns nothing of the request. ``lhartmann`` distributes
``daily-prestart`` to ``rgarcia`` and ``cbrooks``; ``pnair`` and ``lchen``, who were not asked,
read ``GET /forms/my`` and get the same bytes as a project in which nothing was distributed (the
list is the same, the count is the same, nothing is marked), while the two who were asked see the
row. The permit legs of this clause (a permit stage form that is hidden from a person who cannot
read the permit) wait for the permit stages of ticket T-myc after the permit kinds (S3); they add
their own ``leg_`` functions to this module. ``leg_msg`` (unit U4b2): ``rgarcia`` texts ``FILL
ptw-sign-on <key>`` for a permit whose subject is restricted and for a key that does not exist; the
two answers are the same line, no fill is made and no permit, form or submission event is written.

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
        # a permit's steps are the holder's own (clause 5 leaves pnair some): only the steps of a
        # permit the person acted on are set aside; any other row must be the same for both
        shared = []
        for name, (_, body) in zip(outsiders, seen, strict=True):
            own = {
                str(r["key"])
                for r in world.rows(
                    "SELECT DISTINCT c.key AS key FROM events e JOIN cur_core_record c "
                    "ON c.id = e.stream_id WHERE e.actor = :a",
                    a=f"user:{name}",
                )
            }
            shared.append(
                [r for r in body["rows"] if not (r["kind"] == "step" and r.get("key") in own)]
            )
        check(shared[0] == shared[1], "two people not asked get the same bytes")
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


def leg_msg() -> str:
    from p2_siteforms_c05_permit import (
        APPROVER,
        GENERAL_TICKS,
        RESTRICTED_DOCUMENT,
        key_of,
        typed,
    )
    from p2_siteforms_c06_confirm import say, wire

    world = World()
    try:
        binding = world.ensure_bound(PEOPLE["sms_foreman"], "fake-sms")
        wire(world)
        restricted = str(
            world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=RESTRICTED_DOCUMENT)
        )
        permit = str(
            world.api(APPROVER).ok(
                "RequestPermit",
                SCOPE,
                permit_kind="general",
                for_record_id=restricted,
                **typed(holder="user:ipetrov"),
            )["stream_id"]
        )
        world.api(PEOPLE["authority"]).ok("ApprovePermit", SCOPE, permit=permit)
        world.api(PEOPLE["authority"]).ok(
            "IssuePermit", SCOPE, permit=permit, precautions=GENERAL_TICKS
        )
        world.quiet_outboxes()
        kinds = (
            "event_type LIKE 'Permit.%' OR event_type LIKE 'Form.%' "
            "OR event_type LIKE 'Submission.%'"
        )
        events = int(world.scalar(f"SELECT COUNT(*) FROM events WHERE {kinds}"))
        hidden_line = say(world, f"FILL ptw-sign-on {key_of(world, permit)}")
        missing_line = say(world, f"FILL ptw-sign-on {PROJECT}-PTW-9999")
        check(len(hidden_line) == len(missing_line) == 1, "each text is answered by one line")
        check(
            hidden_line == missing_line, "a permit rgarcia cannot read is answered as an absent one"
        )
        check(
            world.scalar("SELECT COUNT(*) FROM ch_form_fill WHERE binding_id = :b", b=binding) == 0,
            "no fill was made",
        )
        check(
            int(world.scalar(f"SELECT COUNT(*) FROM events WHERE {kinds}")) == events,
            "and no event of a permit, form or submission was written",
        )
    finally:
        world.close()
    return "FILL ptw-sign-on for a permit rgarcia cannot read is the line of an absent key"


def hidden() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"hidden": hidden}
