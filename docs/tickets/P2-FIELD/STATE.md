# P2-FIELD STATE  r=6 base=5bfa60ed5 head=83c3c6a27 C=C3 (DONE pending gate) ck=0 gate=fail->fixed (18 reds fixed fx2 fx5 fx6 fx7 fx8 fx10; whole gate to rerun on the last head) wt=/home/user/wt/field-donedocs
r1 plan; r1b plan check; r2 S1 verified; r3 T05 T08 T09; r4 S2b S6a S3 reports folded, S5 S6b S7 T06 to T14 written; r5 board verified, T12a T15a T15b added, DONE plan; r6 DONE round: DEFERRED rows, increment report `docs/reports/P2-FIELD.md`, owner packet `docs/reports/P2-FIELD-owner-packet.md`, L-P2-FIELD-1 to 6. Docs only; no code of mine.
## BOARD
S1 S2a S2b S3 S4 S5 S6a S6b S7 p mrg f all nine pieces merged (see git log 5bfa60ed5..HEAD)
T01 T02a T02b T03 T04a T04b T05 T06 T07a T07b T08 T09 T10 T11 T12a T12 T13 T14 T15a T15b t mrg l|f all twenty merged; none abandoned
fx1 t mrg f opted-out HALT reply essential (demo T13)
fx2 t mrg f testkit inbox env typed Any (closed-source guard)
fx3 p mrg f final review HI: STOP and START act on every binding of an address
fx4 p mrg f final review MD: one safety notice per permit per party, HALT cap per binding
fx5 p mrg f final review MD: fence sibling doors; test worlds moved to tl-testkit; sys.path guard
fx6 t mrg l demo full run: unique press ids, clause 7 clock, clause 9 meter
fx7 t mrg l tl-schema expectation sets, valid-time allow-list (9 reds)
fx8 t mrg l tl-tui settings tests and key count (4 reds)
fx10 t mrg l demo-project order tests tail (2 reds); no fx9 in the log
DONE-docs t pass l this round: DEFERRED rows, report, owner packet, learnings; commit on p2/field-done-docs, not merged
## DEC
D1-D34 as in the plan README and r1 to r4 (unchanged; D23 to D34 in the git history of this file at 6cb0707e1 and e6dc8d0c2). Standing rules to keep in view: D25 core imports no module; D28 S5 relay defaults; D29 S6b HALT defaults; D30 demo drivers in one process on both fakes; D32 `fanout.safety` last in its unit; D33 route must not acknowledge the provider while killed.
D35 2026-12-20 r5 facts: (1) the Sec-1 fence scans `dev/**`, so the demo world cannot import `tl_core.channels.inbound`; T12a adds `tl_testkit.channels.inbox` (an allowed caller) and the fence is not edited (Q14). (2) T07b routes live in `pages/channels.py` (tab modules have no router): `POST /me/relay/on|off` and `POST /p/{project}/records/{record_id}/thread/{message_id}/relay`, no `/channels` in the path. (3) Clause 4 never resumes a permit (seed today 2026-11-06 is past the longest validity), uses each permit once; the opted-out `mokafor` case moved to clause 8. (4) `api.public_base_url` is platform-only: the world writes a scratch copy of `schema/settings/platform.yaml` and sets `TL_SETTINGS_PLATFORM_FILE` before the first settings read, else notices carry no link. (5) Inbound replay rows live in the ledger, so each World uses unique provider message ids across clause processes. (6) Kill switch: opt-out words still applied, everything else including HALT is `killed` with nothing stored (G8 route precondition). (7) HALT needs `permits.suspend` and `permits.view` of the sender; parties as built are nearly the whole roster (Q15); drivers assert only lines to `lchen`, `mokafor`, `pnair` and none to the sender. (8) Relay line `<key>: <body cut>... <link>`, at most 2 segments by core `segments`; fake SMS count differs on accents (Q12). (9) Relay via CLI `--actor` works on a ledger file only: clause 6 uses the T07b web route. (10) Relay non-reader and agent-written cases are not built in the driver; the S5 nine tests carry them. (11) T15 split by checklist item 4 into T15a (package docs) and T15b (module doc, runbooks); ADR status lines ride the G0 acceptance commit, T15 does not edit `docs/adr/**`.
## SEC
W4 reviews: S6a F1-F8, S3 six MD, S4 three MD (F4 F5 F6 owner items), S6b one HI (permits.suspend) and MD: all fixed in the merges.
Final review (5bfa60ed5..head): HI F1 fixed@c5fce0f47 (fx3); MD F2 fixed@e03d22caa (fx4); MD sibling doors fixed@11493b21f (fx5); LO F5 F7 fixed@c5fce0f47; LO F8 bounded by fx4 (no action).
Open LO rows (F11 clean_body test, F13 convention fence, InboundContext.text compare, may_suspend cost, send.py release AND state='held', meter.py docstring) are DEFERRED rows now.
Owner-visible security items: F4 post-commit send hook, F6 kill-window HALT line (DEFERRED, G8 preconditions).
## OPEN   (all questions with written defaults are in the owner packet; added at r6: Q16 essential unknown_key reply, Q17 HALT dedupe key and cap, Q18 F6 kill-window HALT line, Q19 CI plan D1-D8)
Q1 owner at G0: defaults hold ("Use defaults"), review pending; README
Q2 plan re-check of answers: orchestrator's call; README
Q8 owner G2b: hash-key custody and owner kind; unique index on active address_hash; Binding.Created (account, keyed hash) visible to any company reader via record_history, /events, SSE, webhooks: accept or add a ConfidentialSource; S2b. Interim 2026-12-20: accepted as built (account named, no number/chat id/code); T12 clause 1 asserts exactly that and prints a NOTE
Q9 owner G3: admin alert is a feed line every project reader sees; S3 size ~2,600 lines; project zone default America/Toronto; one safety notice per permit per party; S3
Q10 owner at DONE: S6a cool-off has no stored start; tier B hook refused (fail closed); tier B not built; DEFERRED row
Q11 DEFERRED: get_record, get_record_by_id, link_trace still return a Binding row (UI only); S2b
Q12 no action: SMS accent counting, core `segments` is the meter, the fake counts on its own; T08
Q14 owner or orchestrator: the Sec-1 fence stays as is; T12a is the way round; D35; answer in the owner packet
Q15 owner at G6b: parties of a HALT as built = issued_by plus every active person with ANY module grant who effectively holds `permits.suspend` (derived `user` role gives it), less the sender; differs from the "lchen and mokafor" story; S6b
(Q13 closed r5: T12 to T14 re-checked against merged code.)
## NEXT
1. Orchestrator: read `docs/reports/P2-FIELD-owner-packet.md`, send it to the owner; G0 acceptance commit (ADR-0035 to ADR-0038 status lines, `integration p2/field` line in `dev/integration-branches.txt`); STATUS and APPROVALS lines.
2. Orchestrator: merge `p2/field-done-docs`; rerun `just check` and the whole gate once on the last head (the ok-key reruns every part); `just gate-pg` on the touched dirs; `just demo P2-FIELD` on Postgres (fx4 landed after the sqlite full run).
3. Held for the owner: provider and region, the route, verifier and listener (G8), tranche release, baseline refreshes (`just compat-update`), P2-SCH2 S1 to S3, trustref, the CI plan D1 to D8.
## REFS
Plan `README.md`; DONE plan `DONE-PLAN.md`; specs `S1` to `S7` (`S2a S2b S6a S6b`); tickets `T01` to `T15b`; reports `docs/reports/P2-FIELD/*.md` (all pieces and merged tickets); provided tests `provided/test_channels_grammar.py.txt`, `provided/test_channel_docs_pkg.py.txt` (T15a), `provided/test_channel_docs_runbooks.py.txt` (T15b); the fence `packages/tl-core/tests/test_channels_inbound_fence.py`; demo `dev/demos/P2-FIELD.sh` (password `p200-demo-pass` = `dev/seed/demo_project/core.py` PASSWORD; unit test in T12 pins it); seams `tl_mod_channel.handlers.common.use_services`, `tl_core.channels.notify.{env,worker,fanout}`, `tl_core.channels.inbound.receive`.
## TRAPS
Entry points come from installed metadata: `uv sync` after editing a pyproject. New test dirs nested in tl-core tests fall outside a gate part: top-level `test_channels_*.py` only. A new command moves the agent-command count and needs a proposable_exclusions row. `feed_policy: none` events need a POLICY_EVENT_TYPES row. `mkdir -p .gate` before tee.
`pins-update` rewrites `event-schemas.json`: revert it. `first_word` splits at a hyphen. A refusal that must persist cannot raise; a command that raises after writing rolls back the caller's unit.
r5: fake outbox is process-local (notifier runs in the driver process). `use_services` is process-global, not a contextvar. Seed "today" is 2026-11-06: permits cannot be resumed on the wall clock. Tab modules load lazily and have no router. Record routes take the record id, not the key. `test_web_imports.py` forbids `tl_core` imports in tl-web beyond a short list. The relay result counts are dropped by the JSON API.
Auto mode refuses edits that widen a security fence: do not retry, record an OPEN question.
## METRICS
wall-to-demo-green n/a (sqlite full run about 15 min); owner-wait n/a; AUTO 0 OWNER 0; blocks per run 1 (S3 size cap); gate attempts n/a; hidden-SQL headroom 347 bytes; piece sizes S2b about 2,900, S3 about 2,600 lines
