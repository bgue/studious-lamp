"""P2-SITEFORMS clause 5, permit (unit U2b: the stage forms of a permit, JSON API and web legs).

``rgarcia`` raises a ``hot_work`` permit with the answers of the kind's request form (``fire_watch``
and ``combustibles`` beside the typed fields) and its pin; the controller ``ipetrov`` approves
(``lchen`` holds the module role ``user`` only, so the word ``permits.approve`` is not hers); a
passing gas test is recorded; ``mokafor`` issues with the kind's four precautions. ``pnair`` signs
on with the shared ``ptw-sign-on`` pin and the permit detail lists ``user:pnair``; a second sign-on
by ``pnair`` in the same shift is refused with the fixed text. ``lchen``, not the holder and no
controller, is refused a hand-back; ``rgarcia`` hands back with the note and the form's pin, and
``mokafor`` closes it. A permit for the restricted document ``P200-200-PID-4701`` (the seed holds no
restricted IWP, the document is its restricted record): a sign-on by a person who cannot read it and
a sign-on to an absent permit id get the same status and the same bytes.

The message leg (``leg_msg_permit``, unit U4b2): ``rgarcia`` texts ``FILL ptw-hot-work-request`` and
answers; the review and ``YES <code>`` raise the permit as ``user:rgarcia`` from source
``channel:<binding>``, one system line in its thread, no channel event holding an answer; the
approval and issue are the web's; ``pnair`` signs on in chat with the ``Send`` button; ``rgarcia``
hands back by text. (The shared sign-on and hand-back forms ask one optional and one required note.)

Imports the world helpers of the demo and nothing else of the platform: every write is a command of
the JSON API as a roster person. The pin of a stage form is read from the published template of the
shipped pack (``form_code``, ``template_version``, ``content_hash``), as a client would.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from p2_siteforms_world import FORM_CODES, PEOPLE, PROJECT, SCOPE, ZONE, World, check

HOT_WORK = "hot_work"
REQUEST_FORM = "ptw-hot-work-request"
HOT_WORK_TICKS = ["fire_watch", "extinguisher", "combustibles_cleared", "spark_containment"]
GENERAL_TICKS = ["jha_attached"]
APPROVER = "ipetrov"  # the controller of the permits module (c02's approver)
RESTRICTED_DOCUMENT = "P200-200-PID-4701"
ALREADY_SIGNED_ON = "you have already signed on this shift"
NOT_PARTY = "only the permit holder or a controller may do this to a permit"
ABSENT_ID = "01J000000000000000000000"


def pin_of(world: World, form_code: str) -> dict[str, Any]:
    """The pin of the published form ``form_code``: its code, version and content hash."""
    found = world.rows(
        "SELECT t.template_version AS v, t.content_hash AS h FROM cur_forms_template t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.form_code = :c AND r.status = 'Published' "
        "ORDER BY t.template_version DESC",
        c=form_code,
    )
    check(len(found) >= 1, f"{form_code} is a Published form of the shipped pack")
    return {"form_code": form_code, "version": int(found[0]["v"]), "template_hash": found[0]["h"]}


def detail(world: World, who: str, key: str) -> dict[str, Any]:
    status, body = world.api(who).get(f"/permits/{key}", project=PROJECT)
    check(status == 200 and isinstance(body, dict), f"GET /permits/{key} as {who}: {status}")
    return dict(body)


def key_of(world: World, permit: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=permit))


def typed(**more: Any) -> dict[str, Any]:
    today = datetime.now(ZoneInfo(ZONE)).date().isoformat()  # the day on the site
    return {
        "area": "Pipe rack, bay 4",
        "location_text": "Pipe rack, bay 4",
        "work_description": "Weld the support at bay 4",
        "holder": "user:rgarcia",
        "needed_from": today,
        "needed_until": today,
        **more,
    }


def leg_u2b() -> str:
    world = World()
    try:
        who = PEOPLE
        request_pin = pin_of(world, REQUEST_FORM)
        sign_on_pin = pin_of(world, FORM_CODES["sign_on"])
        hand_back_pin = pin_of(world, FORM_CODES["hand_back"])
        answers = [
            {"q": "fire_watch", "value": "Ana Ruiz, 30 minutes after", "note": None},
            {"q": "combustibles", "value": "yes", "note": "moved to the yard"},
        ]
        # 1. a request with the answers of its form, as the person who raises it
        made = world.api(who["sms_foreman"]).ok(
            "RequestPermit",
            SCOPE,
            permit_kind=HOT_WORK,
            request_pin=request_pin,
            answers=answers,
            **typed(),
        )
        permit, key = str(made["stream_id"]), str(made["key"])
        event = world.one(
            "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Permit.Requested'",
            i=permit,
        )
        check(
            "fire_watch" in str(event["payload"])
            and request_pin["template_hash"] in str(event["payload"]),
            "Permit.Requested carries the request pin and the two answers",
        )
        status, body = world.api(who["sms_foreman"]).command(
            "RequestPermit",
            SCOPE,
            permit_kind=HOT_WORK,
            request_pin={**request_pin, "template_hash": "0" * 64},
            answers=answers,
            **typed(),
        )
        check(
            status == 422 and "the form does not match this kind" in str(body),
            "a request with a wrong pin is refused with the one fixed text",
        )
        # 2. the controller approves, a gas test is recorded, the authority issues
        world.api(APPROVER).ok("ApprovePermit", SCOPE, permit=permit)
        world.api(who["web_foreman"]).ok(
            "RecordGasTest",
            SCOPE,
            permit=permit,
            instrument_text="Four-gas meter 7",
            o2_pct="20.9",
            lel_pct="0",
            h2s_ppm="0",
            co_ppm="0",
        )
        world.api(who["authority"]).ok(
            "IssuePermit", SCOPE, permit=permit, precautions=HOT_WORK_TICKS
        )
        check(
            world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=permit) == "Active",
            f"{key} is Active after the issue",
        )
        # 3. a sign-on with the shared form's pin; a second one in the shift is refused
        sign_on = {
            "permit": permit,
            "form_pin": sign_on_pin,
            "answers": [{"q": "note", "value": "on site, tool box talk done", "note": None}],
        }
        world.api(who["chat_worker"]).ok("SignOnPermit", SCOPE, **sign_on)
        shown = detail(world, who["chat_worker"], key)
        people = [s["person"] for s in shown["signons"]]
        check(people == ["user:pnair"], f"the detail of {key} lists the sign-on of pnair")
        check(
            "tool box talk" not in str(shown),
            "the answers of the sign-on form are not in the detail",
        )
        status, body = world.api(who["chat_worker"]).command("SignOnPermit", SCOPE, **sign_on)
        check(
            status == 422 and ALREADY_SIGNED_ON in str(body),
            f"a second sign-on by pnair in the same shift is refused ({status})",
        )
        check(
            [s["person"] for s in detail(world, who["chat_worker"], key)["signons"]] == people,
            "the refused sign-on left the list as it was",
        )
        # 4. a hand-back by a person who is not the holder is refused, the holder's goes through
        hand_back = {
            "permit": permit,
            "handback_note": "Site clear, extinguisher returned",
            "form_pin": hand_back_pin,
            "answers": [],
        }
        status, body = world.api(who["approver"]).command("HandBackPermit", SCOPE, **hand_back)
        check(
            status == 403 and NOT_PARTY in str(body),
            f"lchen, not the holder, is refused the hand-back ({status})",
        )
        world.api(who["sms_foreman"]).ok("HandBackPermit", SCOPE, **hand_back)
        world.api(who["authority"]).ok("ClosePermit", SCOPE, permit=permit)
        check(
            world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=permit) == "Closed",
            f"{key} is handed back by rgarcia and closed by mokafor",
        )
        # 5. hidden equals missing: a permit for a restricted record, a sign-on that cannot read it
        restricted = str(
            world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=RESTRICTED_DOCUMENT)
        )
        hidden = str(
            world.api(APPROVER).ok(
                "RequestPermit",
                SCOPE,
                permit_kind="general",
                for_record_id=restricted,
                **typed(holder="user:ipetrov"),
            )["stream_id"]
        )
        world.api(who["authority"]).ok("ApprovePermit", SCOPE, permit=hidden)
        world.api(who["authority"]).ok(
            "IssuePermit", SCOPE, permit=hidden, precautions=GENERAL_TICKS
        )
        general_pin = pin_of(world, FORM_CODES["sign_on"])
        blocked = world.api(who["web_foreman"]).command(
            "SignOnPermit", SCOPE, permit=hidden, form_pin=general_pin, answers=[]
        )
        absent = world.api(who["web_foreman"]).command(
            "SignOnPermit", SCOPE, permit=ABSENT_ID, form_pin=general_pin, answers=[]
        )
        check(
            blocked[0] == absent[0] == 404, f"the same status for both ({blocked[0]}, {absent[0]})"
        )
        check(
            str(blocked[1]) == str(absent[1]),
            "the same bytes for a sign-on to a permit that cannot be read and to an absent one",
        )
        check(
            world.rows(
                "SELECT 1 FROM events WHERE stream_id = :i AND event_type = 'Permit.SignedOn'",
                i=hidden,
            )
            == [],
            "and nothing was written for the hidden permit",
        )
    finally:
        world.close()
    return (
        "permit stage forms through the API: request with answers, sign-on once per shift, "
        "hand-back by the holder only, hidden equals missing"
    )


def leg_msg_permit() -> str:
    """A permit by text: request by SMS, sign-on in chat by a button, hand-back by SMS."""
    from p2_field_world import CHAT_IDS, NUMBERS
    from p2_siteforms_c06_confirm import ANSWERS, CODE, REQUEST, say, wire

    world = World()
    try:
        who = PEOPLE
        binding = world.ensure_bound(who["sms_foreman"], "fake-sms")
        world.ensure_bound(who["chat_worker"], "fake-chat")
        wire(world)
        world.clock.set(datetime.now(UTC))  # the permit module judges its window on the real clock
        world.set_setting("threads.enabled", True)
        world.set_setting("threads.enabled_types", ["permits.Permit"])
        world.quiet_outboxes()
        say(world, f"FILL {REQUEST}")
        for answer in ANSWERS:
            last = say(world, answer)
        found = CODE.search(last[-1])
        check(found is not None and "Pipe rack, bay 4" in last[-1], "the review shows the answers")
        assert found is not None
        done = say(world, f"YES {found.group(1)}")
        key = done[0].split(" as ")[-1].rstrip(".")
        check(key.startswith(f"{PROJECT}-PTW-"), f"YES with the code raised {key}")
        permit = str(world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=key))
        event = world.one(
            "SELECT actor, source FROM events WHERE stream_id = :i AND event_type = "
            "'Permit.Requested'",
            i=permit,
        )
        check(
            event["actor"] == f"user:{who['sms_foreman']}"
            and event["source"] == f"channel:{binding}",
            "it was raised as user:rgarcia from the source channel:<binding>",
        )
        posts = world.rows(
            "SELECT kind, body FROM cur_thread_message WHERE record_id = :i", i=permit
        )
        check(
            [p["kind"] for p in posts] == ["system"]
            and posts[0]["body"].startswith(f"Form {REQUEST} v1 sent by user:rgarcia via sms"),
            "the permit's thread holds exactly one system line and no answer",
        )
        check(
            world.rows(
                "SELECT 1 FROM events WHERE event_type LIKE 'Channel.%' AND "
                "CAST(payload AS TEXT) LIKE '%Weld the support%'"
            )
            == [],
            "no channel event holds an answer",
        )
        # approval, the gas test and the issue are the web's
        world.api(APPROVER).ok("ApprovePermit", SCOPE, permit=permit)
        world.api(who["web_foreman"]).ok(
            "RecordGasTest", SCOPE, permit=permit, instrument_text="Four-gas meter 7",
            o2_pct="20.9", lel_pct="0", h2s_ppm="0", co_ppm="0",
        )  # fmt: skip
        world.api(who["authority"]).ok(
            "IssuePermit", SCOPE, permit=permit, precautions=HOT_WORK_TICKS
        )
        # pnair signs on in chat: a note, then the Send button
        sender = CHAT_IDS[who["chat_worker"]]
        world.inbound("fake-chat", sender, f"FILL ptw-sign-on {key}")
        world.inbound("fake-chat", sender, "on site, tool box talk done")
        shown = world.chat.outbox[-1]
        check(
            [a.label for a in shown.message.actions] == ["Send", "Back", "Drop"],
            "the chat review carries three buttons",
        )
        world.press(sender, str(shown.receipt.provider_message_id), shown.message.actions[0].id)
        signed = world.rows(
            "SELECT actor, source FROM events WHERE stream_id = :i AND event_type = "
            "'Permit.SignedOn'",
            i=permit,
        )
        check(
            [r["actor"] for r in signed] == [f"user:{who['chat_worker']}"]
            and signed[0]["source"].startswith("channel:"),
            "the Send button signed on pnair, as pnair, from a channel source",
        )
        # rgarcia hands back by text: the required note, the review, the code
        say(world, f"FILL ptw-hand-back {key}")
        last = say(world, "Site clear, extinguisher returned")
        found = CODE.search(last[-1])
        check(found is not None, "the hand-back ends in a review with a code")
        assert found is not None
        say(world, f"YES {found.group(1)}")
        check(
            world.scalar(
                "SELECT COUNT(*) FROM events WHERE stream_id = :i AND event_type = "
                "'Permit.HandedBack'",
                i=permit,
            )
            == 1,
            f"{key} is handed back by rgarcia by text",
        )
        check(NUMBERS[who["sms_foreman"]] != sender, "the two people texted from two addresses")
    finally:
        world.close()
    return (
        "a permit by text: rgarcia requests it and hands it back by SMS, pnair signs on in chat "
        "with the Send button; the thread holds one system line, no event holds an answer"
    )


def leg_web_stage() -> str:
    """The sign-on page of a permit in a browser (S9 part A): ``/web/forms/for/<key>?stage=...``,
    its POST as the person, and the one 404 for a permit that cannot be read and an absent key."""
    world = World()
    try:
        who = PEOPLE
        permit = str(
            world.api(who["sms_foreman"]).ok(
                "RequestPermit", SCOPE, permit_kind="general", **typed()
            )["stream_id"]
        )
        key = key_of(world, permit)
        world.api(APPROVER).ok("ApprovePermit", SCOPE, permit=permit)
        world.api(who["authority"]).ok(
            "IssuePermit", SCOPE, permit=permit, precautions=GENERAL_TICKS
        )
        web = world.web(who["web_foreman"])
        page = f"/web/forms/for/{key}"
        status, shown = web.get(f"{page}?project={PROJECT}&stage=sign_on")
        check(status == 200, f"cbrooks opens the sign-on page of {key} ({status})")
        check(
            f"{page}/submit?project={PROJECT}&stage=sign_on" in shown.replace("&amp;", "&")
            and "_context" not in shown,
            "the page posts back to the same stage and holds no private context",
        )
        status, _ = web.get(f"{page}?project={PROJECT}&stage=bogus")
        check(status == 404, f"an unknown stage is the one 404 page ({status})")
        status, _, headers = web.post(
            f"{page}/submit?project={PROJECT}&stage=sign_on",
            draft_id="",
            answers_json='[{"q": "note", "value": "on site from the web", "note": null}]',
        )
        check(status == 303, f"the sign-on is sent from the page ({status})")
        check(
            [s["person"] for s in detail(world, who["web_foreman"], key)["signons"]]
            == ["user:cbrooks"],
            "the permit lists cbrooks, signed on by the page as the person",
        )
        hidden_doc = str(
            world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=RESTRICTED_DOCUMENT)
        )
        secret = str(
            world.api(APPROVER).ok(
                "RequestPermit",
                SCOPE,
                permit_kind="general",
                for_record_id=hidden_doc,
                **typed(holder="user:ipetrov"),
            )["stream_id"]
        )
        world.api(who["authority"]).ok("ApprovePermit", SCOPE, permit=secret)
        world.api(who["authority"]).ok(
            "IssuePermit", SCOPE, permit=secret, precautions=GENERAL_TICKS
        )
        blocked = web.get(f"/web/forms/for/{key_of(world, secret)}?project={PROJECT}&stage=sign_on")
        absent = web.get(f"/web/forms/for/{PROJECT}-PTW-9999?project={PROJECT}&stage=sign_on")
        check(
            blocked == absent and blocked[0] == 404,
            "the page of a permit that cannot be read is the page of an absent key",
        )
    finally:
        world.close()
    return "the sign-on page of a permit opens and sends in a browser; hidden equals absent"


def permit() -> str:
    legs: list[Callable[[], str]] = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"permit": permit}
