"""P2-FIELD clauses 1 to 3 (bind, notice, stop) for ``dev/demos/p2_field_demo.py`` (P2-FIELD-T12).

Each clause makes one ``World`` (``p2_field_world``), prints its ``ok`` lines through ``check`` and
returns the RESULT text. A miss raises ``AssertionError``; the dispatcher prints it and exits 1.
Clauses 2 and 3 call ``ensure_bound``, so each runs alone on a fresh ledger and after clause 1.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from p2_field_world import BASE, CHAT_IDS, CODE, NUMBERS, PROJECT, World, check
from pydantic import ValidationError
from tl_adapters.db import open_uow
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.names import actor_for
from tl_mod_channel.handlers.texts import CONSENT_VERSION, MSG_BAD_CODE

BAD_CODE_PAGE = MSG_BAD_CODE  # the fixed reply of a wrong, expired or voided code (T07a)
PUNCH_LINE = (
    "Throughline: punch item {key} needs you. " + BASE + "/web/p/" + PROJECT + "/records/{key}"
)
REFUSED_NUMBER = "+14165550150"  # hsato's own number, for the two admin attempts


def _code_of(fake: Any) -> str:
    found = CODE.search(fake.outbox[-1].message.body)
    if found is None:
        raise AssertionError("no code reached the outbox")
    return found.group(0)


def _wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1000000:06d}"


def _refusal(call: Callable[[], Any]) -> str:
    """The text of the ForbiddenError ``call`` raises; no refusal (or another error) is ``""``."""
    try:
        call()
    except ForbiddenError as exc:
        return str(exc)
    return ""


def _page_bind(w: World, person: str, adapter: str, address: str) -> None:
    """Bind on the page: a code, three wrong codes, the right one refused, then a new code."""
    web = w.web(person)
    fake = w.sms if adapter == "fake-sms" else w.chat
    before = len(fake.outbox)
    status, _, _ = web.post("/web/me/channels/start", adapter=adapter, address=address)
    check(status == 303 and len(fake.outbox) == before + 1, f"{person}: start sends one code")
    code = _code_of(fake)
    check(code not in web.get("/web/me/channels")[1], f"{person}: the code is on no page")
    for _ in range(3):
        status, body, _ = web.post("/web/me/channels/confirm", code=_wrong(code))
        check(status == 422 and BAD_CODE_PAGE in body, f"{person}: a wrong code answers 422")
    status, body, _ = web.post("/web/me/channels/confirm", code=code)
    check(
        status == 422 and BAD_CODE_PAGE in body, f"{person}: the right code is refused after three"
    )
    web.post("/web/me/channels/start", adapter=adapter, address=address)
    status, _, _ = web.post("/web/me/channels/confirm", code=_code_of(fake))
    check(status == 303, f"{person}: a new start and its code activate the binding")
    row = w.one(
        "SELECT state, consent FROM cur_channel_binding WHERE account = :a AND adapter = :d "
        "ORDER BY last_seq DESC",
        a=f"user:{person}",
        d=adapter,
    )
    check(
        row["state"] == "active" and row["consent"] == "opted_in",
        f"the {person} binding row is active and opted in",
    )


def _account(w: World, kind: str, username: str) -> str:
    with open_uow(w.target) as uow:
        accounts.create_account(
            uow,
            username=username,
            display_name=username,
            kind=kind,  # type: ignore[arg-type]
            roles=["user"],
            password=None,
            by="svc:demo",
        )
    return actor_for(kind, username)  # type: ignore[arg-type]


def _start(adapter: str) -> dict[str, str]:
    kind = "phone_e164" if adapter == "fake-sms" else "chat_user_id"
    return {"address_kind": kind, "address": REFUSED_NUMBER, "adapter_instance": adapter}


def bind() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        _page_bind(w, "rgarcia", "fake-sms", NUMBERS["rgarcia"])
        _page_bind(w, "pnair", "fake-chat", CHAT_IDS["pnair"])
        # the four refusals
        for kind, name in (("agent", "field-bot"), ("sim", "field-sim")):
            actor = _account(w, kind, name)
            refusal = _refusal(
                lambda a=actor: w.module_command(a, "StartBinding", **_start("fake-sms"))
            )
            check(
                "only a signed-in person" in refusal,
                f"the {kind} account is refused at StartBinding (ForbiddenError)",
            )
        try:
            w.module_command(
                "user:hsato", "StartBinding", **_start("fake-sms"), account="user:rgarcia"
            )
        except ValidationError:
            print("ok an admin cannot bind for another person (the command takes no account field)")
        else:
            raise AssertionError("an admin cannot bind for another person")
        before = w.scalar(
            "SELECT COUNT(*) AS n FROM cur_channel_binding WHERE account = 'user:rgarcia'"
        )
        status, _, _ = w.web("hsato").post(
            "/web/me/channels/start",
            adapter="fake-sms",
            address=REFUSED_NUMBER,
            account="user:rgarcia",
        )
        check(status == 303, "hsato's page start with an account field answers 303")
        after = w.scalar(
            "SELECT COUNT(*) AS n FROM cur_channel_binding WHERE account = 'user:rgarcia'"
        )
        check(after == before, "the page start made no binding for rgarcia")
        own = w.one("SELECT state FROM cur_channel_binding WHERE account = 'user:hsato'")
        check(own["state"] == "pending", "hsato got a pending binding of his own only")
        # the stored values: a consent version, a hash that is not the number, no number in events
        hashed = str(
            w.one(
                "SELECT address_hash AS h FROM cur_channel_binding "
                "WHERE account = 'user:rgarcia' AND state = 'active'"
            )["h"]
        )
        plain = hashlib.sha256(NUMBERS["rgarcia"].encode()).hexdigest()
        check(
            len(hashed) == 64 and hashed != plain,
            "address_hash is present, not the number's sha256",
        )
        opted = w.rows("SELECT payload FROM events WHERE event_type = 'Binding.OptedIn'")
        versions = {json.loads(str(r["payload"]))["consent_version"] for r in opted}
        check(
            versions == {CONSENT_VERSION},
            f"Binding.OptedIn records the consent text {CONSENT_VERSION}",
        )
        print("NOTE Binding.Created names its account (Q8 owner decision pending)")
        events = w.rows(
            "SELECT stream_id, payload FROM events WHERE stream_type = 'channel.Binding'"
        )
        streams: dict[str, list[str]] = {}
        for r in events:
            streams.setdefault(str(r["stream_id"]), []).append(str(r["payload"]))
        bound = w.rows(
            "SELECT id, account, address_hash FROM cur_channel_binding WHERE state = 'active'"
        )
        clear = [NUMBERS["rgarcia"], CHAT_IDS["pnair"], *(CHAT_IDS[n] for n in CHAT_IDS)]
        unkeyed = [
            hashlib.sha256(v.encode()).hexdigest() for v in (NUMBERS["rgarcia"], CHAT_IDS["pnair"])
        ]
        codes = [c for f in (w.sms, w.chat) for m in f.outbox for c in CODE.findall(m.message.body)]
        accounts_ = {str(b["account"]) for b in bound}
        ids = {
            n: str(w.scalar("SELECT account_id FROM cur_account WHERE username = :u", u=n))
            for n in ("rgarcia", "pnair", "lchen", "mokafor", "hsato")
        }
        problems: list[str] = []
        for b in bound:
            texts = streams.get(str(b["id"]), [])
            blob = " ".join(texts)
            if str(b["id"]) not in blob or str(b["address_hash"]) not in blob:
                problems.append("binding id or keyed hash missing")
            for other in accounts_ - {str(b["account"])}:
                if other in blob:
                    problems.append("another person named")
            if ids[str(b["account"]).removeprefix("user:")] in blob:
                problems.append("raw account id present")
        everything = " ".join(str(r["payload"]) for r in events)
        problems += [f"clear {v[:4]}..." for v in clear + codes if v in everything]
        problems += [f"unkeyed hash {h[:8]}..." for h in unkeyed if h in everything]
        check(
            not problems,
            f"the binding events hold no phone number, chat id, code or unkeyed hash, "
            f"only the account of the person ({problems})",
        )
    finally:
        w.close()
    return "bound 2 people, 4 refusals, events clean"


def notice() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        w.ensure_bound("rgarcia", "fake-sms")
        w.ensure_bound("pnair", "fake-chat")
        w.ensure_bound("lchen", "fake-sms")
        w.ensure_bound("lchen", "fake-chat")
        w.ensure_bound("mokafor", "fake-chat")
        w.quiet_outboxes()
        keys = {n: w.raise_punch(f"user:{n}")[1] for n in ("rgarcia", "pnair", "lchen")}
        check(w.work().raised == 3, "the worker raised three notices")
        to_rg = w.lines("fake-sms", to=NUMBERS["rgarcia"])
        check(
            len(w.lines("fake-sms")) == 1 and to_rg == [PUNCH_LINE.format(key=keys["rgarcia"])],
            "one SMS line, to rgarcia, the fixed text",
        )
        check(
            w.lines("fake-chat", to=CHAT_IDS["pnair"]) == [PUNCH_LINE.format(key=keys["pnair"])],
            "one chat line, to pnair, the fixed text",
        )
        check(
            w.lines("fake-chat", to=CHAT_IDS["lchen"]) == [PUNCH_LINE.format(key=keys["lchen"])],
            "lchen (both kinds) gets the chat line and no SMS",
        )
        check(
            w.lines("fake-chat", to=CHAT_IDS["mokafor"]) == [],
            "mokafor, not the assignee, gets nothing",
        )
        feed = w.feed()
        for who, kind in (("rgarcia", "sms"), ("pnair", "chat"), ("lchen", "chat")):
            line = f"Blocking notice about punch item #{keys[who]} sent to user:{who} by {kind}."
            check(line in feed, f"the feed has: {line}")
    finally:
        w.close()
    return "3 notices, one per person, fixed lines, the same in the feed"


def stop() -> str:
    w = World()
    try:
        w.work()  # the seeded history is read before anyone is bound: feed only, nothing is sent
        num, pn = NUMBERS["rgarcia"], CHAT_IDS["pnair"]
        w.ensure_bound("rgarcia", "fake-sms")
        w.ensure_bound("pnair", "fake-chat")
        w.ensure_bound("lchen", "fake-sms")
        w.quiet_outboxes()
        _step(w, "fake-sms", num, "STOP", "opted_out")
        check("START" in w.lines("fake-sms", to=num)[-1], "the STOP confirmation names START")
        _, key = w.raise_punch("user:rgarcia")
        sent = len(w.sms.outbox)
        w.work()
        check(len(w.sms.outbox) == sent, "a punch notice while stopped sends nothing by SMS")
        check(
            any(key in s and "was not sent" in s for s in w.feed()), "the feed says it was not sent"
        )
        _step(w, "fake-sms", num, "START", "started")
        _, key = w.raise_punch("user:rgarcia")
        w.work()
        check(
            w.lines("fake-sms", to=num)[-1] == PUNCH_LINE.format(key=key),
            "START reverses: the next notice is sent",
        )
        _step(w, "fake-chat", pn, "LEAVE", "opted_out")
        _, key = w.raise_punch("user:pnair")
        sent = len(w.chat.outbox)
        w.work()
        check(len(w.chat.outbox) == sent, "a notice raised while stopped reaches the feed only")
        check(
            any(key in s and "was not sent" in s for s in w.feed()),
            "the chat notice raised while stopped is in the feed as not sent",
        )
        _step(w, "fake-chat", pn, "START", "started")
        ref = w.chat.outbox[-1].receipt.provider_message_id
        before = len(w.lines("fake-chat", to=pn))
        check(w.press(pn, ref, "stop") == "opted_out", "the Stop notices press answers opted_out")
        check(len(w.lines("fake-chat", to=pn)) == before + 1, "the press sends one confirmation")
        _step(w, "fake-chat", pn, "START", "started")
        lc = w.ensure_bound("lchen", "fake-sms")
        flagged = "SELECT COUNT(*) AS n FROM events WHERE event_type = 'Permit.Suspended'"
        suspended = w.scalar(flagged)
        sessions = w.scalar("SELECT COUNT(*) AS n FROM ch_session")
        _step(w, "fake-sms", NUMBERS["lchen"], "ARRET", "opted_out")
        check(
            w.scalar("SELECT COUNT(*) AS n FROM ch_session WHERE binding_id = :b", b=lc) == 0,
            "ARRET opens no plan (no ch_session row)",
        )
        _step(w, "fake-sms", num, "STOP crane zone B", "opted_out")
        check(
            w.scalar("SELECT COUNT(*) AS n FROM ch_session") == sessions,
            "STOP crane zone B plans no command",
        )
        check(w.scalar(flagged) == suspended, "no Permit.Suspended event from an opt-out")
        for sender in (num, NUMBERS["lchen"]):
            check(
                w.inbound("fake-sms", sender, "START") == "started",
                "START reverses the SMS opt-out",
            )
        opted = (
            "SELECT COUNT(*) AS n FROM cur_channel_binding WHERE consent = 'opted_in' AND ("
            "(account = 'user:rgarcia' AND adapter = 'fake-sms') "
            "OR (account = 'user:lchen' AND adapter = 'fake-sms') "
            "OR (account = 'user:pnair' AND adapter = 'fake-chat'))"
        )
        check(w.scalar(opted) == 3, "the three bindings are opted in again at the end")
    finally:
        w.close()
    return "5 opt-outs, one confirmation each, START reverses"


def _step(w: World, adapter: str, sender: str, text: str, want: str) -> None:
    """One inbound word: its answer, and exactly one confirmation to that sender."""
    before = len(w.lines(adapter, to=sender))
    got = w.inbound(adapter, sender, text)
    check(got == want, f"{text!r} from {sender} answers {want}")
    check(
        len(w.lines(adapter, to=sender)) == before + 1, f"{text!r} sends exactly one confirmation"
    )


CLAUSES: dict[str, Callable[[], str]] = {"bind": bind, "notice": notice, "stop": stop}
