# P2-SITEFORMS STATE  r=2 base=d5485ffc0 C=C1 ck=0 gate=pass wt=/home/user/wt/siteforms
r2 (2026-12-21): board verified against git log (T0 and S1 merged, S1 gate green, just check EXIT=0, pushed). C1 reached (S1 merged, T0 red). Batch written: T0b + S2 (dispatch), S4 spec ready (dispatch when a heavy slot frees). Plan: README.md. Branch p2/siteforms; unit branches p2/siteforms-<id>, worktrees /home/user/wt/sf-<id>. Heavy slots: 2 items per batch (3 global; CI work and other increments running).
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p mrg f 8a5592898 [U1] format 3, numbering code, message check, package forms, package_loaders seam; G1 owner items pending (95)
T0 t mrg l e11363c16 demo script, dispatcher, world, text test; clauses red
T0b t disp l - [new] seed section siteforms: jdoe, lhartmann forms superuser; spec T0b-seed-siteforms.md; r2 batch
S2 p disp f - [U2a] permit kinds as pack data, shipped pack + co.acme.permits, GET /permits/kinds, clause 2; spec S2-permit-kinds.md; G2; r2 batch
Trp t todo l - [T-rp] permit_type to permit_kind in tl-tui, tui fakes, api client, tl-mcp tests, catalog; stacked on S2; spec after S2 branch exists (r3); merges with S2
S4 p stg f - [U3] distribution, numbering, lookup check, depth check, my forms (a b d), web stubs, clauses 3 4 8 web legs; spec S4-distribution-my-forms.md written; dispatch when T0b merged; G3
S3 p todo f - [U2b] SignOnPermit, Permit.SignedOn, request and hand-back answers, raise binding, stage sources; needs S2 branch; G2b
Tmyc t todo f - [T-myc] my_forms leg c; needs S3 merged
S5 p todo f - [U4a] keyed confirm over a form plan, MESSAGE_FILL_COMMANDS, reserved-set and T9 grammar; G4a; needs only the P2-FIELD head
S6 p todo f - [U4b1] ch_form_fill, verbs, purge, opt-out and HALT interplay; needs S1 (mrg), S5; G4b
S7 p todo f - [U4b2] bindings, review, link, due notice, metering; needs S3, S4, S6; G4b
T1 t todo f - /web/forms/define; needs S1 (mrg) and the S4 stub page; may start now beside S2 if a slot is free
T2a t todo f - /web/forms/my; needs S4 merged (stub page, walk blocks)
T2b t todo f - signature canvas and upload; needs S1 (mrg); ready, not in this batch (slot cap)
T3 t todo f - tl form my, distribute, distributions, tl permit kinds; needs S4 and S2
T7 t todo l - docs; last; AGENTS.md row is OWNER (gates-and-rules, G5)
Ids: S<n> and T<nn> in file names are the board ids above; the README names the units (U1 ...). Spec files: S1-format3-package-forms.md, S2-permit-kinds.md, S4-distribution-my-forms.md, T0-demo-stub.md, T0b-seed-siteforms.md.
## DEC
D1 2026-12-20 G0 answered by owner defaults (OQ1 to OQ8 as written, ADR-0080 and ADR-0081 accepted, commit 6237157ca); no wait
D2 2026-12-20 P2-FIELD is on the trunk: message legs do not wait, no DEFERRED rows for clauses 3 5 6 7 10
D3 2026-12-20 no PLANCHK: F1 to F18 answered in the README, no new scope
D4 2026-12-20 T0 is lean (script, dispatcher, world, test; 4 files); the seed section is T0b
D5 2026-12-20 one driver module per clause p2_siteforms_c<NN>_<name>.py, written by the unit that turns it green; clauses with several owners (3 5 8 9) take one leg_<unit> function per unit; no unit edits another unit's module except to add its own leg
D6 2026-12-20 LOOKUP_TYPES ships five types; "register item" stays out until P2-REGISTER lands (owner decision r2: Q2 closed)
D7 2026-12-20 message limits are constants in tl_core/forms/types.py until S7 reads forms.message.* settings; message_problems takes them as arguments
D8 2026-12-20 S1 carried the seed re-point; merged without the T-seedpkg split
D9 2026-12-21 the `models` omission in SECTIONS (P2-SITEFORMS.sh) stays as P2-FIELD lists it (orchestrator decision r2)
D10 2026-12-21 W2 is T0b + S2 (dispatch); S4 is written and waits one slot: S4 clause drivers need T0b merged, and the cap is 2 heavy items per batch. T1 and T2b (depend on S1 only) wait for r3 or a free slot
D11 2026-12-21 S2 owns the permit rename inside permits, schema, seed, testkit permits world and channel world; Trp owns tl-tui, tui fakes, api client, tl-mcp tests, catalog. Tree is red in Trp's files between S2 and Trp; they merge together at G2
D12 2026-12-21 the shipped pack co.throughline.permits@1.0.0 carries shared forms ptw-sign-on and ptw-hand-back (note question) beside per-kind request and checks forms (14 forms); co.acme.permits@1.1.0 (roof_access) carries request and checks only
D13 2026-12-21 numbering: second pattern id forms.SubmissionCoded read by `get`, not `find` (find picks one pattern per record type); no allocator code change (S4)
D14 2026-12-21 clause 8 permit-key legs wait for S3 (RequestPermit changes in S2); S4 turns the distribution legs only
## SEC   (none yet; reviews at C2 over Sec-1, 8 to 12 and at DONE for the rest)
## OPEN
Q1 dev/integration-branches.txt needs `integration p2/siteforms` (not in this worktree's file); orchestrator adds it (owner-class). Not blocking raised r1
Q3 S1 owner items (G1, APPROVALS P2-SITEFORMS-U1 logged pending): types.py contract, Template columns, package forms section, package_loaders seam, Draft default 3 in openapi, `just compat-update`; owner via orch (95 line) raised r1
Q4 plan demo clause 3 says audience `role:foreman`, but no module role named foreman exists (viewer, user, superuser, project_admin) and the seed makes pnair a foreman. Default applied (S4 D2): demo audience account:rgarcia and account:cbrooks; role and word entries are built and unit tested. Owner may name another way; needs orch raised r2
Q5 S2 and T-rp are one G2 merge: the orchestrator runs `just compat-update` for the Permit.Requested break at the tranche (owner-held baseline); AGENT_MAY and twin-walk rows are OWNER pins named in the 95 line raised r2
## NEXT
1. Orchestrator: run T0b (workflow, lite) and S2 (builder) in parallel (disjoint paths: dev/seed + tests/tools vs permits, schema, packs); merge T0b first, then dispatch S4 into the freed slot without waiting for a supervisor round.
2. r3 (after S2 branch exists): write Trp (grep list from the S2 report), S3 spec (U2b, stacks on S2), T1 and T2b tickets (T1 needs the S4 stub page), S5 spec (needs only the P2-FIELD head: could be dispatched early if a slot frees). W3 = S3 on the S2 branch + S5; Trp rides with S2 at G2.
3. G-gates to batch for the owner: G1 now (pending), G2 (S2 with Trp), G3 (S4), later G2b, G4a, G4b, G5.
4. C2 whole suite detached (just gate-bg) when S1 S2 S3 S4 S5 are merged; r4 W4 S6 beside Tmyc, T2a; r5 W5 S7 and T7.
5. Every piece gate names explicit existing test paths, includes dev/tests when it adds a file under dev/ or a docs literal, and gate-pg on any directory with a [postgres] variant; run just pins (L-P2-FIELD-1, L-P2-RT1-6).
## REFS
Specs: docs/tickets/P2-SITEFORMS/{S1-format3-package-forms,S2-permit-kinds,S4-distribution-my-forms,T0-demo-stub,T0b-seed-siteforms}.md. Reports: docs/reports/P2-SITEFORMS/{S1,T0}.md. Models: schema/fixtures/packages/co.throughline.site-forms@1.0.0.yaml (pack shape), packages/tl-modules/route/src/tl_mod_route/route_source.py (package-borne definition read at run time), tl_mod_route/handlers/step.py lines 125 to 175 (lowest reader), dev/seed/demo_project/forms.py (publish a pack in the seed), docs/tickets/P2-RT1/STATE.md D33 (web stubs). Seam: tl_core/modules.py package_loaders, resolve_package_loaders; loaders run in module name order (forms before permits). Design: docs/build-spec/module-designs/site-forms.md 3, 4, 6.
## TRAPS
Provided tests: none committed (each spec names its cases). A gate over tests/tools costs about 45 min (demo seeds): name explicit files, run pin files alone first (S1 report). The first merge after any change stales ok-keys. Allow-lists, event-schemas.json, openapi baseline and compat-update are owner-held; the valid-time allow-list tests/tools/valid_time_baseline.toml is not. Haiku tickets never write auth, migration, schema or security code. T0 SECTIONS in P2-SITEFORMS.sh omits models on purpose (D9). The seed forms count (21 records) moves with S2 (+14 templates). L-P2-FIELD-4: a ticket gate may queue behind the whole-suite gate, run named paths with -n 4 and say so. Tree between S2 and Trp is red in tl-tui and tui fakes by design (D11).
## METRICS r2 wall -, owner-wait G1 pending, AUTO/OWNER 0/G1 6 items, blocks 0, hidden-SQL headroom 1579 bytes (cap 20000), no unit in W2 touches it
