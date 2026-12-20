# P2-FIELD-T13: demo driver clauses 4 to 6 (halt, thread, relay): `p2_field_demo_b.py`

Status: ready after T12 and T07b merge (r5 2026-12-20; names read from the merged tree on `p2/field` `e6dc8d0c2`; a name that differs is Blocked)
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo is the test)
Labels: dev, demo
Depends on: T12 (the world `dev/demos/p2_field_world.py`, T12a's door), T06, S4, S5, S6b, S7, T10 (merged), T07b (the web "Send as text" route clause 6 uses; the JSON API cannot return the counts).
Branch: `p2/field-t13-demo-driver-b`
Worktree: `/home/user/wt/field-t13`

## Haiku-ability check (`01-tiers.md` section 6), run r5
1 files to read: `p2_field_world.py` and `p2_field_demo_a.py` (T12), `dev/demos/p2_field_demo.py`, the S4, S5, S6b reports, this ticket (5): yes. 2 every interface exists once T12 and T07b are merged; the S4, S5, S6b names below were read from the merged code: yes. 3 the check is the demo, `CLAUSES="4 5 6"`, plus a 25-line unit test: yes. 4 about 330 lines in one file plus the test: yes (a builder at 400 stops and reports; the split is clause 4 alone and clauses 5 to 6). 5 no core-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/p2_field_demo_b.py` exposes `CLAUSES = {"halt": f, "thread": f, "relay": f}`. `CLAUSES="4 5 6" just demo P2-FIELD` prints `PASS clause 4`, `5`, `6` on sqlite (and on postgres when it is up).

## Brief references (pasted; README "Demo" clauses 4 to 6, D13, D16; amended r5)
4. **HALT.** `rgarcia` sends `HALT crane zone B` (area matched exactly after NFKC, case-fold and collapsing spaces; else the echo says no permits): the parties (D13: `lchen`, `mokafor`, and the other holders of the word; see the amendment) get the safety notice first, then `rgarcia` gets the echo listing the permit keys; `Y` (SMS) or one "Suspend" press (chat) suspends them as `rgarcia`, source `channel:<binding>`; a second `Y`, a `Y` after the plan expired or after an opt-out, and a `Y` from another binding change nothing; an opted-out sender's `HALT` runs nothing and gets the single opt-out line; if `mokafor` is opted out the notice to them is feed-only and the admin gets the alert line.
5. **Thread as log.** `<key> handrail fixed` from a bound, opted-in person posts into the record thread with `via` and the binding id and no address; `YES`, `HALT`, `Y` and `STOP` are not posted (their echo shows as a system line); an unbound or opted-out sender posts nothing; the web thread shows it.
6. **Relay (option B).** Off by default. The project enables it; `lchen` opts in to relay; `rgarcia` chooses "send as text" on a thread message (command, web button): each current reader who opted in gets at most two segments plus a link; a reader without the opt-in, an opted-out reader, a retracted message, a message that is not the sender's, a channel-posted message get nothing; the event holds ids and a `relay` flag, never the body.
Amendments at r5 (plan facts, D35 in STATE): (a) HALT needs `permits.suspend` of the SENDER and `permits.view`; the seeded `rgarcia` and `pnair` hold them by their derived `user` role (S6b F1; if the echo is `halt.none` the seed changed: Blocked). (b) The notified parties as built (`fanout.parties`, `suspend_holders`): the `issued_by` (`mokafor`) and every active person account that has ANY module grant in the project and effectively holds `permits.suspend` (the derived `user` role gives it), less the sender: in the seed that is nearly the whole roster (`lchen`, `pnair`, `mokafor`, `hsato`, `ipetrov`, `lhartmann`, ...), not only `lchen` and `mokafor`; only the bound ones are texted (the others appear in the feed entry). So assert the lines of `lchen`, `mokafor` and `pnair` (two each, one per permit) and none to the sender; never assert the party list or a total. OPEN Q15 (owner, G6b). (c) One safety notice per permit per party: two permits, two lines each (D32). (d) The seeded permits were issued on the seed's "today" (2026-11-06) and cannot be resumed on the wall clock (`ResumePermit` refuses past the type's longest validity): clause 4 never resumes; its order below uses each permit once. (e) After `STOP` a binding runs nothing but `START`: its `Y` and every other word get no reply; its `HALT` gets the one opt-out line (S4). (f) The non-reader case of README clause 6 is not built: projects are not a read boundary in this slice and a restricted record is refused as a whole; the S5 nine tests (`test_channels_relay_nine.py`) carry it; the report says so. An agent-written message is the S5 test too; here the "not the sender's message" case stands for it.

## Interfaces (the world of T12; the merged pieces)
World: `ensure_bound`, `quiet_outboxes`, `raise_punch`, `enable_threads`, `set_setting`, `inbound`, `press`, `lines`, `feed`, `api`, `web`, `rows`, `one`, `scalar`, `segments`, `check`, `clock`, `chat`, `sms`, `work` (T12). Merged pieces:
- S6b: the echo is the template `halt.echo`: `Throughline: stop work on <keys>? Reply Y to suspend, NO to cancel.`; on chat it carries two buttons read from `chat.outbox[-1].message.actions`: labels `Suspend` (id `confirm`) and `Cancel` (id `decline`); the echo's message ref is `chat.outbox[-1].receipt.provider_message_id`. Lines: `halt.done` (`suspended <keys>.`), `halt.nothing` (one text for no plan, expired, used, another binding's, a press on another message), `halt.cancelled`, `halt.none`, `halt.which` (HALT with nothing after it). The safety line is `Throughline SAFETY: permit <key>. Act now. <link>` (a body containing `SAFETY`). A plan lives 10 minutes (`World.clock.advance(minutes=11)` expires it). `Y` and `NO` are the SMS words; a text `Y` also confirms on chat.
- The suspension: `Permit.Suspended` events with `actor` `user:rgarcia` and `source` `channel:<binding id>` (read `events`).
- S4: the typed key is the record's `key` (e.g. `P200-PUN-0031`); `Received.posted` on a post; the one line for an unbound number, a hidden or a missing key is `Throughline: no record was found for that key.`; `YES` is control (the one `help` line); thread rows are `cur_thread_message` (`via` `sms` or `chat`, `binding_id`, `author`, `kind` `message` or `system`).
- T10: the thread tab text shows `(by text)` after the author of an SMS-posted message (`(by chat)` for chat); the tab is `GET /web/p/P200/records/<record id>?tab=thread`.
- S5: `RelayThreadMessage(record_id, message_id)`, `OptInRelay(binding_id=None)`, `OptOutRelay(binding_id=None)`, setting `channel.relay.enabled` (layers platform, company, project; use `set_setting(..., layer="project:P200")`); fixed refusal texts `tl_mod_channel.handlers.relay.MSG_OFF` and `MSG_NOT_RELAYABLE`; the relay line is `<key>: <body cut>... <link>` (three plain dots while 7-bit; `…` only when other non-GSM characters are present), at most `channel.relay.max_segments` (2) segments by core's `segments(line, "sms")`; the event is `Channel.MessageSent` with `relay: true`, ids and a body MAC only; a relay opt-in counts only while no opt-out came after it (a `STOP` then `START` does not restore it).
- T07b: `POST /web/p/P200/records/<record id>/thread/<message id>/relay` (csrf, Origin) answers 303 to `?tab=thread&sent=<n>&held=<n>`; read `n` from the `Location` header.
- Core: `PostThreadMessage(record_id, body)` and `RetractThreadMessage(record_id, message_id, reason)` through `api(person).ok(...)`, scope `project:P200`; the message id of a new message is read with `rows("SELECT message_id FROM cur_thread_message WHERE record_id = :r AND author = :a ORDER BY seq DESC LIMIT 1", ...)`.

## Clause specification (each prints `ok ...` lines, returns a RESULT text, raises `AssertionError` on a miss; every clause starts with `ensure_bound` for the people it needs, ends with them opted in, and calls `quiet_outboxes()` after binding)
4. `halt`: bind `rgarcia` (sms), `pnair` (chat), `lchen` (sms and chat), `mokafor` (chat). Order (each step uses the permits as the state allows):
   a. `inbound(sms, rgarcia, "HALT crane zone B")`: before the sender's echo, the outboxes hold `SAFETY` lines, one per permit per active kind of each opted-in party: `lchen` gets two on chat and two on SMS (ADR-0038 d4: every active kind of an opted-in person), `mokafor` and `pnair` two each on chat; none to `rgarcia`. Then the echo to `rgarcia` (SMS) names both permit keys; no `Permit.Suspended` yet; the feed has the entry of the fan-out (`Safety notice about permit #<key>: ...`). `NO` from `rgarcia`: `halt.cancelled`, still nothing suspended.
   b. Chat path on one key: `pnair` sends `HALT <key of the first permit>` (read the two keys from `rows` on `cur_core_record` type `permits.Permit`, area text or the echo of step a); the echo has the two buttons; a press of `confirm` on another message ref (`"nope"`) changes nothing (`halt.nothing`); a press of `confirm` on the echo's ref suspends that permit: one `Permit.Suspended`, actor `user:pnair`, source `channel:<pnair's binding>`.
   c. SMS area, now one Active permit: `HALT crane zone B`; echo names the other key only. `Y` from `lchen`'s SMS number (another binding): `halt.nothing`, nothing suspended. `clock.advance(minutes=11)` then `Y` from `rgarcia`: `halt.nothing`. A new `HALT crane zone B`; `STOP` from `rgarcia` (one confirmation line, binding opted out); then `Y`: no reply, nothing suspended; then `HALT crane zone B`: exactly one line, the opt-out confirmation text, no `ch_session` plan row, no new SAFETY line; `START` (one confirmation).
   d. A new `HALT crane zone B` and `Y` from `rgarcia`: the second permit is Suspended (actor `user:rgarcia`, source `channel:<binding id>`); `halt.done`; a second `Y`: `halt.nothing`, no new event.
   e. The opted-out `mokafor` case (feed-only notice and the `Alert for admins` entry) needs a fan-out while a permit is Active; none is left here, so it moves to T14 clause 8, which calls `fanout.safety` directly. Say so in the report. Everyone ends opted in.
   RESULT: `halt: parties told first (3 bound parties, 2 lines per kind), Y and Suspend each suspend, 5 stale, foreign or opted-out confirms changed nothing`.
5. `thread`: `ensure_bound` `rgarcia` (sms), `lchen`; `enable_threads()`; `(record id, key) = raise_punch("user:lchen")`. `inbound(sms, rgarcia, f"{key} handrail fixed")` answers `posted`: one `cur_thread_message` row with `via` `sms`, `binding_id` the binding of `rgarcia`, author `user:rgarcia`, body `<key> handrail fixed` (the typed text, as built), kind `message`; no number in any column or event payload of the thread (scan); `web("lchen").get(f"/web/p/P200/records/{record_id}?tab=thread")` shows `handrail fixed` and `(by text)`. Then from `rgarcia` (focus is now the record): `YES`, `HALT`, `Y`, `STOP` (then `START`): the count of `kind='message'` rows is unchanged; system rows (`kind='system'`, author `svc:threads`) may appear, none holds a number or a key. An unbound number `+14165550177` texting `f"{key} hello"`: exactly one line `Throughline: no record was found for that key.` and no thread row. After `STOP`, `rgarcia`'s `f"{key} hello"` posts nothing and gets no reply; `START`. RESULT: `thread: 1 post with via; YES, HALT, Y, STOP not posted; unbound and opted-out posted nothing`.
6. `relay`: `ensure_bound` `rgarcia` (sms), `lchen` (sms and chat), `pnair` (chat), `mokafor` (chat); `enable_threads()`; `(record id, key) = raise_punch("user:lchen")`; `quiet_outboxes()`. Off: `api("rgarcia")` posts a message of 400 characters (fixed lower-case words, ASCII only) and its relay (`RelayThreadMessage`) is refused with the text `MSG_OFF`; no outbox line anywhere. Enable: `set_setting("channel.relay.enabled", True, layer="project:P200")`. Opt-ins: `lchen` runs `OptInRelay` (no binding id: both live bindings); `mokafor` runs `OptInRelay`, then `STOP` (applied), then `START` (the relay does not come back); `pnair` does not opt in. Relay by the web route of T07b as `rgarcia` (his web client): 303 to `sent=1`; `lchen` has exactly one new line on chat (preferred kind), it starts with `<key>: `, ends with `https://tl.demo.example/web/p/P200/records/<key>`, has `world.segments(line) <= 2` and holds `...` where the body was cut (the body is ASCII; the fake's own unit count is not used); `pnair` and `mokafor` and `rgarcia` have none. Refusals, each with the web route or the JSON command and `MSG_NOT_RELAYABLE`, and no new outbox line: a retracted message (post, retract, relay); a message that is not the sender's (`lchen`'s message relayed by `rgarcia`); the message `rgarcia` posted by text in clause 5's way (`inbound(sms, rgarcia, f"{key} from my phone")`, relayed). The `Channel.MessageSent` events of the relay hold `relay: true` and no word of the body (scan the payload for a ten-character slice of the body). RESULT: `relay: 1 text of at most 2 segments, 4 refusals, body never in a Channel event (first 10, middle 10, last 10 characters and the whole body scanned)`. The scan covers every `Channel.*` event of the clause's ledger, the relay event among them; the thread body is not a Channel event.

## Steps
1. Read `p2_field_world.py` and `p2_field_demo_a.py` for the shape; write module b with the three functions and `CLAUSES`.
2. Write `tests/tools/test_demo_p2_field_clauses_b.py` (25 lines: imports module b with `TL_DB` unset, checks the `CLAUSES` keys and that the file imports no `tl_core.channels.inbound`).
3. Run the acceptance command; paste the `ok` lines of each clause into the report.

## Context (read these, nothing else)
`dev/demos/p2_field_world.py` and `p2_field_demo_a.py` (T12), `dev/demos/p2_field_demo.py`, `docs/reports/P2-FIELD/{S4,S5,S6b,T07b}.md`, `docs/templates/haiku-report.md`. may explore: `packages/tl-core/tests/test_channels_stopwork_world.py`, `test_channels_relay_world.py` for the calls.

## Allowed paths
`dev/demos/p2_field_demo_b.py` (create), `tests/tools/test_demo_p2_field_clauses_b.py` (create), `docs/reports/P2-FIELD/T13.md`. Not allowed: `p2_field_world.py` (a needed method is a note for the supervisor: it is T12's file), `P2-FIELD.sh`, the fence test, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_clauses_b.py tests/tools/test_demo_p2_field_script.py packages/tl-core/tests/test_channels_inbound_fence.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="4 5 6" just demo P2-FIELD
```
Expected: `gate: PASS`; `PASS clause 4`, `5` and `6`. Commits `P2-FIELD-T13: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T13.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the 400-character text is lower-case ASCII words; D? the web route of T07b is the relay entry (the CLI `tl channel relay` is not used: `--actor` works on a ledger file only, so it cannot run on postgres); D? the permits are used once each (no resume).

## Escalation triggers
Stop and report *Blocked* if: a name above differs from the merged code; the world lacks a method this ticket needs; the echo of step a is `halt.none` (the sender lacks `permits.suspend` or `permits.view`); a check fails and the cause is the product, not the driver (report clause, check, output); two attempts at one failing check have not passed it.

## Amendments (TL92 fix round, orchestrator rulings, 2026-12-20)
- Clause 4a: the safety lines per kind (lchen on chat and SMS, two each; mokafor and pnair two each on chat), ADR-0038 d4. Driver asserts per recipient only, no total.
- Clause 5: the thread body keeps the typed key: `<key> handrail fixed` (reversible; owner packet row).
- Clause 6 and the RESULT texts of clauses 4 to 6 are the code's current texts (above).
- Expected texts that the fake's wording gives are pinned by key phrase in the driver (no product import of the templates).

## Blocked
(implementer writes here)

## Decision
D13, D16, D30, D35 (STATE).
