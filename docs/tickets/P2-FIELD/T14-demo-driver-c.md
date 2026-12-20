# P2-FIELD-T14: demo driver clauses 7 to 10 (hidden, quiet, caps, feed): `p2_field_demo_c.py`

Status: ready after T12 merges (r5 2026-12-20; S3, S4, S5, S6b, T07b are not needed beyond T12's world; names read from the merged tree on `p2/field` `e6dc8d0c2`; a name that differs is Blocked)
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo is the test)
Labels: dev, demo
Depends on: T12 (the world, with `notify`, `safety`, `permits`), T06. Clause 9's relay line also needs T07b (web route) merged; it can run beside T13.
Branch: `p2/field-t14-demo-driver-c`
Worktree: `/home/user/wt/field-t14`

## Haiku-ability check (`01-tiers.md` section 6), run r5
1 files to read: `p2_field_world.py` (T12), `p2_field_demo_a.py` (shape), `docs/reports/P2-FIELD/S3.md`, `packages/tl-testkit/src/tl_testkit/channels/scripted.py`, `dev/demos/p2_field_demo.py`, this ticket (6): yes. 2 every interface exists (world after T12; the rest read from the merged tree): yes. 3 the check is the demo, `CLAUSES="7 8 9 10"`, plus a 25-line unit test: yes. 4 about 380 lines in one file: at the limit; a builder at 420 lines stops and reports, and the split is T14a (clauses 7 and 8) and T14b (9 and 10). 5 no core-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes. A driver clause set that needs core code is a builder piece: none does (the helpers `notify` and `safety` are in T12's world).

## Goal
`dev/demos/p2_field_demo_c.py` exposes `CLAUSES = {"hidden": f, "quiet": f, "caps": f, "feed": f}`. `CLAUSES="7 8 9 10" just demo P2-FIELD` prints `PASS clause 7` to `10` on sqlite (and on postgres when it is up).

## Brief references (pasted; README "Demo" clauses 7 to 10, D6, D14; amended r5)
7. **Hidden equals missing.** A key the sender cannot read, a key that does not exist and an unknown number get the same fixed line; no thread post, no echo, no relay, no event reaches it; the count of replies equals the count for a missing key.
8. **Quiet hours.** A blocking notice raised at 22:00 Toronto time is held and sent at 06:00 within the cap (also across a DST change); a safety notice at 02:00 goes through; a second notice for one record inside the window and the seventh of a day go to the feed.
9. **Caps and kill switch.** With the volume cap lowered, the 80 percent alert reaches the project admins, at the cap non-safety sends stop and fall back to the feed while safety goes on and relay stops; `channel.kill_switch` stops every send; inbound is not acted on, except that an opt-out word is still applied (STOP wins, no confirmation is sent) and everything else, `HALT` included, is returned `killed` and nothing is stored.
10. **Feed fallback.** A scripted send failure after its retry budget, a scripted rate limit (waits on the injected clock, then sends; not a failure) and a scripted block (an opt-out, not a retry) each leave the right feed entry; the fake outbox shows no duplicate.
Also here (moved from clause 4, D35): `mokafor` opted out, a safety notice to the parties reaches the feed only and the project admins get the alert line.
Values (D6, `schema/settings/platform.yaml`): quiet hours 19:00 to 06:00 (Toronto) for both kinds; 6 blocking notices per person per day; one notice per record per person per 60 minutes; safety cap 20 a day; volume cap 2000 units a month (lowered in clause 9); alert at 80 percent; zone `America/Toronto`; the unit of an SMS under 160 ASCII characters is 1, of a chat message 1. The DST case: 2027-03-13 22:00 Toronto (UTC minus 5) is held and released at 06:00 local on 2027-03-14, which is 10:00 UTC (not 11:00).

## Interfaces (the world of T12; the merged pieces)
World: `ensure_bound`, `quiet_outboxes`, `raise_punch`, `notify`, `safety`, `permits`, `work`, `inbound`, `lines`, `feed`, `set_setting`, `enable_threads`, `api`, `web`, `rows`, `one`, `scalar`, `check`, `clock` (`set(dt)`, `advance(**kw)`), `waits`, `sms`, `chat` (T12). Merged:
- Scripts on the fakes (`tl_testkit.channels.scripted`): `fake.fail_next(reason, count=1)` (the next sends raise `SendFailed`; the reason is `[A-Za-z0-9._:-]{1,64}`), `fake.rate_limit(retry_after_s, count=1)`, `fake.block(Address(kind="phone_e164", value=...))` (every send to it raises `Blocked`; `unblock`). The notifier's budget is `NoticeEnv.tries` (3); its sleep is the world's (advances the injected clock and appends to `world.waits`).
- Feed reasons, `tl_core.channels.notify.classes.REASON_TEXT` (import it and assert `REASON_TEXT["<key>"]` is in the feed line): `quiet_hours`, `record_window`, `day_cap`, `budget`, `send_failed`, `blocked`, `kill_switch`, `opted_out`, `safety_cap`. Alert lines start `Alert for admins`.
- Settings keys: `channel.kill_switch` (layers platform, company, project; risk advanced: `accept_risk=True`), `channel.volume.monthly_cap_units`, `channel.notices.per_person_per_day`, `channel.notices.record_window_minutes`, `channel.relay.enabled`, `threads.enabled`, `threads.enabled_types`. The meter month is the injected clock's.
- `Received` answers: `killed` for text while the switch is on, `opted_out` for an opt-out word, `refused` or `helped` for the rest as S4 documents.
- The fixed line of an unknown, hidden or missing key: `Throughline: no record was found for that key.` (template `unknown_key`).
- The notice line: `Throughline: punch item <key> needs you. https://tl.demo.example/web/p/P200/records/<key>`; the safety line: `Throughline SAFETY: permit <key>. Act now. <link>`.
- Hidden record: `tl_mod_correspondence.handlers.confidentiality.SetCorrespondenceConfidentiality(stream_id, to_class="restricted", reason)` through `api("ipetrov").ok("SetCorrespondenceConfidentiality", stream_id=..., to_class="restricted", reason="demo")`, scope `project:P200`, on a seeded correspondence item (`rows("SELECT id, key FROM cur_core_record WHERE type LIKE 'correspondence.%' AND key IS NOT NULL ORDER BY key LIMIT 1")`). `ipetrov` is the seed's document controller; if the command is refused, report it Blocked with the text (do not widen anyone's role).

## Clause specification (each prints `ok ...` lines, returns RESULT text, raises `AssertionError` on a miss; each starts with `ensure_bound` for its people, calls `work()` and `quiet_outboxes()` once bound so earlier clauses leave no pending events, and leaves people opted in, settings restored and the clock at its default)
7. `hidden`: `ensure_bound` `rgarcia` (sms). Make the correspondence item restricted (above). `rgarcia` texts `f"{key} hello"` for (a) that key, (b) a key that does not exist (`P200-PUN-9999`) and (c) from an unbound number `+14165550166` texting any seeded key: each `inbound` gets exactly one outbound line, the same text and the same length, to the sender; the number of outbound lines in the three cases is equal; no `cur_thread_message` row is added, no `Channel.MessageReceived` whose payload names the record, no feed line and no `Channel.MessageSent` with `relay: true`; (a) and (b) produce the same sets of new rows in `ch_notice` and `events` by type and count. The five readers of the confidentiality walk are not rebuilt here (the walk file is written, not run: `tests/confidentiality/test_field_walk.py::inbound`). RESULT: `hidden: 3 cases, one text, one length, nothing written`.
8. `quiet`: `ensure_bound` `rgarcia` (sms), `pnair` (chat), `lchen` (chat), `mokafor` (chat). Each sub-case sets the clock to a fresh Toronto day so the day counts do not collide, and checks `ch_notice` for the state and the day count.
   a. Held: clock 2026-12-21 22:00 Toronto (03:00 UTC on the 22nd); `raise_punch("user:rgarcia")`; `work()`: no SMS line; a notice row `held`; the feed line holds `REASON_TEXT["quiet_hours"]`. Set 2026-12-22 06:00 Toronto; `work()`: exactly one SMS line (the fixed notice line), the row `sent`, day count 1.
   b. DST: clock 2027-03-13 22:00 Toronto; `raise_punch("user:rgarcia")`; `work()`: held; set the clock to 2027-03-14 09:59 UTC and `work()`: still held; set it to 10:00 UTC and `work()`: sent (the release instant is 10:00 UTC, not 11:00).
   c. Safety at 02:00: clock 2026-12-30 02:00 Toronto; `safety([permit id], "user:rgarcia")` with `permits()[0]`: lines `Throughline SAFETY: ...` reach `lchen`, `mokafor` and `pnair` at once (chat), in quiet hours, none to `rgarcia`.
   d. Opted-out authority: `mokafor` sends `STOP` by chat (one confirmation); `safety` again on the same permit: no chat line to `mokafor`; the feed holds a line starting `Alert for admins` and naming `permit authority` and `opted out`; `START` for `mokafor`.
   e. Record window: clock 2026-12-28 10:00 Toronto; `(record, key) = raise_punch("user:pnair")`; `work()`: one chat line; `notify(record, "user:pnair")` again: the route is feed-only with `REASON_TEXT["record_window"]` in the feed; no second chat line.
   f. Day cap: clock 2026-12-29 10:00 Toronto; seven `raise_punch("user:rgarcia")` and `work()`: six SMS lines, the seventh feed-only with `REASON_TEXT["day_cap"]`.
   RESULT: `quiet: held 22:00 and sent 06:00 (also across DST), safety at 02:00, opted-out authority alerts admins, window and day cap to the feed`.
9. `caps`: clock 2027-01-12 10:00 Toronto (a month with no meter); `ensure_bound` as in clause 8; `enable_threads()`, `set_setting("channel.relay.enabled", True, layer="project:P200")`, `lchen` runs `OptInRelay`; `rgarcia` posts a message on a punch record (`api.ok("PostThreadMessage", ...)`). `set_setting("channel.volume.monthly_cap_units", 10, layer="project:P200")`. Raise blocking notices to `rgarcia` (3), `pnair` (3), `lchen` (3), `mokafor` (1) and `work()`: 10 units sent; the line `Alert for admins ...` appears exactly once, after the 8th unit; an 11th (`rgarcia`) is feed-only with `REASON_TEXT["budget"]`; `safety([permit], "user:rgarcia")` still sends to its parties and the meter counts it (`ch_meter` units rise); the relay of `rgarcia`'s message by the T07b web route sends nothing (`sent=0` in the `Location`; no new line). Kill switch: `set_setting("channel.kill_switch", True, layer="company", accept_risk)`; `raise_punch("user:pnair")` and `work()`: no chat line; `inbound(sms, rgarcia, "hello")` answers `killed`; `inbound(sms, rgarcia, "HALT crane zone B")` answers `killed` (HALT is dropped while killed: README D33 note, the G8 route precondition); neither adds a `cur_thread_message`, a `ch_session` row, an event or a reply line; `inbound(sms, rgarcia, "STOP")` answers `opted_out` with no reply line; switch off, restore the cap (2000) and relay (off); `START` from `rgarcia` answers `started`; a new notice flows. RESULT: `caps: alert once at 80 percent, hard stop for non-safety and relay, safety exempt and counted, kill switch silent, STOP still applied, HALT killed`.
10. `feed`: clock 2027-01-19 10:00 Toronto (a fresh month and day); `ensure_bound` `rgarcia`. (a) `sms.fail_next("provider_down", count=3)`; `raise_punch("user:rgarcia")`; `work()`: the outbox holds no line; the feed holds a line with `REASON_TEXT["send_failed"]`; the notice row is `failed`. (b) `sms.rate_limit(30)`; a new notice; `work()`: `world.waits == [30]`, the clock moved 30 s, exactly one line sent, no failure line. (c) `sms.block(Address(kind="phone_e164", value=NUMBERS["rgarcia"]))`; a new notice; `work()`: no line; the binding's consent is `opted_out` with an event `Binding.OptedOut` reason `blocked`; the feed holds `REASON_TEXT["blocked"]`; a further notice is feed-only with `opted_out` and no new send is tried (the fake's script is not consumed twice). Across (a) to (c) no body appears twice in the outbox. `unblock`, `START` through `inbound` (answers `started`). RESULT: `feed: 3 outcomes, right feed lines, no duplicate sends`.

## Steps
1. Read `p2_field_world.py` and `p2_field_demo_a.py`; write module c with the four functions and `CLAUSES`; keep each sub-case as a small helper.
2. Write `tests/tools/test_demo_p2_field_clauses_c.py` (25 lines: imports module c with `TL_DB` unset, checks the `CLAUSES` keys, no import of `tl_core.channels.inbound`).
3. Run the acceptance command; paste the `ok` lines of each clause into the report.

## Context (read these, nothing else)
`dev/demos/p2_field_world.py`, `p2_field_demo_a.py` (T12), `dev/demos/p2_field_demo.py`, `docs/reports/P2-FIELD/S3.md`, `packages/tl-testkit/src/tl_testkit/channels/scripted.py`, `packages/tl-core/src/tl_core/channels/notify/classes.py` (`REASON_TEXT`), `docs/templates/haiku-report.md`. may explore: `packages/tl-core/tests/test_channels_notify_*.py` for the calls.

## Allowed paths
`dev/demos/p2_field_demo_c.py` (create), `tests/tools/test_demo_p2_field_clauses_c.py` (create), `docs/reports/P2-FIELD/T14.md`. Not allowed: `p2_field_world.py` (a needed method is a note for the supervisor: T12's file), `P2-FIELD.sh`, the fence test, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_clauses_c.py tests/tools/test_demo_p2_field_script.py packages/tl-core/tests/test_channels_inbound_fence.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="7 8 9 10" just demo P2-FIELD
```
Expected: `gate: PASS`; `PASS clause 7` to `10`. Commits `P2-FIELD-T14: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T14.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the volume cap in clause 9 (10 units) and the notice mix; D? each sub-case on its own Toronto day; D? the hidden record is a seeded correspondence item made restricted by `ipetrov`.

## Escalation triggers
Stop and report *Blocked* if: a name above differs from the merged code; a seeded correspondence item cannot be made restricted by `ipetrov`; the world lacks a method this ticket needs; a check fails and the cause is the product (report clause, check, output); two attempts at one failing check have not passed it.

## Blocked
(implementer writes here)

## Decision
D6, D14, D30, D35 (STATE).
