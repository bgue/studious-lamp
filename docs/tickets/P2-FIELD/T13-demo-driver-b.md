# P2-FIELD-T13: demo driver clauses 4 to 6 (halt, thread, relay): `p2_field_demo_b.py`

Status: draft until T12, S4, S5, S6b, S7 and T10 merge (r4 2026-12-19); names copied from the S4, S5 and S6b specs, to be confirmed against the merged code first (a stale name is Blocked)
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo is the test)
Labels: dev, demo
Depends on: T12 (the world `dev/demos/p2_field_world.py`), T06, S4 (`receive`, thread post), S6b (HALT plan, `Y` or press), S5 (relay), S7 and T10 (the thread shows `via`), T07a and T07b (clause 6 may use the web button; the CLI `tl channel relay` is the fallback named below).
Branch: `p2/field-t13-demo-driver-b`
Worktree: `/home/user/wt/field-t13`

## Haiku-ability check (`01-tiers.md` section 6), run r4 (re-run when the dependencies merge)
1 files to read: `p2_field_world.py` (T12), `p2_field_demo_a.py` (the clause shape), `dev/demos/p2_field_demo.py`, the S6b and S5 reports, this ticket (5): yes. 2 interfaces exist once the dependencies merge: yes then. 3 the check is the demo (`CLAUSES="4 5 6"`), the clause list is its specification: yes. 4 about 330 lines in one file: yes. 5 no builder-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/p2_field_demo_b.py` exposes `CLAUSES = {"halt": f, "thread": f, "relay": f}`. `CLAUSES="4 5 6" just demo P2-FIELD` prints `PASS clause 4`, `5`, `6` on sqlite (and on postgres when it is up).

## Brief references (pasted; README "Demo" clauses 4 to 6, D13, D16)
4. **HALT.** `rgarcia` sends `HALT crane zone B` (area matched exactly after normalising, else the echo says no permits): `lchen` and `mokafor` (D13) get the safety notice first, then `rgarcia` gets the echo listing the permit keys; `Y` (SMS) or one "Suspend" press (chat) suspends them as `rgarcia`, source `channel:<binding>`; a second `Y`, a `Y` after the session expired or after an opt-out, and a `Y` from another binding change nothing; an opted-out sender's `HALT` runs nothing and gets the single opt-out line; if `mokafor` is opted out the notice to them is feed-only and the admin gets the alert line.
5. **Thread as log.** `PI-311 handrail fixed` from a bound, opted-in person posts into the record thread with `via` and the binding id and no address; `YES`, `HALT`, `Y` and `STOP` are not posted (their echo shows as a system line); an unbound or opted-out sender posts nothing; the web thread shows it.
6. **Relay (option B).** Off by default. The project enables it; `lchen` opts in to relay; `rgarcia` chooses "send as text" on a thread message (command, `tl channel relay`, web button): each current reader who opted in gets at most two segments plus a link; a reader without the opt-in, an opted-out reader, a non-reader, a retracted message, an agent-written or channel-posted message get nothing; the event holds ids and a `relay` flag, never the body.
The S3 fan-out sends one safety notice per permit per party (accepted at r4): with two permits in the area, `lchen` and `mokafor` each get two lines (one per key); the check counts that. The permits are the two `crane zone B` permits of the seed section (T06), issued by `mokafor`.

## Interfaces (the world of T12, then the pieces)
`World.ensure_bound`, `inbound`, `press`, `outbox`, `lines`, `feed`, `act`, `web`, `rows`, `check`, `clock` as T12 defines them. From S6b: the echo carries the permit keys and, on chat, the buttons `Suspend` and `Cancel` (the action ids and the echo's message ref are read from the fake chat outbox). From S4: the thread post lands as `Thread.MessagePosted` with `via` and `binding_id`; the echo or result of a grammar act is a message of kind `system`. From S5: `RelayThreadMessage(record_id, message_id)`, `OptInRelay(binding_id=None)`, setting `channel.relay.enabled` per project (set it with the settings command the tests use; read `packages/tl-modules/channel/tests/` for the call). The dispatch of `Y` after expiry uses `World.clock.advance(timedelta(minutes=11))`.

## Clause specification (each prints `ok ...` lines, returns a RESULT text, raises `AssertionError` on a miss; every clause starts with `ensure_bound` for the people it needs and leaves them opted in)
4. `halt`: bind `rgarcia` (sms), `lchen` (chat and sms), `mokafor` (chat). `inbound(sms, rgarcia, "HALT crane zone B")`: the outbox shows two safety lines to `lchen` and two to `mokafor` (chat, preferred) before the sender's echo; the echo names both permit keys; no permit is suspended yet; then `Y`: both permits `Suspended`, the events carry actor `user:rgarcia`, source `channel:<binding id>`; a second `Y` writes nothing and gets the one nothing-to-confirm line; a new `HALT`, the clock advanced 11 minutes, then `Y`: nothing; a new `HALT`, an opt-out (`STOP`), then `Y`: nothing and the opt-out line only; a `HALT` from a second binding of `rgarcia` then `Y` from the first: nothing. Chat path: `pnair` (chat) sends `HALT crane zone B` after a resume of the permits (use the permit resume command as `ipetrov`), then presses `Suspend` on the echo: suspended; a press on another message ref changes nothing. An opted-out `rgarcia` sends `HALT crane zone B`: no echo, no fan-out, one opt-out line, no plan row. Opted-out `mokafor`: the notice to them is feed-only and an alert line (starts `Alert for admins`) is in the feed. Leave permits resumed and everyone opted in. RESULT: `halt: parties told first, one Y suspends, 7 stale or foreign confirms changed nothing`.
5. `thread`: `ensure_bound` `rgarcia` (sms); a record with a thread (a punch item key `PI-…` from `raise_punch`); `inbound(sms, rgarcia, "<key> handrail fixed")`: one `Thread.MessagePosted` with `via` `sms` and the binding id, no number in the payload (scan), author `user:rgarcia`, and the web thread tab of `lchen` (`web("lchen").get(...?tab=thread)`) shows the line with the badge `(by text)`; `YES`, `HALT`, `Y` and `STOP` from `rgarcia` post nothing, each leaving at most a `system` line (count messages before and after); an unbound number and an opted-out sender (after `STOP`) post nothing and are not echoed. Leave `rgarcia` opted in. RESULT: `thread: 1 post with via, 4 grammar words not posted, 2 senders refused`.
6. `relay`: relay off: the author's `RelayThreadMessage` is refused and the outbox is unchanged; enable the project; `lchen` opts in (`OptInRelay`); `pnair` does not; `rgarcia` posts a web message of 400 characters on the thread (as `act("rgarcia", "PostThreadMessage", ...)`) and relays it by the CLI (`tl channel relay`, run in process through its function, or the web button of T07b): `lchen` gets one text of at most two segments (use the world's segment count) ending in the thread link; `pnair` (no opt-in), an opted-out reader (opt `mokafor` out and in the relay opt-in first), a non-reader (an account without access to the record) get nothing; a retracted message, an agent-written message and a message posted by text (`via`) each refuse and send nothing; the `Channel.MessageSent` events of the relay hold ids and `relay: true` and not one word of the body (scan for a ten-character slice of it). RESULT: `relay: 1 text of 2 segments, 6 recipients or messages refused, body never in an event`.

## Context (read these, nothing else)
`dev/demos/p2_field_world.py` and `p2_field_demo_a.py` (T12), `dev/demos/p2_field_demo.py`, the S4, S5 and S6b reports in `docs/reports/P2-FIELD/`, `docs/templates/haiku-report.md`. may explore: the S5 and S6b test files for the calls they make.

## Allowed paths
`dev/demos/p2_field_demo_b.py` (create), `tests/tools/test_demo_p2_field_clauses_b.py` (create: imports the module, checks CLAUSES keys), `docs/reports/P2-FIELD/T13.md`. Not allowed: `p2_field_world.py` (a needed change is a note for the supervisor: T12's file), `P2-FIELD.sh`, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_clauses_b.py tests/tools/test_demo_p2_field_script.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="4 5 6" just demo P2-FIELD
```
Expected: `gate: PASS`; `PASS clause 4`, `5` and `6`. Commits `P2-FIELD-T13: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T13.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the 400-character message text is fixed text of lower-case words; D? the CLI is the relay entry when T07b is not merged.

## Escalation triggers
Stop and report *Blocked* if: a name from the specs differs from the merged code; the world needs a method it lacks; a check fails and the cause is the product, not the driver (report clause, check, output); two attempts at one failing check have not passed it.

## Blocked
(implementer writes here)

## Decision
D13, D16, D30 (r4, STATE).
