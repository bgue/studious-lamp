# P2-FIELD-T14: demo driver clauses 7 to 10 (hidden, quiet, caps, feed): `p2_field_demo_c.py`

Status: draft until T12, S3 and S4 merge (r4 2026-12-19; S6b and S5 are not needed); names copied from the S3 and S4 specs and the S3 report, to be confirmed against the merged code first
Tier: haiku
Kind: ticket
Review: lite (demo driver, no access path; the demo is the test)
Labels: dev, demo
Depends on: T12 (the world), T06, S3 (notifier, caps, quiet hours, kill switch, failures), S4 (inbound, `unknown_key`). It can run beside S6b, S5, T13.
Branch: `p2/field-t14-demo-driver-c`
Worktree: `/home/user/wt/field-t14`

## Haiku-ability check (`01-tiers.md` section 6), run r4 (re-run when the dependencies merge)
1 files to read: `p2_field_world.py` (T12), `p2_field_demo_a.py`, the S3 report, the fake's scripted API (`tl_testkit/channels/scripted.py`), `dev/demos/p2_field_demo.py`, this ticket (6): yes. 2 interfaces exist once the dependencies merge: yes then. 3 the check is the demo (`CLAUSES="7 8 9 10"`), the clause list is its specification: yes. 4 about 360 lines in one file: yes. 5 no builder-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/p2_field_demo_c.py` exposes `CLAUSES = {"hidden": f, "quiet": f, "caps": f, "feed": f}`. `CLAUSES="7 8 9 10" just demo P2-FIELD` prints `PASS clause 7` to `10` on sqlite (and postgres when it is up).

## Brief references (pasted; README "Demo" clauses 7 to 10, D6, D14)
7. **Hidden equals missing.** A key the sender cannot read, a key that does not exist and an unknown number get the same fixed line; no thread post, no echo, no relay, no event reaches it; the count of replies equals the count for a missing key.
8. **Quiet hours.** A blocking notice raised at 22:00 Toronto time is held and sent at 06:00 within the cap (also across a DST change); a safety notice at 02:00 goes through; a second notice for one record inside the window and the seventh of a day go to the feed.
9. **Caps and kill switch.** With the volume cap lowered, the 80 percent alert reaches the project admins, at the cap non-safety sends stop and fall back to the feed while safety goes on and relay stops; `channel.kill_switch` stops every send; inbound is not acted on, except that an opt-out word is still applied (STOP wins, no confirmation) and everything else is returned `killed`, nothing stored.
10. **Feed fallback.** A scripted send failure after its retry budget, a scripted rate limit (waits on the injected clock, then sends; not a failure) and a scripted block (an opt-out, not a retry) each leave the right feed entry; the fake outbox shows no duplicate.
Values (D6): quiet hours 19:00 to 06:00 per project and kind; 6 blocking notices per person per day; one blocking notice per record per person per 60 minutes; safety cap 20 a day; volume cap 2000 units a month (lowered in clause 9 through the settings); alert at 80 percent; the project zone America/Toronto (S3 default). The DST case: 2027-03-14 (spring forward in Toronto): a notice raised at 22:00 on 2027-03-13 is sent at 06:00 local on the 14th, which is 10:00 UTC (not 11:00).
S3 facts: notices are made by `NoticeWorker.run_once(clock)` from `PunchItem.Raised`; a held notice is released by the same worker at the local end of quiet hours; the safety notice comes from the fan-out (`fanout.safety`), which the demo reaches through S6b's HALT only; clause 8's safety check therefore calls `fanout.safety` through the world's `notice_env` on one of the two seeded permits (the function the S6b piece calls; confirm its signature in the merged `notify/fanout.py`). Relay in clause 9 is the S5 command; if S5 is not merged when this ticket runs, skip that one line and say so in the report (the demo's final run after S5 includes it).

## Interfaces (the world of T12; the fakes' script)
`World.ensure_bound`, `raise_punch`, `work`, `inbound`, `outbox`, `lines`, `feed`, `act`, `rows`, `check`, `clock` (T12). The scripted failures: `tl_testkit.channels.scripted` (T02a: read the methods that make the next send fail, answer rate-limited with a retry-after, or answer blocked). Settings are changed through the settings command as the tests do (`packages/tl-modules/channel/tests`, `tests/services/test_settings*.py`); the kill switch is the setting `channel.kill_switch`.

## Clause specification (each prints `ok ...` lines, returns RESULT text, raises `AssertionError` on a miss; each starts with `ensure_bound` for its people and leaves them opted in, the settings and the clock restored)
7. `hidden`: a restricted record `rgarcia` cannot read (a correspondence item of class restricted from the seed, or a punch item made restricted: use what `tests/confidentiality` seeds; if neither exists in P200, make a record of a class `rgarcia` lacks with the core command and say how in the report), a nonexistent key (`PI-9999`) and an unknown number (`+14165550999`): each `inbound` gets exactly one line, the same text (`unknown_key`) and length; the number of outbound lines is equal in the three cases; no `Thread.MessagePosted`, no `Channel.MessageReceived` naming the record, no feed line and no relay event follows; five readers (anonymous, internal, internal with the word, cleared, privileged-not-named) are the walk's, not this clause: here the sender is `rgarcia` for the first two and nobody for the third. RESULT: `hidden: 3 cases, one text, one length, nothing written`.
8. `quiet`: clock at 2026-12-21 22:00 Toronto: `raise_punch` for `rgarcia`, `work()`: no SMS yet, a held feed line; clock to 06:00 next day, `work()`: one SMS line, still within the cap (assert the day count in `ch_notice`); the same on the DST night above (assert the send instant is 10:00 UTC); `fanout.safety` at 02:00 sends at once; two notices for one record inside 60 minutes: the second is feed-only with the window reason; seven blocking notices to `rgarcia` in one day (different records, daytime): six sent, the seventh feed-only with the day-cap reason. RESULT: `quiet: held 22:00, sent 06:00 (also across DST), safety at 02:00, window and day cap to the feed`.
9. `caps`: set `channel.volume.monthly_cap_units` low (for example 10); send blocking notices until the 80 percent mark: one alert line (starts `Alert for admins`) appears once in the feed; at the cap the next blocking notice is feed-only with the budget reason while `fanout.safety` still sends and counts; a relay (S5, if merged) stops at the cap; set `channel.kill_switch` true: `work()` sends nothing, `inbound` text from `rgarcia` returns `killed` and leaves nothing (no event, no thread post, no reply; `HALT` is not acted on), while an `inbound` `STOP` from `rgarcia` opts the binding out with no reply; switch off: notices flow again. RESULT: `caps: alert once at 80 percent, hard stop for non-safety, safety exempt and counted, kill switch silent`.
10. `feed`: script the SMS fake to fail every send for one notice: after the retry budget (3 tries) the feed has the failed-send line and the outbox holds no duplicate; script a rate limit with retry-after 30 s: the world's sleep advances the injected clock, the notice is then sent once and is not a failure; script a block: the binding becomes opted out (`Binding.OptedOut` reason `blocked`), no retry, the feed says the address blocked messages. RESULT: `feed: 3 outcomes, right feed lines, no duplicate sends`.

## Context (read these, nothing else)
`dev/demos/p2_field_world.py`, `p2_field_demo_a.py` (T12), `dev/demos/p2_field_demo.py`, `docs/reports/P2-FIELD/S3.md`, `packages/tl-testkit/src/tl_testkit/channels/scripted.py`, `docs/templates/haiku-report.md`. may explore: `packages/tl-core/tests/test_channels_notify_*.py` for the calls.

## Allowed paths
`dev/demos/p2_field_demo_c.py` (create), `tests/tools/test_demo_p2_field_clauses_c.py` (create: imports the module, checks CLAUSES keys), `docs/reports/P2-FIELD/T14.md`. Not allowed: `p2_field_world.py` (note for the supervisor), `P2-FIELD.sh`, any `packages/` file.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_clauses_c.py tests/tools/test_demo_p2_field_script.py | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite CLAUSES="7 8 9 10" just demo P2-FIELD
```
Expected: `gate: PASS`; `PASS clause 7` to `10`. Commits `P2-FIELD-T14: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T14.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the volume cap used in clause 9 (default 10 units) and the notice count to the mark; D? the record used for the hidden case (above).

## Escalation triggers
Stop and report *Blocked* if: a name differs from the merged code; no way exists to raise two notices for one record or seven for one person without a new helper in a file outside Allowed paths; a check fails and the cause is the product (report clause, check, output); two attempts at one failing check have not passed it.

## Blocked
(implementer writes here)

## Decision
D6, D14, D30 (r4, STATE).
