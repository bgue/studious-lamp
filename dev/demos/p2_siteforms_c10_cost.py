"""P2-SITEFORMS clause 10, cost (unit U4b2, part 2: metering).

Every prompt and every reply of a fill goes through the one reply door, which counts it in the
monthly meter by segments. ``rgarcia`` fills ``cost-check`` (four numbers) by text:

* the meter moves by exactly the segments of the lines the fake SMS delivered, from the first
  question to the review;
* a spent monthly budget holds the next prompt: nothing is sent, nothing is metered, the fill does
  not move and holds only the answers given; the discard line (essential) still goes;
* a day cap of two holds a non-prompt line (``FORMS``) but not the prompts of the fill the person
  started: all four questions and the review arrive.

NOT in this clause: the one "capped" line with the web link for a fill held at the hard stop. It
needs an essential or prompt exception the fixed set of six does not allow; it is the open question
of S7b (report, Blocked).

Run from ``dev/demos``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from p2_field_world import NUMBERS
from p2_siteforms_c06_confirm import wire
from p2_siteforms_c07_stop import question
from p2_siteforms_world import PEOPLE, SCOPE, ZONE, World, check
from tl_core.channels.notify.caps import month_of
from tl_core.channels.notify.send import project_key

CODE = "cost-check"
HEAD = "Throughline: Question "
BUDGET = "channel.volume.monthly_cap_units"
PER_DAY = "channel.notices.per_person_per_day"
DEFAULT_BUDGET = 2000  # the platform default; the demo restores it


def units(world: World) -> int:
    """The units the replies of a person (scope ``company``) have used this month: the number the
    budget stop compares with its cap."""
    return int(
        world.scalar(
            "SELECT COALESCE(SUM(units), 0) FROM ch_meter WHERE project = :p AND month = :m",
            p=project_key("company"),
            m=month_of(world.clock(), ZONE),
        )
    )


def texts(world: World) -> list[str]:
    return world.lines("fake-sms", to=NUMBERS["rgarcia"])


def publish_and_distribute(world: World) -> None:
    fields = [question(f"n{i}", f"Reading {i}?", "number", min=0, max=99) for i in range(1, 5)]
    made = world.api(PEOPLE["author"]).ok(
        "DraftFormTemplate",
        title="Cost check",
        form_code=CODE,
        channels=["web", "message"],
        fields=fields,
    )
    world.api(PEOPLE["authority"]).ok("PublishFormTemplate", template_id=made["stream_id"])
    world.api(PEOPLE["controller"]).ok(
        "DistributeForm",
        SCOPE,
        form_code=CODE,
        audience=[f"account:{PEOPLE['sms_foreman']}"],
        cadence="once",
        surfaces=["web", "message"],
        active_from=(world.clock().date() - timedelta(days=1)).isoformat(),
        heading="Cost check",
    )


def say(world: World, text: str) -> list[str]:
    before = len(texts(world))
    world.inbound("fake-sms", NUMBERS["rgarcia"], text)
    return texts(world)[before:]


def fill_row(world: World, binding: str) -> dict[str, Any] | None:
    found = world.rows("SELECT * FROM ch_form_fill WHERE binding_id = :b", b=binding)
    return found[0] if found else None


def leg_cost() -> str:
    world = World()
    try:
        binding = world.ensure_bound("rgarcia", "fake-sms")
        wire(world)  # the setting on, the handlers in the env, a day cap of 100
        publish_and_distribute(world)
        world.quiet_outboxes()

        # a. the meter moves by the segments delivered
        base = units(world)
        (first,) = say(world, f"FILL {CODE}")
        check(first.startswith(f"{HEAD}1 of 4"), "FILL asks the first question")
        for n in range(1, 5):
            say(world, str(n))
        review = texts(world)[-1]
        check("Reply YES " in review, "the fourth answer ends in the review line")
        delivered = sum(world.segments(body) for body in texts(world))
        check(
            units(world) - base == delivered,
            f"the meter moved by {delivered} units, the segments of the {len(texts(world))} lines",
        )
        say(world, "NO")
        check(fill_row(world, binding) is None, "NO discards the fill")

        # b. a spent monthly budget holds the next prompt; the fill does not move
        say(world, f"FILL {CODE}")
        say(world, "1")
        world.set_setting(BUDGET, units(world))
        spent = units(world)
        check(say(world, "2") == [], "with the budget spent the next prompt is not sent")
        row = fill_row(world, binding)
        check(
            row is not None and str(row["answers_json"]).count('"q"') == 1,
            "the held answer is not kept: the fill holds the one answer given before",
        )
        check(units(world) == spent, "and nothing more was metered")
        check(len(say(world, "NO")) == 1, "the discard line is essential: it still goes")
        world.set_setting(BUDGET, DEFAULT_BUDGET)

        # c. the day cap holds a non-prompt line, not the prompts of a fill the person started
        world.set_setting(PER_DAY, 2)
        got = say(world, f"FILL {CODE}")
        for n in range(1, 5):
            got += say(world, str(n))
        check(len(got) == 5, "all four questions and the review arrive past a day cap of 2")
        check(say(world, "FORMS") == [], "but a non-prompt line (the list) is held by the cap")
        say(world, "NO")
        world.set_setting(PER_DAY, 100)
    finally:
        world.close()
    return (
        "the meter moves by the segments delivered; a spent budget holds a prompt and the fill "
        "waits; a day cap of two holds the list but not the questions"
    )


def cost() -> str:
    legs: list[Callable[[], str]] = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"cost": cost}
