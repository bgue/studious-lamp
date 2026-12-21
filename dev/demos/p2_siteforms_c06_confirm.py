"""P2-SITEFORMS clause 6, confirm (unit U4b2: the keyed confirm and the run as the person).

A finished fill ends in one review line with a four-digit code. ``rgarcia`` texts
``FILL ptw-hot-work-request`` and answers the five questions: a bare ``Y`` and a bare code confirm
nothing; three wrong codes void the review and the right one then confirms nothing; a redelivered
``YES <code>`` writes one permit; ``YES`` after 30 idle minutes is refused and nothing is written.
A sign-on by text whose permit is suspended between the review and the ``YES`` answers "that
changed" and signs on nobody. An issue form asked for by key answers the web link and runs nothing.

Run from ``dev/demos``. ``wire`` (also used by clauses 5 and 8) turns the setting on and gives the
world's env the four form handlers over the forms module's own catalog.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from p2_field_world import NUMBERS
from p2_siteforms_world import PEOPLE, SCOPE, World, check
from tl_core.channels.formfill import bind, bind_confirm
from tl_mod_forms import message_catalog

REQUEST = "ptw-hot-work-request"
CODE = re.compile(r"YES ([0-9]{4})")
ANSWERS = ("Pipe rack, bay 4", "Weld the support at bay 4", "1", "Ana Ruiz", "1")
APPROVER = "ipetrov"
GENERAL_TICKS = ["jha_attached"]
EXPIRED_TEXT = "no longer waiting"
IDLE_TEXT = "no longer open"
CHANGED_TEXT = "that changed"


def wire(world: World) -> None:
    """The setting on, and the four form handlers in the world's env (a driver never imports
    ``receive``)."""
    world.set_setting("forms.message.enabled", True)
    world.set_setting("channel.notices.per_person_per_day", 100)  # a fill is many lines
    verbs = bind(message_catalog.catalog())
    confirm = bind_confirm(message_catalog.catalog())
    world.receive_env = dataclasses.replace(
        world.receive_env,
        form_verb=verbs.form_verb,
        form_answer=verbs.form_answer,
        form_confirm=confirm.form_confirm,
        form_press=confirm.form_press,
    )


def texts(world: World, who: str = "rgarcia") -> list[str]:
    return world.lines("fake-sms", to=NUMBERS[who])


def say(world: World, text: str, who: str = "rgarcia", **kw: Any) -> list[str]:
    """Text ``text`` as ``who``; the lines it drew."""
    before = len(texts(world, who))
    world.inbound("fake-sms", NUMBERS[who], text, **kw)
    return texts(world, who)[before:]


def to_review(world: World) -> str:
    """``rgarcia`` answers the request form of a hot work permit; the code of the review."""
    say(world, f"FILL {REQUEST}")
    last: list[str] = []
    for answer in ANSWERS:
        last = say(world, answer)
    found = CODE.search(last[-1])
    check(found is not None, "the last answer is answered by the review line with a code")
    assert found is not None
    return found.group(1)


def permits_by(world: World, who: str, event: str = "Permit.Requested") -> int:
    return len(
        world.rows(
            "SELECT 1 FROM events WHERE event_type = :t AND actor = :a AND source LIKE 'channel:%'",
            t=event,
            a=f"user:{who}",
        )
    )


def fill_count(world: World, binding: str) -> int:
    return int(world.scalar("SELECT COUNT(*) FROM ch_form_fill WHERE binding_id = :b", b=binding))


def leg_guards() -> str:
    world = World()
    try:
        binding = world.ensure_bound("rgarcia", "fake-sms")
        wire(world)
        world.quiet_outboxes()
        before = permits_by(world, "rgarcia")
        code = to_review(world)
        wrong = f"{(int(code) + 1) % 10000:04d}"
        hint = say(world, "Y")
        check(
            len(hint) == 1 and "reply YES and your code" in hint[0],
            "a bare Y gets the hint and confirms nothing",
        )
        check(
            len(say(world, code)) == 1 and permits_by(world, "rgarcia") == before,
            "a bare code without YES is no try and sends nothing",
        )
        for _ in range(3):
            last = say(world, f"YES {wrong}")
        check("too many wrong codes" in last[-1], "the third wrong code voids the review")
        check(
            EXPIRED_TEXT in say(world, f"YES {code}")[-1]
            and permits_by(world, "rgarcia") == before,
            "and the right code then confirms nothing",
        )
        say(world, "NO")
        check(fill_count(world, binding) == 0, "NO drops the fill and its answers")

        code = to_review(world)
        say(world, f"YES {code}", message_id="redelivered-yes-1")
        check(permits_by(world, "rgarcia") == before + 1, "YES with the code raises one permit")
        check(
            say(world, f"YES {code}", message_id="redelivered-yes-1") == []
            and permits_by(world, "rgarcia") == before + 1,
            "a redelivered YES writes nothing and answers nothing",
        )
        check(
            EXPIRED_TEXT in say(world, f"YES {code}")[-1]
            and permits_by(world, "rgarcia") == before + 1,
            "a second YES is refused",
        )

        code = to_review(world)
        world.clock.advance(minutes=31)
        check(
            IDLE_TEXT in say(world, f"YES {code}")[-1]
            and permits_by(world, "rgarcia") == before + 1
            and fill_count(world, binding) == 0,
            "YES after 30 idle minutes is refused, nothing is written, the fill is gone",
        )
    finally:
        world.close()
    return "a bare Y, wrong codes, a redelivered YES and an idle YES confirm nothing twice"


def leg_changed() -> str:
    world = World()
    try:
        binding = world.ensure_bound("rgarcia", "fake-sms")
        wire(world)
        world.clock.set(datetime.now(UTC))  # the permit module judges its window on the real clock
        made = world.api(PEOPLE["web_foreman"]).ok(
            "RequestPermit",
            SCOPE,
            permit_kind="general",
            area="Yard",
            location_text="Laydown yard",
            work_description="Move the pipe racks",
            holder="user:cbrooks",
            needed_from=world.clock().date().isoformat(),
            needed_until=world.clock().date().isoformat(),
        )
        permit, key = str(made["stream_id"]), str(made["key"])
        world.api(APPROVER).ok("ApprovePermit", SCOPE, permit=permit)
        world.api(PEOPLE["authority"]).ok(
            "IssuePermit", SCOPE, permit=permit, precautions=GENERAL_TICKS
        )
        world.quiet_outboxes()
        say(world, f"FILL ptw-sign-on {key}")
        review = say(world, "on site, talk done")[-1]
        code = CODE.search(review)
        check(code is not None, "the sign-on form ends in a review with a code")
        assert code is not None
        world.api(APPROVER).ok("SuspendPermit", SCOPE, permit=permit, reason="wind")
        last = say(world, f"YES {code.group(1)}")
        check(CHANGED_TEXT in last[0], "a permit suspended after the review answers that changed")
        check(
            permits_by(world, "rgarcia", "Permit.SignedOn") == 0,
            "and nobody was signed on",
        )
        check(fill_count(world, binding) == 0, "the answers are gone with the fill")
        issue = say(world, f"FILL ptw-general-checks {key}")
        check(
            len(issue) == 1 and "web" in issue[0] and key in issue[0],
            "an issue form asked for by key answers the web link and starts nothing",
        )
        check(fill_count(world, binding) == 0, "no fill is left behind")
    finally:
        world.close()
    return "a permit suspended after the review answers that changed; an issue form gets the link"


def confirm() -> str:
    legs: list[Callable[[], str]] = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"confirm": confirm}
