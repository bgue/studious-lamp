"""P2-FIELD clauses 7 to 10 (hidden, quiet, caps, feed) for ``p2_field_demo.py`` (P2-FIELD-T14).

Each clause makes one ``World`` (``p2_field_world``), prints its ``ok`` lines through ``check`` and
returns the RESULT text. A miss raises ``AssertionError``; the dispatcher prints it and exits 1.
Each clause drains the notifier first, binds what it needs, and leaves the people opted in, the
settings at their defaults and the clock at its default. Each sub-case of clause 8 sits on its own
Toronto day, so the day counts of one sub-case do not see another's notices.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from p2_field_world import (
    BASE,
    CHAT_IDS,
    COMPANY,
    DEFAULT_NOW,
    NUMBERS,
    PROJECT,
    SCOPE,
    ZONE,
    World,
    check,
)
from tl_core.channels import Address
from tl_core.channels.notify.classes import REASON_TEXT

TZ = ZoneInfo(ZONE)
UNKNOWN_LINE = "Throughline: no record was found for that key."
UNBOUND_NUMBER = "+14165550166"
MISSING_KEY = "P200-PUN-9999"
SAFETY_PREFIX = "Throughline SAFETY: permit "
ALERT_PREFIX = "Alert for admins"
COUNTED = "('queued', 'held', 'sent', 'delivered')"


def toronto(*parts: int) -> datetime:
    """A wall-clock instant in Toronto (the project zone), as an aware datetime."""
    return datetime(*parts, tzinfo=TZ)


def _next_boxing_day() -> datetime:
    """02:00 on the next 26 December that is ahead of the machine's clock. A permit carries the
    machine's time of its last change, and a notice older than that does not count as told."""
    now = datetime.now(UTC)
    day = toronto(now.year, 12, 26, 2)
    return day if day > now else toronto(now.year + 1, 12, 26, 2)


def _january(day: int) -> datetime:
    """10:00 on a day of the January after the safety notices of clause 8: an earlier January would
    find its parties told already."""
    return toronto(_next_boxing_day().year + 1, 1, day, 10)


def _punch_line(key: str) -> str:
    return f"Throughline: punch item {key} needs you. {BASE}/web/p/{PROJECT}/records/{key}"


def _start(w: World, *bindings: tuple[str, str]) -> None:
    """Drain, bind each (person, adapter), drain again and clear the outboxes."""
    w.work()
    for person, adapter in bindings:
        w.ensure_bound(person, adapter)
    w.work()
    w.quiet_outboxes()


def _state(w: World, key: str, account: str) -> str:
    """The state of the notice for ``key`` to ``account`` (``held``, ``sent``, ``feed_only``...)."""
    sql = (
        "SELECT n.state AS state FROM ch_notice n "
        "JOIN cur_channel_binding b ON b.id = n.binding_id "
        "WHERE n.record_key = :k AND b.account = :a"
    )
    return str(w.one(sql, k=key, a=account)["state"])


def _feed_has(w: World, key: str, reason: str) -> bool:
    """A feed line about ``key`` that carries the words of ``reason`` (``REASON_TEXT``)."""
    return any(key in line and reason in line for line in w.feed())


def _day_count(w: World, account: str, kind: str, day: date) -> int:
    """Notices the account has on ``kind`` whose row counts, made on the Toronto ``day``."""
    sql = (
        "SELECT n.created_at AS at FROM ch_notice n "
        "JOIN cur_channel_binding b ON b.id = n.binding_id "
        f"WHERE b.account = :a AND n.kind = :k AND n.state IN {COUNTED}"
    )
    found = 0
    for row in w.rows(sql, a=account, k=kind):
        raw = row["at"]
        moment = (
            raw
            if isinstance(raw, datetime)
            else datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        )
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        found += moment.astimezone(TZ).date() == day
    return found


def _units(w: World, month: str) -> int:
    """Units counted on the meter of ``month`` (every kind of channel)."""
    return int(
        w.scalar("SELECT COALESCE(SUM(units), 0) AS n FROM ch_meter WHERE month = :m", m=month)
    )


def _snap(w: World) -> dict[str, Any]:
    """What the ledger holds for the channel: events, notice rows, thread posts and sessions."""
    return {
        "events": {
            str(r["event_id"]): (str(r["event_type"]), str(r["payload"]))
            for r in w.rows("SELECT event_id, event_type, payload FROM events")
        },
        "notices": {
            str(r["notice_id"]): str(r["state"])
            for r in w.rows("SELECT notice_id, state FROM ch_notice")
        },
        "threads": {
            str(r["id"]) for r in w.rows("SELECT message_id AS id FROM cur_thread_message")
        },
        "sessions": w.scalar("SELECT COUNT(*) AS n FROM ch_session"),
        "feed": len(w.feed()),
    }


def _new_events(before: dict[str, Any], after: dict[str, Any]) -> list[tuple[str, str]]:
    """(type, payload) of each event made between two snapshots."""
    return [v for k, v in after["events"].items() if k not in before["events"]]


# --- clause 7: hidden equals missing ------------------------------------------------------------


def _ask(w: World, sender: str, text_: str) -> dict[str, Any]:
    """One text from ``sender`` on the SMS: its answer, the lines out and what the ledger gained."""
    before, start = _snap(w), len(w.sms.outbox)
    got = w.inbound("fake-sms", sender, text_)
    lines = w.lines("fake-sms", since=start)
    to_sender = w.lines("fake-sms", to=sender, since=start)
    after = _snap(w)
    return {
        "got": got,
        "lines": lines,
        "to_sender": to_sender,
        "new": _new_events(before, after),
        "footprint": Counter(t for t, _ in _new_events(before, after))
        + Counter(f"notice {s}" for k, s in after["notices"].items() if k not in before["notices"]),
        "threads": after["threads"] - before["threads"],
        "feed_added": after["feed"] - before["feed"],
        "sessions_added": after["sessions"] - before["sessions"],
    }


def hidden() -> str:
    w = World()
    try:
        # The clauses before this one (one ledger per run) left rgarcia's SMS notices of the default
        # day at or over channel.notices.per_person_per_day (6). The one line of a refused text is
        # not essential, so the day cap would drop it: this clause starts on the next day.
        w.clock.advance(days=1)
        _start(w, ("rgarcia", "fake-sms"))
        # an item, not a party: the ticket pattern also matched parties, which no item command takes
        found = w.rows(
            "SELECT r.id AS id, r.key AS key FROM cur_core_record r "
            "JOIN cur_correspondence_correspondence i ON i.id = r.id "
            "WHERE r.type = 'correspondence.Correspondence' AND r.key IS NOT NULL "
            "AND i.confidentiality = 'internal' ORDER BY r.key LIMIT 1"
        )
        check(bool(found), "the seed has an internal correspondence item to restrict")
        rid, key = str(found[0]["id"]), str(found[0]["key"])
        before_restriction = w.api("rgarcia").get(f"/records/{rid}")[0]
        check(
            before_restriction == 200,
            f"before the restriction rgarcia reads the item ({before_restriction})",
        )
        w.api("ipetrov").ok(
            "SetCorrespondenceConfidentiality",
            scope=SCOPE,
            stream_id=rid,
            to_class="restricted",
            reason="demo",
        )
        seen = w.api("ipetrov").get(f"/records/{rid}")[0]
        hid = w.api("rgarcia").get(f"/records/{rid}")[0]
        check(seen == 200, "ipetrov, the document controller, still reads the item")
        check(hid == 404, f"rgarcia cannot read the restricted item (answers {hid}: missing)")

        hidden_case = _ask(w, NUMBERS["rgarcia"], f"{key} hello")
        missing_case = _ask(w, NUMBERS["rgarcia"], f"{MISSING_KEY} hello")
        unbound_case = _ask(w, UNBOUND_NUMBER, f"{key} hello")
        cases = (hidden_case, missing_case, unbound_case)
        check(
            all(c["lines"] == [UNKNOWN_LINE] and c["to_sender"] == c["lines"] for c in cases),
            "each of the three texts gets one line, to its sender: the fixed unknown_key text",
        )
        check(
            hidden_case["lines"] == missing_case["lines"]
            and hidden_case["to_sender"] == missing_case["to_sender"],
            "the hidden reply is byte-identical to the missing-key reply",
        )
        check(
            len({len(c["lines"][0]) for c in cases}) == 1,
            "the three lines have one length",
        )
        check(
            hidden_case["footprint"] == missing_case["footprint"],
            f"the hidden and the missing key write the same events and notices "
            f"({dict(hidden_case['footprint'])})",
        )
        check(
            all(
                not c["threads"] and c["feed_added"] == 0 and c["sessions_added"] == 0
                for c in cases
            ),
            "no thread post, no feed line and no session for any of the three",
        )
        leaks = [
            t
            for t, p in hidden_case["new"]
            if t == "Channel.MessageReceived" and (key in p or rid in p)
        ]
        relayed = [
            t
            for c in cases
            for t, p in c["new"]
            if t == "Channel.MessageSent" and json.loads(p).get("relay") is True
        ]
        check(
            not leaks and not relayed,
            "no received text names the record, and no relay goes out",
        )
    finally:
        w.close()
    return (
        "hidden: 3 cases, one text, one length, no command row or thread post written, "
        "one reply line each"
    )


# --- clause 8: quiet hours, the window, the day cap ---------------------------------------------


def _held_then_sent(w: World) -> None:
    """a. a notice at 22:00 is held; at 06:00 it is sent, counted once on the day."""
    account = "user:rgarcia"
    w.clock.set(toronto(2026, 12, 21, 22))
    _, key = w.raise_punch(account)
    start = len(w.sms.outbox)
    w.work()
    check(w.lines("fake-sms", since=start) == [], "held: no SMS line at 22:00 Toronto")
    check(_state(w, key, account) == "held", "held: the notice row is held")
    check(_feed_has(w, key, REASON_TEXT["quiet_hours"]), "held: the feed says quiet hours")
    w.clock.set(toronto(2026, 12, 22, 6))
    w.work()
    check(
        w.lines("fake-sms", since=start) == [_punch_line(key)],
        "released at 06:00 Toronto: one SMS line, the fixed notice",
    )
    check(_state(w, key, account) == "sent", "released: the row is sent")
    check(
        _day_count(w, account, "sms", date(2026, 12, 22)) == 1,
        "released: one notice counts on that day",
    )


def _dst(w: World) -> None:
    """b. across the change to summer time: held at 09:59 UTC, sent at 10:00 UTC."""
    account = "user:rgarcia"
    w.clock.set(toronto(2027, 3, 13, 22))
    _, key = w.raise_punch(account)
    start = len(w.sms.outbox)
    w.work()
    check(_state(w, key, account) == "held", "DST: held at 22:00 Toronto on 2027-03-13")
    w.clock.set(datetime(2027, 3, 14, 9, 59, tzinfo=UTC))
    w.work()
    check(
        w.lines("fake-sms", since=start) == [] and _state(w, key, account) == "held",
        "DST: still held at 09:59 UTC (05:59 local)",
    )
    w.clock.set(datetime(2027, 3, 14, 10, 0, tzinfo=UTC))
    w.work()
    check(
        w.lines("fake-sms", since=start) == [_punch_line(key)],
        "DST: sent at 10:00 UTC (06:00 local, summer time)",
    )


def _safety_and_opt_out(w: World) -> None:
    """c. a safety notice at 02:00 reaches the parties; d. an opted-out authority is alerted."""
    # four days before the repeat below, and in December, so no unit lands on the January meter
    # that clause 9 counts from zero
    first = _next_boxing_day()
    w.clock.set(first)
    permit_id, permit_key = w.permits()[0]
    start, sms_start = len(w.chat.outbox), len(w.sms.outbox)
    w.safety([permit_id], "user:rgarcia")
    for person in ("lchen", "mokafor", "pnair"):
        got = w.lines("fake-chat", to=CHAT_IDS[person], since=start)
        check(
            any(s.startswith(SAFETY_PREFIX) and permit_key in s for s in got),
            f"safety at 02:00: {person} gets the safety line by chat",
        )
    check(
        w.lines("fake-sms", to=NUMBERS["rgarcia"], since=sms_start) == [],
        "safety: none to rgarcia (the sender)",
    )

    start = len(w.chat.outbox)
    check(w.inbound("fake-chat", CHAT_IDS["mokafor"], "STOP") == "opted_out", "mokafor's STOP")
    check(
        len(w.lines("fake-chat", to=CHAT_IDS["mokafor"], since=start)) == 1,
        "mokafor's STOP gets one confirmation",
    )
    # inside the dedupe window a party told once is not woken again (an opt-out after the notice
    # still counts as told), so a repeat of the same permit says nothing and raises no alert
    start, feed_at, sms_start = len(w.chat.outbox), len(w.feed()), len(w.sms.outbox)
    repeat = w.safety([permit_id], "user:rgarcia")
    told = {f"user:{p}" for p in ("lchen", "mokafor", "pnair")}
    check(
        not told & {r.recipient for r in repeat.routes}
        and all(r.route == "feed_only" for r in repeat.routes)
        and w.lines("fake-chat", since=start) == []
        and w.lines("fake-sms", since=sms_start) == [],
        "a repeat inside the window: the three told parties are left out, no line goes out",
    )
    check(
        not repeat.alerts and not [s for s in w.feed()[feed_at:] if s.startswith(ALERT_PREFIX)],
        "a repeat inside the window raises no admin alert (a told party counts as reached)",
    )
    # the scenario of d: the permit unchanged, the 72 hour window passed (96 hours on): the parties
    # are judged again, and mokafor, opted out, is reached by no route
    w.clock.set(first + timedelta(days=4))
    start, feed_at = len(w.chat.outbox), len(w.feed())
    w.safety([permit_id], "user:rgarcia")
    check(
        w.lines("fake-chat", to=CHAT_IDS["mokafor"], since=start) == [],
        "mokafor, opted out, gets no safety line by chat",
    )
    alerts = [
        s
        for s in w.feed()[feed_at:]
        if s.startswith(ALERT_PREFIX) and "permit authority" in s and "opted out" in s
    ]
    check(len(alerts) == 1, "the admins are alerted: permit authority, opted out")
    check(w.inbound("fake-chat", CHAT_IDS["mokafor"], "START") == "started", "mokafor's START")


def _record_window(w: World) -> None:
    """e. a second notice about one record inside the window goes to the feed only."""
    w.clock.set(toronto(2026, 12, 28, 10))
    rid, key = w.raise_punch("user:pnair")
    start = len(w.chat.outbox)
    w.work()
    check(
        w.lines("fake-chat", to=CHAT_IDS["pnair"], since=start) == [_punch_line(key)],
        "window: the first notice is one chat line",
    )
    route = w.notify(rid, "user:pnair")
    check(
        route.route == "feed_only" and route.reason == "record_window",
        f"window: the second is feed only ({route.route}, {route.reason})",
    )
    check(w.lines("fake-chat", since=start) == [_punch_line(key)], "window: no second chat line")
    check(_feed_has(w, key, REASON_TEXT["record_window"]), "window: the feed says why")


def _day_cap(w: World) -> None:
    """f. the seventh notice of a day goes to the feed only."""
    account = "user:rgarcia"
    w.clock.set(toronto(2026, 12, 29, 10))
    keys = [w.raise_punch(account)[1] for _ in range(7)]
    start = len(w.sms.outbox)
    w.work()
    got = w.lines("fake-sms", to=NUMBERS["rgarcia"], since=start)
    check(
        got == [_punch_line(k) for k in keys[:6]],
        f"day cap: six SMS lines, in order (got {len(got)}: {[g[:40] for g in got]})",
    )
    check(_state(w, keys[6], account) == "feed_only", "day cap: the seventh is feed only")
    check(_feed_has(w, keys[6], REASON_TEXT["day_cap"]), "day cap: the feed says why")


def quiet() -> str:
    w = World()
    try:
        _start(
            w,
            ("rgarcia", "fake-sms"),
            ("pnair", "fake-chat"),
            ("lchen", "fake-chat"),
            ("mokafor", "fake-chat"),
        )
        # the DST sub-case runs last: its row is dated 2027-03-14, and the day count of an earlier
        # Toronto day (no upper bound in the count) would take it in if it ran first
        _held_then_sent(w)
        _record_window(w)
        _day_cap(w)
        _safety_and_opt_out(w)
        _dst(w)
        w.clock.set(DEFAULT_NOW)
    finally:
        w.close()
    return (
        "quiet: held 22:00 and sent 06:00 (also across DST), safety at 02:00, "
        "opted-out authority alerts admins, window and day cap to the feed"
    )


# --- clause 9: caps and kill switch -------------------------------------------------------------


def caps() -> str:
    w = World()
    try:
        w.clock.set(_january(12))
        _start(
            w,
            ("rgarcia", "fake-sms"),
            ("pnair", "fake-chat"),
            ("lchen", "fake-chat"),
            ("mokafor", "fake-chat"),
        )
        w.enable_threads()
        w.set_setting("channel.relay.enabled", True, layer=SCOPE)
        w.api("lchen").ok("OptInRelay", scope=COMPANY)
        # a punch record with no notice to anyone who has a channel: the thread post is the subject
        rid, _ = w.raise_punch("user:hsato")
        posted = w.api("rgarcia").ok(
            "PostThreadMessage", scope=SCOPE, record_id=rid, body="Crane zone B is clear by 14:00."
        )
        message_id = str(posted["key"])  # the message id is the command result's key
        w.set_setting("channel.volume.monthly_cap_units", 10, layer=SCOPE)

        plan = (("rgarcia", 3), ("pnair", 3), ("lchen", 3), ("mokafor", 1))
        units, first_alert = 0, None
        for who, count in plan:
            for _ in range(count):
                w.raise_punch(f"user:{who}")
                sms_at, chat_at = len(w.sms.outbox), len(w.chat.outbox)
                w.work()
                units += len(w.lines("fake-sms", since=sms_at)) + len(
                    w.lines("fake-chat", since=chat_at)
                )
                alerts = [
                    s for s in w.feed() if s.startswith(ALERT_PREFIX) and "reached 80 percent" in s
                ]
                if alerts and first_alert is None:
                    first_alert = units
                check(len(alerts) == (1 if units >= 8 else 0), f"after {units} units: alert count")
        check(units == 10, f"ten units went out at the cap of ten (got {units})")
        check(first_alert == 8, "the 80 percent alert came with the 8th unit, once")

        start = len(w.sms.outbox)
        eleventh = w.raise_punch("user:rgarcia")[1]
        w.work()
        check(w.lines("fake-sms", since=start) == [], "the 11th notice is not sent")
        check(_state(w, eleventh, "user:rgarcia") == "feed_only", "the 11th is feed only")
        check(_feed_has(w, eleventh, REASON_TEXT["budget"]), "the 11th's feed line says the budget")

        permit_id, _ = w.permits()[0]
        month = f"{_january(12):%Y-%m}"
        meter_before, start = _units(w, month), len(w.chat.outbox)
        sms_start = len(w.sms.outbox)  # a binding of an earlier clause (lchen on SMS) is still live
        w.safety([permit_id], "user:rgarcia")
        for person in ("lchen", "mokafor", "pnair"):
            got = w.lines("fake-chat", to=CHAT_IDS[person], since=start)
            check(
                any(s.startswith(SAFETY_PREFIX) for s in got),
                f"the safety notice still reaches {person} at the cap",
            )
        check(
            _units(w, month) - meter_before
            == len(w.lines("fake-chat", since=start)) + len(w.lines("fake-sms", since=sms_start)),
            "the safety sends are counted on the meter",
        )

        start = len(w.chat.outbox)
        status, _, headers = w.web("rgarcia").post(
            f"/web/p/{PROJECT}/records/{rid}/thread/{message_id}/relay"
        )
        query = parse_qs(urlsplit(headers.get("location", "")).query)
        check(status == 303 and query.get("sent") == ["0"], "the relay at the cap sends nothing")
        check(w.lines("fake-chat", since=start) == [], "the relay at the cap adds no line")

        w.set_setting("channel.kill_switch", True)
        _, pnair_key = w.raise_punch("user:pnair")
        start = len(w.chat.outbox)
        w.work()
        check(w.lines("fake-chat", since=start) == [], "kill switch: no chat line")
        check(_feed_has(w, pnair_key, REASON_TEXT["kill_switch"]), "kill switch: the feed says why")
        before = _snap(w)
        sms_start = len(w.sms.outbox)
        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], "hello") == "killed", "hello answers killed"
        )
        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], "HALT crane zone B") == "killed",
            "HALT answers killed",
        )
        after = _snap(w)
        check(
            not _new_events(before, after)
            and after["threads"] == before["threads"]
            and after["sessions"] == before["sessions"]
            and w.lines("fake-sms", since=sms_start) == [],
            "killed texts add no event, thread post, session or reply",
        )
        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], "STOP") == "opted_out",
            "STOP is still applied while killed",
        )
        check(
            w.lines("fake-sms", since=sms_start) == [],
            "STOP while killed sends no confirmation",
        )

        w.set_setting("channel.kill_switch", False)
        w.set_setting("channel.volume.monthly_cap_units", 2000, layer=SCOPE)
        # under the cap the same relay route does send, so the "sent=0" above is not a dead route
        start = len(w.chat.outbox)
        status, _, headers = w.web("rgarcia").post(
            f"/web/p/{PROJECT}/records/{rid}/thread/{message_id}/relay"
        )
        query = parse_qs(urlsplit(headers.get("location", "")).query)
        check(status == 303 and query.get("sent") == ["1"], "the relay under the cap sends once")
        check(
            len(w.lines("fake-chat", to=CHAT_IDS["lchen"], since=start)) == 1,
            "the relayed message reaches lchen by chat",
        )
        w.set_setting("channel.relay.enabled", False, layer=SCOPE)
        w.set_setting("threads.enabled", False)
        w.set_setting("threads.enabled_types", [])
        check(
            w.inbound("fake-sms", NUMBERS["rgarcia"], "START") == "started", "START answers started"
        )
        _, key = w.raise_punch("user:rgarcia")
        start = len(w.sms.outbox)
        w.work()
        check(
            w.lines("fake-sms", to=NUMBERS["rgarcia"], since=start) == [_punch_line(key)],
            "switch off: a new notice flows",
        )
        w.clock.set(DEFAULT_NOW)
    finally:
        w.close()
    return (
        "caps: alert once at 80 percent, hard stop for non-safety and relay, "
        "safety exempt and counted, kill switch silent, STOP still applied, HALT killed"
    )


# --- clause 10: feed fallback -------------------------------------------------------------------


def feed() -> str:
    w = World()
    try:
        w.clock.set(_january(19))
        _start(w, ("rgarcia", "fake-sms"))
        account, num = "user:rgarcia", NUMBERS["rgarcia"]

        # a. a send that fails after its retry budget goes to the feed, once, and nowhere else
        w.sms.fail_next("provider_down", count=3)
        _, key_a = w.raise_punch(account)
        start = len(w.sms.outbox)
        w.work()
        check(w.lines("fake-sms", since=start) == [], "failed: no line in the outbox")
        check(
            _feed_has(w, key_a, REASON_TEXT["send_failed"]), "failed: the feed says the send failed"
        )
        check(_state(w, key_a, account) == "failed", "failed: the notice row is failed")

        # b. a rate limit waits on the injected clock, then sends: not a failure
        w.sms.rate_limit(30)
        waits, t0 = len(w.waits), w.clock.now
        _, key_b = w.raise_punch(account)
        start = len(w.sms.outbox)
        w.work()
        check(w.waits[waits:] == [30], f"rate limit: one wait of 30 s ({w.waits[waits:]})")
        check((w.clock.now - t0).total_seconds() == 30, "rate limit: the clock moved 30 s")
        check(w.lines("fake-sms", since=start) == [_punch_line(key_b)], "rate limit: one line sent")
        check(
            not any(key_b in s and "was not sent" in s for s in w.feed()), "rate limit: no failure"
        )

        # c. a block is an opt-out, not a retry: no line, the consent moves, a later notice is held
        w.sms.block(Address(kind="phone_e164", value=num))  # type: ignore[arg-type]
        _, key_c = w.raise_punch(account)
        start, before = len(w.sms.outbox), _snap(w)
        w.work()
        check(w.lines("fake-sms", since=start) == [], "blocked: no line")
        consent = w.one(
            "SELECT state, consent FROM cur_channel_binding "
            "WHERE account = :a AND adapter = 'fake-sms' "
            "ORDER BY last_seq DESC",
            a=account,
        )
        check(consent["consent"] == "opted_out", "blocked: the binding is opted out")
        blocked_events = [
            p
            for t, p in _new_events(before, _snap(w))
            if t == "Binding.OptedOut" and json.loads(p).get("reason") == "blocked"
        ]
        check(len(blocked_events) == 1, "blocked: one Binding.OptedOut event with reason blocked")
        check(
            _feed_has(w, key_c, REASON_TEXT["blocked"]),
            "blocked: the feed says the address blocked",
        )
        # The fake checks a block before its scripts, so a script cannot show an attempt. The
        # evidence is the route: an attempt on a blocked address would be settled as "blocked"
        # (its feed line says the address blocked messages); this one must say opted out.
        start, feed_at = len(w.sms.outbox), len(w.feed())
        _, key_d = w.raise_punch(account)
        w.work()
        check(
            w.lines("fake-sms", since=start) == [], "after the block: a further notice is not sent"
        )
        later = [line for line in w.feed()[feed_at:] if key_d in line]
        check(
            len(later) == 1 and REASON_TEXT["opted_out"] in later[0],
            "after the block: the route is opted out, not a send that was blocked",
        )
        check(
            REASON_TEXT["blocked"] not in later[0],
            "after the block: no blocked-send settlement for the further notice",
        )

        # no body appears twice in the outbox; then START through the door
        bodies = w.lines("fake-sms", since=0)
        check(len(bodies) == len(set(bodies)), "no body appears twice in the outbox")
        w.sms.unblock(Address(kind="phone_e164", value=num))  # type: ignore[arg-type]
        # START undoes a STOP word or press, never a block or a web opt-out (fx3): the text is
        # dropped, no line goes out and the binding stays opted out
        start = len(w.sms.outbox)
        check(
            w.inbound("fake-sms", num, "START") == "dropped",
            "START after a block is dropped: a blocked address is not reopened by text",
        )
        check(w.lines("fake-sms", since=start) == [], "START after a block sends no line")
        still = w.one(
            "SELECT consent FROM cur_channel_binding "
            "WHERE account = :a AND adapter = 'fake-sms' ORDER BY last_seq DESC",
            a=account,
        )
        check(still["consent"] == "opted_out", "START after a block leaves the binding opted out")
        w.clock.set(DEFAULT_NOW)
    finally:
        w.close()
    return "feed: 3 outcomes, right feed lines, no duplicate sends"


CLAUSES: dict[str, Callable[[], str]] = {
    "hidden": hidden,
    "quiet": quiet,
    "caps": caps,
    "feed": feed,
}
