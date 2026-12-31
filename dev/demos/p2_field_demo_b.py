"""P2-FIELD clauses 4 to 6 (halt, thread, relay) for ``dev/demos/p2_field_demo.py`` (P2-FIELD-T13).

Each clause makes one ``World`` (``p2_field_world``), prints its ``ok`` lines through ``check`` and
returns the RESULT text. A miss raises ``AssertionError``; the dispatcher prints it and exits 1.
Every clause drains the notifier first and calls ``quiet_outboxes()`` after binding. Permits are
used once each (no resume: the seeded permits cannot be resumed on the wall clock). The opted-out
safety case of README clause 4 is T14's (clause 8), and the non-reader case of clause 6 is not
built here (the S5 tests carry it).

Expected texts are literals (the wording is the product's; a wording change shows here, on purpose):
the ticket gives some; the others are the fake's current output, pinned by their key phrases.
"""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Callable
from typing import Any

from p2_field_world import BASE, CHAT_IDS, NUMBERS, PROJECT, SCOPE, World, check
from tl_mod_channel.handlers.relay import MSG_NOT_RELAYABLE, MSG_OFF

ECHO_HEAD = "Throughline: stop work on "
ECHO_TAIL = "? Reply Y to suspend, NO to cancel."
STRANGER = "+14165550177"  # a number nobody bound
RELAY_WORDS = ("crane", "gate", "stays", "shut", "until", "the", "rail", "is", "fixed", "on")
# The ticket's line for a number nobody bound (clause 5).
UNKNOWN_KEY_LINE = "Throughline: no record was found for that key."
# The fake's current output (templates.py): pinned by key phrase, the rest is free wording.
HALT_NOTHING_HEAD = "Throughline: nothing to confirm."
HALT_CANCELLED_LINE = "Throughline: cancelled. Nothing was suspended."
OPTOUT_PHRASE = "no more texts or chat messages"  # OPTOUT_CONFIRM; the line ends "Reply START ..."
START_PHRASE = "messages are on again"  # START_CONFIRM (inbound/lines.py)


def _safety(key: str) -> str:
    return f"Throughline SAFETY: permit {key}. Act now. {BASE}/web/p/{PROJECT}/records/{key}"


def _sms(w: World, who: str) -> list[str]:
    return w.lines("fake-sms", to=NUMBERS[who])


def _chat(w: World, who: str) -> list[str]:
    return w.lines("fake-chat", to=CHAT_IDS[who])


def _echo_keys(line: str) -> list[str] | None:
    """The keys a stop-work echo names, or ``None`` when the line is not an echo."""
    if not (line.startswith(ECHO_HEAD) and line.endswith(ECHO_TAIL)):
        return None
    return line[len(ECHO_HEAD) : -len(ECHO_TAIL)].split(", ")


def _suspensions(w: World) -> list[tuple[str, str]]:
    """(actor, source) of every ``Permit.Suspended`` event, oldest first."""
    sql = "SELECT actor, source FROM events WHERE event_type = 'Permit.Suspended' ORDER BY seq"
    return [(str(r["actor"]), str(r["source"])) for r in w.rows(sql)]


def _plans(w: World, binding: str) -> list[dict[str, Any]]:
    sql = "SELECT nonce, used, plan_json, expires_at FROM ch_session WHERE binding_id = :b"
    return w.rows(sql, b=binding)


def _tap(fake: Any, order: list[str]) -> None:
    """Record each body the fake is asked to send, across both fakes in one list, then send it."""
    send = fake.send

    def tapped(message: Any) -> Any:
        order.append(message.body)
        return send(message)

    fake.send = tapped


def _opted_in(w: World, binding: str) -> bool:
    row = w.one("SELECT consent FROM cur_channel_binding WHERE id = :b", b=binding)
    return row["consent"] == "opted_in"


def _leaks() -> list[str]:
    """What no thread row, no event payload and no relay line may hold: every phone number of the
    demo with the plus sign and digits only, and every chat id."""
    numbers = [*NUMBERS.values(), STRANGER]
    return [*numbers, *(n.lstrip("+") for n in numbers), *CHAT_IDS.values()]


def halt() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        rg = w.ensure_bound("rgarcia", "fake-sms")
        pn = w.ensure_bound("pnair", "fake-chat")
        lc = w.ensure_bound("lchen", "fake-sms")
        lc_chat = w.ensure_bound("lchen", "fake-chat")
        mo = w.ensure_bound("mokafor", "fake-chat")
        w.quiet_outboxes()
        order: list[str] = []
        _tap(w.sms, order)
        _tap(w.chat, order)
        keys = [k for _, k in w.permits()]
        check(len(keys) == 2, "two permits of crane zone B are Active")
        k1, k2 = keys
        before = len(_suspensions(w))

        # a. the parties are told first, then the echo to the sender; NO cancels
        w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B")
        # ADR-0038 d4: a safety notice goes to every active kind of an opted-in person, so lchen
        # (SMS and chat) gets two lines per kind; mokafor and pnair (chat only) get two each.
        both = sorted([_safety(k1), _safety(k2)])
        check(
            sorted(b for b in _chat(w, "lchen") if "SAFETY" in b) == both
            and sorted(b for b in _sms(w, "lchen") if "SAFETY" in b) == both,
            "lchen is told on both kinds: one safety line per permit on chat and on SMS",
        )
        for who in ("mokafor", "pnair"):
            got = sorted(b for b in _chat(w, who) if "SAFETY" in b)
            check(got == both, f"{who} is told: one safety line per permit on chat")
        check(
            not [b for b in _sms(w, "rgarcia") if "SAFETY" in b],
            "the sender is told nothing: no safety line to rgarcia",
        )
        echo = _sms(w, "rgarcia")[-1]
        check(
            _echo_keys(echo) is not None and sorted(_echo_keys(echo) or []) == sorted([k1, k2]),
            "rgarcia gets the echo naming both permit keys (SMS)",
        )
        safety_at = [i for i, b in enumerate(order) if "SAFETY" in b]
        check(
            bool(safety_at) and max(safety_at) < order.index(echo),
            "every safety send is made before the echo",
        )
        # the feed entry of each permit: "Safety notice about permit #<key>: ..." (feed.ref)
        feed = [s for s in w.feed() if s.startswith("Safety notice about ")]
        check(
            all(
                any(s.startswith(f"Safety notice about permit #{k}: ") for s in feed) for k in keys
            ),
            "the feed holds the safety entry of each permit",
        )
        check(len(_suspensions(w)) == before, "the HALT alone suspends nothing")
        w.inbound("fake-sms", NUMBERS["rgarcia"], "NO")
        check(_sms(w, "rgarcia")[-1] == HALT_CANCELLED_LINE, "NO: cancelled, nothing suspended")
        check(len(_suspensions(w)) == before, "still nothing suspended after NO")

        # b. chat path on one key: a stale press changes nothing, the echo's press suspends
        w.inbound("fake-chat", CHAT_IDS["pnair"], f"HALT {k1}")
        out = w.chat.outbox[-1]
        check(
            [(a.id, a.label) for a in out.message.actions]
            == [("confirm", "Suspend"), ("decline", "Cancel")],
            "the chat echo carries the Suspend and Cancel buttons",
        )
        check(_echo_keys(out.message.body) == [k1], "the chat echo names the one key typed")
        ref = out.receipt.provider_message_id
        w.press(CHAT_IDS["pnair"], "nope", "confirm")
        check(
            _chat(w, "pnair")[-1].startswith(HALT_NOTHING_HEAD),
            "a confirm on another message says nothing",
        )
        check(len(_suspensions(w)) == before, "a confirm on another message suspends nothing")
        w.press(CHAT_IDS["pnair"], ref, "confirm")
        check(
            _chat(w, "pnair")[-1] == f"Throughline: suspended {k1}.",
            "the echo's Suspend suspends the permit",
        )
        check(
            _suspensions(w)[before:] == [("user:pnair", f"channel:{pn}")],
            "one Permit.Suspended, actor user:pnair, source channel:<pnair binding>",
        )

        # c. SMS area with one Active permit; foreign Y, expired Y, then STOP
        w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B")
        check(_echo_keys(_sms(w, "rgarcia")[-1]) == [k2], "the echo names the other key only")
        w.inbound("fake-sms", NUMBERS["lchen"], "Y")
        check(
            _sms(w, "lchen")[-1].startswith(HALT_NOTHING_HEAD),
            "Y from another binding: nothing to confirm",
        )
        check(len(_suspensions(w)) == before + 1, "a foreign Y suspends nothing")
        w.clock.advance(minutes=11)
        w.inbound("fake-sms", NUMBERS["rgarcia"], "Y")
        check(
            _sms(w, "rgarcia")[-1].startswith(HALT_NOTHING_HEAD),
            "Y after the plan expired: nothing to confirm",
        )
        check(len(_suspensions(w)) == before + 1, "an expired Y suspends nothing")
        w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B")
        n_sms = len(_sms(w, "rgarcia"))
        w.inbound("fake-sms", NUMBERS["rgarcia"], "STOP")
        said = _sms(w, "rgarcia")[n_sms:]
        check(
            len(said) == 2 and said[0] == HALT_CANCELLED_LINE and OPTOUT_PHRASE in said[1],
            "STOP over a waiting stop-work: it is cancelled, then one opt-out confirmation",
        )
        plan_before = _plans(w, rg)
        sent_before = len(w.sms.outbox) + len(w.chat.outbox)
        safety_before = len([b for b in order if "SAFETY" in b])
        w.inbound("fake-sms", NUMBERS["rgarcia"], "Y")
        check(len(w.sms.outbox) + len(w.chat.outbox) == sent_before, "Y while opted out: no reply")
        n_sms = len(_sms(w, "rgarcia"))
        w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B")
        check(
            OPTOUT_PHRASE in _sms(w, "rgarcia")[-1] and len(_sms(w, "rgarcia")) == n_sms + 1,
            "HALT while opted out: exactly one line, the opt-out confirmation",
        )
        check(_plans(w, rg) == plan_before, "HALT while opted out makes no plan row")
        check(
            len([b for b in order if "SAFETY" in b]) == safety_before,
            "HALT while opted out sends no safety line",
        )
        check(len(_suspensions(w)) == before + 1, "nothing suspended while opted out")
        n_sms = len(_sms(w, "rgarcia"))
        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], "START") == "started",
            "START turns the SMS notices back on",
        )
        check(
            len(_sms(w, "rgarcia")) == n_sms + 1 and START_PHRASE in _sms(w, "rgarcia")[-1],
            "START: one confirmation line",
        )

        # d. the second permit: HALT, then Y suspends it; a second Y changes nothing
        w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B")
        check(_echo_keys(_sms(w, "rgarcia")[-1]) == [k2], "the echo names the last Active permit")
        w.inbound("fake-sms", NUMBERS["rgarcia"], "Y")
        check(
            _sms(w, "rgarcia")[-1] == f"Throughline: suspended {k2}.",
            "Y suspends the second permit",
        )
        check(
            _suspensions(w)[before + 1 :] == [("user:rgarcia", f"channel:{rg}")],
            "the second permit: actor user:rgarcia, source channel:<binding id>",
        )
        w.inbound("fake-sms", NUMBERS["rgarcia"], "Y")
        check(
            _sms(w, "rgarcia")[-1].startswith(HALT_NOTHING_HEAD),
            "a second Y: nothing to confirm",
        )
        check(len(_suspensions(w)) == before + 2, "a second Y adds no event")
        check(
            sorted(_suspensions(w)[before:])
            == sorted([("user:pnair", f"channel:{pn}"), ("user:rgarcia", f"channel:{rg}")]),
            "exactly two new suspensions, each naming its own binding",
        )
        for who, binding in (
            ("rgarcia", rg),
            ("lchen", lc),
            ("lchen", lc_chat),
            ("pnair", pn),
            ("mokafor", mo),
        ):
            check(_opted_in(w, binding), f"the {who} binding ends opted in")
    finally:
        w.close()
    return (
        "halt: parties told first (3 bound parties, 2 lines per kind), Y and Suspend each suspend, "
        "5 stale, foreign or opted-out confirms changed nothing"
    )


def thread() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        rg = w.ensure_bound("rgarcia", "fake-sms")
        lc = w.ensure_bound("lchen", "fake-sms")
        w.enable_threads()
        rid, key = w.raise_punch("user:lchen")
        w.work()
        w.quiet_outboxes()

        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], f"{key} handrail fixed") == "posted",
            "a text with a key from a bound sender is posted",
        )
        # the body is stored as typed: the key stays in it (ticket amendment, deviation 2)
        row = w.one(
            "SELECT via, binding_id, author, body, kind FROM cur_thread_message "
            "WHERE record_id = :r AND body = :b",
            r=rid,
            b=f"{key} handrail fixed",
        )
        check(
            row
            == {
                "via": "sms",
                "binding_id": rg,
                "author": "user:rgarcia",
                "body": f"{key} handrail fixed",
                "kind": "message",
            },
            "one message: via sms, rgarcia's binding, author, body as typed, kind message",
        )
        thread_rows = w.rows("SELECT * FROM cur_thread_message WHERE record_id = :r", r=rid)
        payloads = [str(r["payload"]) for r in w.rows("SELECT payload FROM events")]
        leaks = _leaks()
        check(
            not any(leak in str(v) for r in thread_rows for v in r.values() for leak in leaks)
            and not any(leak in p for p in payloads for leak in leaks),
            "no phone number (with or without the plus sign) and no chat id in any thread "
            "column or any event payload",
        )
        status, page = w.web("lchen").get(f"/web/p/{PROJECT}/records/{rid}?tab=thread")
        posted_line = [ln for ln in page.splitlines() if f"{key} handrail fixed" in ln]
        check(
            status == 200 and len(posted_line) == 1 and "(by text)" in posted_line[0],
            "the thread tab shows the posted line, the same line carries (by text)",
        )

        def messages() -> int:
            return w.scalar(
                "SELECT COUNT(*) AS n FROM cur_thread_message "
                "WHERE record_id = :r AND kind = 'message'",
                r=rid,
            )

        posted = messages()
        for word in ("YES", "HALT", "Y", "STOP"):
            w.inbound("fake-sms", NUMBERS["rgarcia"], word)
        check(messages() == posted, "YES, HALT, Y and STOP are not posted")
        n_sms = len(_sms(w, "rgarcia"))
        check(w.inbound("fake-sms", NUMBERS["rgarcia"], "START") == "started", "START after STOP")
        check(
            len(_sms(w, "rgarcia")) == n_sms + 1 and START_PHRASE in _sms(w, "rgarcia")[-1],
            "START: one confirmation line",
        )
        systems = w.rows(
            "SELECT body FROM cur_thread_message WHERE record_id = :r AND kind = 'system'", r=rid
        )
        check(
            len(systems) >= 1,
            f"the grammar acts left {len(systems)} system lines (at least one is required)",
        )
        check(
            all(
                key not in str(s["body"]) and not any(leak in str(s["body"]) for leak in leaks)
                for s in systems
            ),
            f"{len(systems)} system lines hold no key and no number",
        )

        w.inbound("fake-sms", STRANGER, f"{key} hello")
        check(
            w.lines("fake-sms", to=STRANGER) == [UNKNOWN_KEY_LINE],
            "an unbound number gets the one line",
        )
        check(messages() == posted, "an unbound number posts nothing")

        w.inbound("fake-sms", NUMBERS["rgarcia"], "STOP")
        n_sms = len(w.lines("fake-sms", to=NUMBERS["rgarcia"]))
        w.inbound("fake-sms", NUMBERS["rgarcia"], f"{key} hello")
        check(messages() == posted, "an opted-out sender posts nothing")
        check(
            len(w.lines("fake-sms", to=NUMBERS["rgarcia"])) == n_sms,
            "an opted-out sender gets no reply",
        )
        n_sms = len(_sms(w, "rgarcia"))
        check(w.inbound("fake-sms", NUMBERS["rgarcia"], "START") == "started", "START again")
        check(
            len(_sms(w, "rgarcia")) == n_sms + 1 and START_PHRASE in _sms(w, "rgarcia")[-1],
            "START: one confirmation line",
        )
        check(_opted_in(w, rg), "the rgarcia binding ends opted in")
        check(_opted_in(w, lc), "the lchen binding ends opted in")
    finally:
        w.close()
    return (
        "thread: 1 post with via; YES, HALT, Y, STOP not posted; "
        "unbound and opted-out posted nothing"
    )


def _long_body() -> str:
    """A 400-character message of lower-case ASCII words."""
    text = " ".join(itertools.islice(itertools.cycle(RELAY_WORDS), 120))
    return text[:400]


def _refusal(w: World, who: str, record: str, message: str) -> tuple[int, Any]:
    return w.api(who).command(
        "RelayThreadMessage", scope=SCOPE, record_id=record, message_id=message
    )


def _message_of(body: Any) -> str | None:
    return body.get("message") if isinstance(body, dict) else None


def relay() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        w.ensure_bound("rgarcia", "fake-sms")
        w.ensure_bound("lchen", "fake-sms")
        w.ensure_bound("lchen", "fake-chat")
        w.ensure_bound("pnair", "fake-chat")
        w.ensure_bound("mokafor", "fake-chat")
        w.enable_threads()
        # clauses 4 and 5 used lchen's chat notices of this day (channel.notices.per_person_per_day,
        # 6): the injected clock starts this clause on the next day, so the cap is not used up
        w.clock.advance(days=1)
        rid, key = w.raise_punch("user:lchen")
        w.work()
        w.quiet_outboxes()

        body = _long_body()
        check(len(body) == 400, "the message is 400 characters")
        w.api("rgarcia").ok("PostThreadMessage", scope=SCOPE, record_id=rid, body=body)
        mid = w.scalar(
            "SELECT message_id FROM cur_thread_message WHERE record_id = :r AND author = :a "
            "ORDER BY seq DESC LIMIT 1",
            r=rid,
            a="user:rgarcia",
        )

        status, got = _refusal(w, "rgarcia", rid, mid)
        check(status >= 400 and _message_of(got) == MSG_OFF, "relay is off by default: MSG_OFF")
        check(not w.sms.outbox and not w.chat.outbox, "the refused relay sends nothing")

        w.set_setting("channel.relay.enabled", True, layer=f"project:{PROJECT}")
        w.api("lchen").ok("OptInRelay")
        w.api("mokafor").ok("OptInRelay")
        check(
            w.inbound("fake-chat", CHAT_IDS["mokafor"], "STOP") == "opted_out",
            "mokafor STOP applies",
        )
        check(
            w.inbound("fake-chat", CHAT_IDS["mokafor"], "START") == "started",
            "mokafor START applies",
        )

        w.quiet_outboxes()  # mokafor's STOP and START confirmations are not the relay's
        # lchen's punch notice for this record is inside the record window (60 minutes, D28): a
        # relay inside it is held back by design. The injected clock moves past the window.
        w.clock.advance(minutes=61)
        status, _, headers = w.web("rgarcia").post(
            f"/web/p/{PROJECT}/records/{rid}/thread/{mid}/relay"
        )
        loc = next((v for k, v in headers.items() if k.lower() == "location"), "")
        found = re.search(r"[?&]sent=(\d+)", loc)
        check(
            status == 303 and found is not None and found.group(1) == "1",
            f"the web relay answers sent=1 (status {status}, location {loc!r})",
        )

        lines = w.lines("fake-chat", to=CHAT_IDS["lchen"])
        check(len(lines) == 1, "lchen has exactly one new line, on chat")
        line = lines[0]
        head = f"{key}: "
        check(
            line.startswith(head) and line.endswith(f"{BASE}/web/p/{PROJECT}/records/{key}"),
            "the line starts with the key and ends with the record link",
        )
        check(w.segments(line) <= 2, "the line is at most two segments")
        check("..." in line, "the cut is marked with three dots")
        excerpt = line[len(head) : line.index("...")]
        check(excerpt != "" and body.startswith(excerpt), "the excerpt is the start of the body")
        check(
            w.lines("fake-chat", to=CHAT_IDS["pnair"]) == []
            and w.lines("fake-chat", to=CHAT_IDS["mokafor"]) == []
            and w.lines("fake-sms", to=NUMBERS["rgarcia"]) == []
            and w.lines("fake-sms", to=NUMBERS["lchen"]) == [],
            "pnair, mokafor, rgarcia and lchen by SMS get nothing else",
        )

        # refusals: each one answers MSG_NOT_RELAYABLE and sends nothing
        w.api("rgarcia").ok("PostThreadMessage", scope=SCOPE, record_id=rid, body="short note")
        gone = w.scalar(
            "SELECT message_id FROM cur_thread_message WHERE record_id = :r AND author = :a "
            "ORDER BY seq DESC LIMIT 1",
            r=rid,
            a="user:rgarcia",
        )
        w.api("rgarcia").ok(
            "RetractThreadMessage", scope=SCOPE, record_id=rid, message_id=gone, reason="typo"
        )
        w.api("lchen").ok("PostThreadMessage", scope=SCOPE, record_id=rid, body="lchen note")
        lchen_msg = w.scalar(
            "SELECT message_id FROM cur_thread_message WHERE record_id = :r AND author = :a "
            "ORDER BY seq DESC LIMIT 1",
            r=rid,
            a="user:lchen",
        )
        w.quiet_outboxes()
        texted = w.inbound("fake-sms", NUMBERS["rgarcia"], f"{key} from my phone")
        check(texted == "posted", "a text from rgarcia is posted")
        by_text = w.scalar(
            "SELECT message_id FROM cur_thread_message WHERE record_id = :r AND author = :a "
            "ORDER BY seq DESC LIMIT 1",
            r=rid,
            a="user:rgarcia",
        )
        w.quiet_outboxes()
        refusals = [
            ("a retracted message", gone),
            ("a message that is not the sender's", lchen_msg),
            ("a message posted by text", by_text),
        ]
        for label, message in refusals:
            status, got = _refusal(w, "rgarcia", rid, message)
            check(
                status >= 400 and _message_of(got) == MSG_NOT_RELAYABLE,
                f"{label}: MSG_NOT_RELAYABLE",
            )
        check(not w.sms.outbox and not w.chat.outbox, "the refusals send nothing")

        relayed = [
            json.loads(str(r["payload"]))
            for r in w.rows("SELECT payload FROM events WHERE event_type = 'Channel.MessageSent'")
        ]
        relayed = [p for p in relayed if p.get("relay") is True]
        check(len(relayed) == 1, "one Channel.MessageSent with relay true")
        # every Channel event of this ledger (the relay event among them) is scanned for four
        # windows of the body: the first 10, a middle 10 (from character 195), the last 10, and
        # the whole body. The relay line itself (an excerpt) is not an event.
        windows = {
            "first 10": body[:10],
            "middle 10": body[195:205],
            "last 10": body[-10:],
            "whole body": body,
        }
        channel = [
            str(r["payload"])
            for r in w.rows("SELECT payload FROM events WHERE event_type LIKE 'Channel.%'")
        ]
        check(
            not any(win in p for win in windows.values() for p in channel),
            f"no body window in any of {len(channel)} Channel events (first 10, middle 10, "
            "last 10 characters and the whole body scanned): the relay event holds ids and a MAC",
        )
    finally:
        w.close()
    return (
        "relay: 1 text of at most 2 segments, 4 refusals, body never in a Channel event "
        "(first 10, middle 10, last 10 characters and the whole body scanned)"
    )


CLAUSES: dict[str, Callable[[], str]] = {"halt": halt, "thread": thread, "relay": relay}
