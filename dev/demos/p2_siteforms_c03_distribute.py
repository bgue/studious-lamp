"""P2-SITEFORMS clause 3, distribute (unit U3: the web legs).

``lhartmann`` distributes ``daily-prestart`` (made by clause 1) to ``account:rgarcia`` and
``account:cbrooks``, each shift, due 06:30, on the web and by message. ``cbrooks`` sees it on
``GET /forms/my``, fills it, and the key is ``P200-PSC-0001`` (the numbering code of the lineage);
``pnair``, who was not asked, does not see it and gets the bytes of a person who was never
addressed. On the injected clock the form is sent for this shift and listed again for the next.

Decision D2 (the plan's ``role:foreman`` names no module role: the roles are ``viewer``, ``user``,
``superuser`` and ``project_admin``, and ``pnair``, a foreman in the seed, holds ``user`` like
everyone) makes the audience the two accounts; ``resolve_audience`` still reads ``role:`` and
``word:`` entries, and the unit tests cover them.

The "form due" text at 06:30 is ``leg_u4_due`` (P2-SITEFORMS-S7b): the job runs on an injected
clock, as the notice worker does; no scheduler is built. The clause runs every leg it finds, in name
order. Each leg is a command or a read of the JSON API as a roster person; the shift is read through
``my_forms`` with an injected ``now``, because the routes read the server's clock.

Run from ``dev/demos``; the shared helpers (``prestart_answers``, ``ensure_prestart``) are used by
clauses 4 and 8 too.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from p2_field_world import CHAT_IDS, NUMBERS
from p2_siteforms_world import FORM_CODES, PEOPLE, PROJECT, SCOPE, ZONE, World, check

HEADING = "Daily pre-start"
DUE = "06:30"
FIRST_KEY = f"{PROJECT}-PSC-0001"
SHIFT = timedelta(hours=12)  # the shipped shift: 06:00 start, 12 hours


def today() -> str:
    """The site's day: in the evening the UTC day is already the next one, and the text notice, that
    reads the site's zone, would not send for a distribution that starts then."""
    return datetime.now(ZoneInfo(ZONE)).date().isoformat()


def ensure_prestart(world: World) -> None:
    """``daily-prestart`` is Published (clause 1 makes it, published by the administrator;
    run alone, ``define()`` is called here)."""
    found = world.rows(
        "SELECT t.id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=FORM_CODES["prestart"],
    )
    if not found:
        from p2_siteforms_c01_define import define

        define()


def prestart_answers(scaffold: str) -> list[dict[str, Any]]:
    """The answers of ``daily-prestart``: the scaffold by id, a time, a hazard."""
    return [
        {"q": "scaffold", "value": scaffold, "note": None},
        {"q": "started", "value": "06:15", "note": None},
        {"q": "hazard", "value": "Lifting", "note": None},
    ]


def scaffold_ids(world: World) -> list[str]:
    return [
        str(r["id"])
        for r in world.rows(
            "SELECT id FROM cur_core_record WHERE type = 'scaffold.Scaffold' AND scope = :s "
            "AND NOT voided ORDER BY key",
            s=SCOPE,
        )
    ]


def template_of(link: str) -> str:
    """The template id in a row's web path ``/web/forms/t/<id>?project=P200``."""
    return link.removeprefix("/web/forms/t/").partition("?")[0]


def fill(world: World, person: str, template: str) -> Any:
    """Submit ``daily-prestart`` as ``person`` about the first scaffold the form accepts."""
    who = world.api(person)
    refusals: list[str] = []
    for scaffold in scaffold_ids(world):
        status, body = who.command(
            "SubmitForm", SCOPE, template_id=template, answers=prestart_answers(scaffold)
        )
        if status == 200:
            return body
        refusals.append(f"{status} {str(body)[:80]}")
    raise AssertionError(f"no scaffold of {PROJECT} was accepted as the answer: {refusals[:2]}")


def rows_of(world: World, person: str) -> list[dict[str, Any]]:
    status, body = world.api(person).get("/forms/my", project=PROJECT)
    check(status == 200, f"GET /forms/my as {person} answered {status}")
    return list(body["rows"])


def distributed(rows: list[dict[str, Any]], heading: str = HEADING) -> list[dict[str, Any]]:
    return [r for r in rows if r["kind"] == "distribution" and r["label"] == heading]


def leg_u3() -> str:
    world = World()
    try:
        ensure_prestart(world)
        controller = world.api(PEOPLE["controller"])
        asked = (PEOPLE["sms_foreman"], PEOPLE["web_foreman"])
        made = controller.ok(
            "DistributeForm",
            SCOPE,
            form_code=FORM_CODES["prestart"],
            audience=[f"account:{name}" for name in asked],
            cadence="each_shift",
            due_time=DUE,
            surfaces=["web", "message"],
            active_from=today(),
            heading=HEADING,
        )
        check(
            str(made["key"]).startswith(f"{PROJECT}-FDS-"),
            f"lhartmann distributes daily-prestart: key {made['key']}",
        )
        rows = distributed(rows_of(world, PEOPLE["web_foreman"]))
        check(len(rows) == 1, "cbrooks sees the form on GET /forms/my")
        (row,) = rows
        check(
            row["due_time"] == DUE
            and row["links"]["message"] is True
            and row["key"] == made["key"],
            "the row carries the due time 06:30, the message flag and the distribution key",
        )
        template = template_of(row["links"]["web"])
        status, page = world.web(PEOPLE["web_foreman"]).get(row["links"]["web"])
        check(status == 200, f"the row's web link opens the fill page (answered {status})")
        sent = fill(world, PEOPLE["web_foreman"], template)
        check(sent["key"] == FIRST_KEY, f"cbrooks fills it: the key is {sent['key']}")
        check(
            not distributed(rows_of(world, PEOPLE["web_foreman"])),
            "sent for this shift, it leaves cbrooks's list",
        )
        check(
            len(distributed(rows_of(world, PEOPLE["sms_foreman"]))) == 1,
            "rgarcia, also asked, still has it: a submission counts for its author only",
        )
        before = rows_of(world, PEOPLE["chat_worker"])
        check(
            not distributed(before) and not distributed(rows_of(world, PEOPLE["approver"])),
            "pnair, not asked, does not see it (nor does lchen)",
        )
        status, mine = world.api(PEOPLE["chat_worker"]).get("/forms/my", project=PROJECT)
        status2, other = world.api(PEOPLE["approver"]).get("/forms/my", project=PROJECT)
        # Since this leg was written the permit and route form sources add `step` rows for a
        # person who holds a permit or an assignment (pnair holds hand-backs; lchen holds none), so
        # whole bodies differ legitimately. What a person never asked must not get is the
        # distribution (no distribution row; neither body names the heading or the key) nor
        # anyone else's step rows (lchen's answer is empty, and no key of pnair's is in it).
        check(
            status == status2 == 200
            and not [r for r in mine["rows"] + other["rows"] if r["kind"] == "distribution"]
            and HEADING not in str(mine) + str(other)
            and str(made["key"]) not in str(mine) + str(other)
            and other["rows"] == []  # lchen holds no permit and no assignment
            and not {r["key"] for r in mine["rows"]} & {r["key"] for r in other["rows"]}
            and other["total"] == 0,
            "two readers never asked get no distribution and none of pnair's step rows",
        )
        _next_shift(world, str(sent["stream_id"]))
    finally:
        world.close()
    return (
        f"daily-prestart distributed to rgarcia and cbrooks each shift; cbrooks filled it as "
        f"{FIRST_KEY}; pnair does not see it; the next shift lists it again"
    )


WEB_HEADING = "Pre-start on the phone"


def leg_web_my() -> str:
    """The web leg of the landing page: ``GET /web/forms/my`` lists a distribution for a person
    asked, with its heading and a link to the fill page, and shows no "Due" group to a person not
    asked. Its own heading, so the rows of ``leg_u3`` do not decide it. The person asked is
    ``rgarcia``, not ``cbrooks``: ``leg_u3`` runs first and ``cbrooks`` sent ``daily-prestart``
    for this shift there, and a submission of a form code settles every distribution of that code
    in the period. ``pnair`` holds permits, so the page lists her hand-back rows ("On your
    records") and the empty text is not hers to read: the check is that no heading and no Due
    group reach her."""
    world = World()
    try:
        ensure_prestart(world)
        controller = world.api(PEOPLE["controller"])
        controller.ok(
            "DistributeForm",
            SCOPE,
            form_code=FORM_CODES["prestart"],
            audience=[f"account:{PEOPLE['sms_foreman']}"],
            cadence="each_shift",
            due_time=DUE,
            surfaces=["web", "message"],
            active_from=today(),
            heading=WEB_HEADING,
        )
        status, body = world.web(PEOPLE["sms_foreman"]).get(f"/web/forms/my?project={PROJECT}")
        check(status == 200, f"rgarcia opens /web/forms/my (answered {status})")
        check(
            WEB_HEADING in body
            and "<h2>Due</h2>" in body
            and 'href="/web/forms/t/' in body
            and "due 06:30" in body,
            "rgarcia's landing page holds the heading, the due time and an anchor to the fill page",
        )
        status, body = world.web(PEOPLE["chat_worker"]).get(f"/web/forms/my?project={PROJECT}")
        check(status == 200, f"pnair opens /web/forms/my (answered {status})")
        check(
            WEB_HEADING not in body and HEADING not in body and "<h2>Due</h2>" not in body,
            "pnair, not asked, gets no heading and no Due group",
        )
    finally:
        world.close()
    return (
        "the phone landing page lists the pre-start for rgarcia with an Open link; pnair, not "
        "asked, gets no Due group"
    )


def _next_shift(world: World, submission: str) -> None:
    """The injected clock: the form just sent is not due this shift, and is due the next."""
    from tl_core import confidentiality as cf
    from tl_core import sitetime
    from tl_mod_forms.my_forms import my_forms

    sent_at = world.scalar(
        "SELECT recorded_at FROM events "
        "WHERE stream_id = :i AND event_type = 'Submission.Submitted'",
        i=submission,
    )
    moment = (
        sent_at
        if isinstance(sent_at, datetime)
        else datetime.fromisoformat(str(sent_at).replace("Z", "+00:00"))
    )
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    with world.backend(True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{PEOPLE['web_foreman']}")

        def listed(now: datetime) -> bool:
            local = sitetime.site_now(uow.conn(), SCOPE, now)
            page = my_forms(uow.conn(), viewer, local.date(), local, scope=SCOPE)
            return any(r.label == HEADING for r in page.rows)

        check(not listed(moment), "the same shift: not listed again")
        check(listed(moment + SHIFT), "on the injected clock the next shift lists it again")
        check(listed(moment + timedelta(days=1)), "and so does the next day")


MSG_HEADING = "Pre-start by text"


def leg_u4_due() -> str:
    """The form due text: at 06:30 ``rgarcia`` (SMS) gets one fixed line naming the distribution's
    key; ``pnair``, bound in chat but not asked, gets none; ``cbrooks`` (chat), who submitted this
    period, gets none; a second run, minutes later, sends nothing. Before 06:30 nothing is sent.
    The period is the day (the leg's own distribution is ``daily``), and the clock is the day's
    local date of the real clock, because a submission is stamped by the real clock."""
    from tl_adapters.db import open_uow
    from tl_mod_forms import due_notice

    world = World()
    try:
        ensure_prestart(world)
        for person, adapter, address in (
            (PEOPLE["sms_foreman"], "fake-sms", None),
            (PEOPLE["chat_worker"], "fake-chat", None),
            (PEOPLE["web_foreman"], "fake-chat", "cb-2004"),
        ):
            world.ensure_bound(person, adapter, address)
        made = world.api(PEOPLE["controller"]).ok(
            "DistributeForm",
            SCOPE,
            form_code=FORM_CODES["prestart"],
            audience=[f"account:{PEOPLE['sms_foreman']}", f"account:{PEOPLE['web_foreman']}"],
            cadence="daily",
            due_time=DUE,
            surfaces=["web", "message"],
            active_from=today(),
            heading=MSG_HEADING,
        )
        key = str(made["key"])
        template = template_of(
            next(r for r in rows_of(world, PEOPLE["sms_foreman"]) if r["key"] == key)["links"][
                "web"
            ]
        )
        if not world.rows(
            "SELECT 1 FROM events e JOIN cur_forms_submission s ON s.id = e.stream_id "
            "WHERE e.event_type = 'Submission.Submitted' AND s.author = :a",
            a=f"user:{PEOPLE['web_foreman']}",
        ):
            fill(world, PEOPLE["web_foreman"], template)  # leg_u3 did it; alone, here
        local = datetime.now(ZoneInfo(ZONE))

        def run(hour: int, minute: int) -> Any:
            world.clock.set(local.replace(hour=hour, minute=minute, second=0, microsecond=0))
            return due_notice.run_due(
                lambda **kw: open_uow(world.target, **kw), world.notice_env(), world.clock()
            )

        where = {
            PEOPLE["sms_foreman"]: NUMBERS["rgarcia"],
            PEOPLE["chat_worker"]: CHAT_IDS["pnair"],
            PEOPLE["web_foreman"]: "cb-2004",
        }

        def mine(person: str) -> list[str]:
            """The lines naming this distribution that reached the person's address."""
            return [
                e.message.body
                for e in (*world.sms.outbox, *world.chat.outbox)
                if e.message.to is not None
                and e.message.to.value == where[person]
                and key in e.message.body
            ]

        world.quiet_outboxes()
        run(6, 0)
        check(not mine(PEOPLE["sms_foreman"]), "at 06:00, before the due time, nothing is sent")
        run(6, 45)  # (the switch is off, as on a new site)
        check(not mine(PEOPLE["sms_foreman"]), "with forms.message.enabled off nothing is sent")
        world.set_setting("forms.message.enabled", True)
        run(6, 50)
        (line,) = mine(PEOPLE["sms_foreman"])
        check(
            line.startswith(f"Throughline: form {key} is due. Reply FORMS to see it.")
            and MSG_HEADING not in line,
            "with the switch on rgarcia gets the one fixed text: the key, no heading",
        )
        check(
            not mine(PEOPLE["chat_worker"]) and not mine(PEOPLE["web_foreman"]),
            "pnair, not asked, and cbrooks, who submitted, get none",
        )
        before = len(world.sms.outbox) + len(world.chat.outbox)
        run(7, 15)
        check(
            len(world.sms.outbox) + len(world.chat.outbox) == before,
            "a second run in the period sends nothing",
        )
    finally:
        world.close()
    return f"at 06:30 rgarcia is texted once that {MSG_HEADING!r} is due; pnair and cbrooks are not"


def distribute() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"distribute": distribute}
