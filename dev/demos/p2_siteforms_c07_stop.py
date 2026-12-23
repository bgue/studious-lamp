"""P2-SITEFORMS clause 7, stop (unit U4b1): STOP and HALT win inside a fill.

``rgarcia`` fills ``toolbox-check`` by text. ``valve stop`` is an answer (its first word is not a
reserved word); ``stop valve swap`` is an opt-out (its first word is): one line, the fill variant of
the opt-out line, the fill and its answers gone. ``START`` and a new fill start from nothing. A
``HALT crane zone B`` in the middle of the second fill takes the plan slot, the fill waits
unchanged, the ``Y`` suspends the permits, and the next answer lands on the question the fill was
on. No event, notice, session or feed row ever holds an answer.

Run from ``dev/demos``. The handlers are the ones of ``formfill.bind`` over the forms module's own
catalog; the env is the P2-FIELD world's with the two fields replaced.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from p2_field_world import NUMBERS
from p2_siteforms_world import PEOPLE, SCOPE, World, check
from tl_core.channels.formfill import bind
from tl_mod_forms import message_catalog

CODE = "toolbox-check"
OPTOUT_FILL_TAIL = "Your form was not sent and its answers are deleted."
ANSWER_MARKER = "zq-valve-7731"
HEAD = "Throughline: Question "


def question(fid: str, text: str, kind: str, **more: Any) -> dict[str, Any]:
    """One format 2 question with every key written out."""
    base: dict[str, Any] = {
        "id": fid,
        "text": text,
        "kind": kind,
        "required": True,
        "unit": None,
        "min": None,
        "max": None,
        "choices": None,
        "fails_when": None,
        "section": None,
        "help": None,
        "visible_when": None,
    }
    base.update(more)
    return base


def wire(world: World) -> None:
    """The fill handlers into the world's env (a driver never imports ``receive``)."""
    world.set_setting("forms.message.enabled", True)  # off by default (S7)
    handlers = bind(message_catalog.catalog())
    world.receive_env = dataclasses.replace(
        world.receive_env, form_verb=handlers.form_verb, form_answer=handlers.form_answer
    )


def publish_and_distribute(world: World) -> None:
    """``toolbox-check`` (a company template, published by the administrator) distributed to
    ``rgarcia`` by the project controller, by message."""
    author = world.api(PEOPLE["author"])
    made = author.ok(
        "DraftFormTemplate",
        title="Toolbox check",
        form_code=CODE,
        channels=["web", "message"],
        fields=[
            question("job", "What is being worked on?", "text"),
            question("clear", "Is the zone barricaded?", "yes_no_na"),
            question("crew", "How many people are in the zone?", "number", min=0, max=20),
        ],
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
        heading="Toolbox check",
    )


def fill_of(world: World, binding: str) -> dict[str, Any] | None:
    found = world.rows("SELECT * FROM ch_form_fill WHERE binding_id = :b", b=binding)
    return found[0] if found else None


def texts(world: World) -> list[str]:
    return world.lines("fake-sms", to=NUMBERS["rgarcia"])


def stop() -> str:
    world = World()
    try:
        world.work()  # the seeded history is read before anyone is bound
        binding = world.ensure_bound("rgarcia", "fake-sms")
        world.set_setting(
            "channel.notices.per_person_per_day", 100
        )  # the default of 6 stops a fill
        publish_and_distribute(world)
        wire(world)
        world.quiet_outboxes()
        who = NUMBERS["rgarcia"]

        world.inbound("fake-sms", who, "FORMS")
        check(CODE in texts(world)[-1], "FORMS lists toolbox-check for rgarcia")
        world.inbound("fake-sms", who, "FILL 1")
        check(texts(world)[-1].startswith(f"{HEAD}1 of 3"), "FILL 1 asks the first question")
        world.inbound("fake-sms", who, f"valve stop {ANSWER_MARKER}")
        row = fill_of(world, binding)
        check(
            row is not None and ANSWER_MARKER in str(row["answers_json"]),
            "valve stop is an answer: the fill holds it and the person is not opted out",
        )
        check(texts(world)[-1].startswith(f"{HEAD}2 of 3"), "and the second question is asked")

        # a. stop wins inside the fill: one line, the fill variant, the row gone
        sent = len(texts(world))
        world.inbound("fake-sms", who, "stop valve swap")
        check(len(texts(world)) == sent + 1, "stop valve swap sends exactly one line")
        check(
            texts(world)[-1].endswith(OPTOUT_FILL_TAIL) and "Reply START" in texts(world)[-1],
            "that line is the opt-out line with the fill sentence added",
        )
        check(fill_of(world, binding) is None, "the fill and its answers are gone")
        check(
            world.one("SELECT consent FROM cur_channel_binding WHERE id = :b", b=binding)["consent"]
            == "opted_out",
            "the binding is opted out",
        )
        world.inbound("fake-sms", who, "1")
        check(len(texts(world)) == sent + 1, "an opted-out binding is sent nothing more")

        # b. START and a new fill begin from nothing
        world.inbound("fake-sms", who, "START")
        world.inbound("fake-sms", who, "FILL 1")
        row = fill_of(world, binding)
        check(
            row is not None and row["answers_json"] == "[]",
            "after START a new fill holds none of the old answers",
        )
        check(texts(world)[-1].startswith(f"{HEAD}1 of 3"), "and it begins at the first question")
        world.inbound("fake-sms", who, "valve stop again")
        world.inbound("fake-sms", who, "Y")
        row = fill_of(world, binding)
        check(
            row is not None and str(row["state_json"]).count('"at":"crew"') == 1,
            "two answers in, the fill waits at the third question",
        )

        # c. HALT takes the plan slot; the fill waits unchanged; the next answer lands where it was
        before = dict(row)
        world.clock.advance(minutes=2)
        suspended = len(world.rows("SELECT 1 FROM events WHERE event_type = 'Permit.Suspended'"))
        world.inbound("fake-sms", who, "HALT crane zone B")
        check("Reply Y to suspend" in texts(world)[-1], "HALT answers the stop-work echo")
        mid = fill_of(world, binding)
        check(
            mid is not None
            and all(
                mid[k] == before[k] for k in ("fill_id", "touched_at", "state_json", "answers_json")
            ),
            "the fill is unchanged: same fill, same answers, same place, same touch time",
        )
        world.inbound("fake-sms", who, "Y")
        now = len(world.rows("SELECT 1 FROM events WHERE event_type = 'Permit.Suspended'"))
        check(now > suspended, "the Y suspends the permits of crane zone B")
        after = fill_of(world, binding)
        check(
            after is not None and after["touched_at"] == before["touched_at"],
            "the Y went to the stop-work: the fill was not touched",
        )
        world.inbound("fake-sms", who, "4")
        row = fill_of(world, binding)
        check(
            row is not None
            and '"value":4' in str(row["answers_json"])
            and '"crew"' in str(row["answers_json"]),
            "the next answer lands on the question the fill was on",
        )
        check("Reply YES " in texts(world)[-1], "and the questions end in the review")
        leaked = world.scalar(
            "SELECT COUNT(*) FROM events WHERE CAST(payload AS TEXT) LIKE :m",
            m=f"%{ANSWER_MARKER}%",
        )
        check(leaked == 0, "no event holds an answer")
        world.inbound("fake-sms", who, "NO")  # the fill is not left for the clauses after this one
        check(fill_of(world, binding) is None, "NO discards the fill: the demo leaves none")
    finally:
        world.close()
    return (
        "stop valve swap opts out and deletes the fill (the fill variant of the line); "
        "HALT takes the plan slot and the fill carries on after the Y"
    )


CLAUSES: dict[str, Callable[[], str]] = {"stop": stop}
