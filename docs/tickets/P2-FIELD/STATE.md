# P2-FIELD STATE  r=5 base=5bfa60ed5 head=e6dc8d0c2 C=C2 ck=0 gate=n/a wt=/home/user/wt/p2-field
r1 plan; r1b plan check; r2 S1 verified; r3 T05 T08 T09; r4 S2b S6a S3 reports folded, S5 S6b S7 and T06 to T14 written; r5 board verified against git log (22 items merged), T07b T12 T13 T14 re-checked against the merged tree and rewritten, T12a T15a T15b added, DONE plan drafted. Docs only; no code of mine.
## BOARD
S1 p mrg f 6ffa72b0f types, registry, reserved
T01 t mrg l fefbd95da demo script, red stub driver
T02a t mrg l cb26497e4 harness base
T02b t mrg f 1c603693a conformance, both fakes pass
T03 t mrg l 397c6444f fake SMS
T04a t mrg l 92d380a3c fake chat
T04b t mrg l 75f223ec1 12 fixtures, dialects
T05 t mrg f 722fb0f1c resolver
T08 t mrg l 1b94e6571 limits helpers
T09 t mrg f fda76bbe2 grammar parse
S2a p mrg f c6586439d module channel, schema, rows
S2b p mrg f 378b28f6d six binding commands
S6a p mrg f dbed7ffc1 act_as_person
S7 p mrg f 7233247f0 thread via column, kind system
T11 t mrg f b81bf6476 tl channel bindings, status
T06 t mrg l 7ec1e8a13 seed section channel
S3 p mrg f 65bcab98d notifier, caps, quiet hours, safety
T07a t mrg f dade4a596 web bind page
S4 p mrg f 515ef938d inbound receive, thread post
S5 p mrg f 3e9a420c4 relay B, three commands
T10 t mrg f 910290f8b thread via badge
S6b p mrg f 6d12a8783 HALT plan, Y or press
T07b t todo f - relay switch, send-as-text; ready
T12a t todo f - testkit inbox door; ready, first
T12 t todo l - driver world, clauses 1-3; after T12a
T13 t todo l - clauses 4-6; after T12 T07b
T14 t todo l - clauses 7-10; after T12 (clause 9 relay: T07b)
T15a t todo l - package docs; ready
T15b t todo l - module doc, runbooks; ready
## DEC
D1-D34 as in the plan README and r1 to r4 (unchanged; D23 to D34 in the git history of this file at 6cb0707e1 and e6dc8d0c2). Standing rules to keep in view: D25 core imports no module; D28 S5 relay defaults; D29 S6b HALT defaults; D30 demo drivers in one process on both fakes; D32 `fanout.safety` last in its unit; D33 route must not acknowledge the provider while killed.
D35 2026-12-20 r5 facts: (1) the Sec-1 fence scans `dev/**`, so the demo world cannot import `tl_core.channels.inbound`; T12a adds `tl_testkit.channels.inbox` (an allowed caller) and the fence is not edited (Q14). (2) T07b routes live in `pages/channels.py` (tab modules have no router): `POST /me/relay/on|off` and `POST /p/{project}/records/{record_id}/thread/{message_id}/relay`, no `/channels` in the path. (3) Clause 4 never resumes a permit (seed today 2026-11-06 is past the longest validity), uses each permit once; the opted-out `mokafor` case moved to clause 8. (4) `api.public_base_url` is platform-only: the world writes a scratch copy of `schema/settings/platform.yaml` and sets `TL_SETTINGS_PLATFORM_FILE` before the first settings read, else notices carry no link. (5) Inbound replay rows live in the ledger, so each World uses unique provider message ids across clause processes. (6) Kill switch: opt-out words still applied, everything else including HALT is `killed` with nothing stored (G8 route precondition). (7) HALT needs `permits.suspend` and `permits.view` of the sender; parties as built are nearly the whole roster (Q15); drivers assert only lines to `lchen`, `mokafor`, `pnair` and none to the sender. (8) Relay line `<key>: <body cut>... <link>`, at most 2 segments by core `segments`; fake SMS count differs on accents (Q12). (9) Relay via CLI `--actor` works on a ledger file only: clause 6 uses the T07b web route. (10) Relay non-reader and agent-written cases are not built in the driver; the S5 nine tests carry them. (11) T15 split by checklist item 4 into T15a (package docs) and T15b (module doc, runbooks); ADR status lines ride the G0 acceptance commit, T15 does not edit `docs/adr/**`.
## SEC
S6a F1-F8 fixed in its merge. S3 and S4 reviews: all MD fixed (F4 F5 F6 owner items). S6b review: 1 HI (missing permits.suspend check) fixed, 2 MD fixed or owner questions.
F11 LO open S4 accents, emoji, CJK, newlines test for clean_body
F13 LO open S4 fence misses `import tl_core.channels as c; c.inbound` (convention fence)
F-S6b LO open S6b InboundContext.text should be compare=False (handlers.py:73); may_suspend per-row cost
F-S3 LO open S3 send.py release feed_only write lacks AND state='held'; meter.py docstring
Remaining rows Sec-1 to Sec-16: final review at DONE over 5bfa60ed5..head (DONE-PLAN.md section 3).
## OPEN
Q1 owner at G0: defaults hold ("Use defaults"), review pending; README
Q2 plan re-check of answers: orchestrator's call; README
Q8 owner G2b: hash-key custody and owner kind; unique index on active address_hash; Binding.Created (account, keyed hash) visible to any company reader via record_history, /events, SSE, webhooks: accept or add a ConfidentialSource; S2b. Interim 2026-12-20: accepted as built (account named, no number/chat id/code); T12 clause 1 asserts exactly that and prints a NOTE
Q9 owner G3: admin alert is a feed line every project reader sees; S3 size ~2,600 lines; project zone default America/Toronto; one safety notice per permit per party; S3
Q10 owner at DONE: S6a cool-off has no stored start; tier B hook refused (fail closed); tier B not built; DEFERRED row
Q11 DEFERRED: get_record, get_record_by_id, link_trace still return a Binding row (UI only); S2b
Q12 no action: SMS accent counting, core `segments` is the meter, the fake counts on its own; T08
Q14 owner or orchestrator: the Sec-1 fence stays as is; whether to allow-list a `dev/` file is not mine to decide (an edit was refused in r5); T12a is the way round; D35
Q15 owner at G6b: parties of a HALT as built = issued_by plus every active person with ANY module grant who effectively holds `permits.suspend` (derived `user` role gives it), less the sender; differs from the "lchen and mokafor" story; S6b
(Q13 closed r5: T12 to T14 re-checked against merged code.)
## NEXT
1. Dispatch now, group A (disjoint, 2 heavy slots): T12a (full), T07b (full). Group B beside them or after (lite, docs only, disjoint): T15a, T15b. Heavy cap 3: run A as one workflow, B as another.
2. After T12a merged: T12 (lite). After T12 and T07b merged: T13 and T14 in parallel (T14 may start after T12 alone, its clause 9 relay line waits for T07b).
3. After T13 and T14 merged (C3): orchestrator runs the DONE plan, `DONE-PLAN.md` sections 1 to 3 (just check, whole gate, gate-pg on touched dirs, demo clause by clause, one security review over 5bfa60ed5..head).
4. DONE round (supervisor): write the DEFERRED rows (section 4), the increment report from this file, the owner packet (section 5), STATUS line is the orchestrator's.
5. Owner packet carries Q8 Q9 Q10 Q14 Q15 and the standing defaults; G0 acceptance (ADR status lines, `integration p2/field` line) rides the orchestrator's commit.
## REFS
Plan `README.md`; DONE plan `DONE-PLAN.md`; specs `S1` to `S7` (`S2a S2b S6a S6b`); tickets `T01` to `T15b`; reports `docs/reports/P2-FIELD/*.md` (all pieces and merged tickets); provided tests `provided/test_channels_grammar.py.txt`, `provided/test_channel_docs_pkg.py.txt` (T15a), `provided/test_channel_docs_runbooks.py.txt` (T15b); the fence `packages/tl-core/tests/test_channels_inbound_fence.py`; demo `dev/demos/P2-FIELD.sh` (password `p200-demo-pass` = `dev/seed/demo_project/core.py` PASSWORD; unit test in T12 pins it); seams `tl_mod_channel.handlers.common.use_services`, `tl_core.channels.notify.{env,worker,fanout}`, `tl_core.channels.inbound.receive`.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing a pyproject. New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row. `feed_policy: none` events need a POLICY_EVENT_TYPES row. `mkdir -p .gate` before tee.
`pins-update` rewrites `event-schemas.json`: revert it. `first_word` splits at a hyphen. A refusal that must persist cannot raise; a command that raises after writing rolls back the caller's unit.
r5: fake outbox is process-local (notifier runs in the driver process). `use_services` is process-global, not a contextvar. Seed "today" is 2026-11-06: permits cannot be resumed on the wall clock. Tab modules load lazily and have no router. Record routes take the record id, not the key. `test_web_imports.py` forbids `tl_core` imports in tl-web beyond a short list. The relay result counts are dropped by the JSON API.
Auto mode refuses edits that widen a security fence: do not retry, record an OPEN question.
## METRICS
wall-to-demo-green n/a; owner-wait n/a; AUTO 0 OWNER 0; blocks per run 1 (S3 size cap); gate attempts n/a; hidden-SQL headroom 347 bytes; piece sizes S2b about 2,900, S3 about 2,600 lines
