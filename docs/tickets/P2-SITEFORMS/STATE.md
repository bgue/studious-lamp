# P2-SITEFORMS STATE  r=1 base=6237157ca C=C0 ck=0 gate=n/a wt=/home/user/wt/siteforms
r1 (2026-12-20): plan read, G0 answered by defaults, W1 written (S1, T0). Plan: README.md (design v0.2, plan check F1 to F18 answered). Branch p2/siteforms; unit branches p2/siteforms-<id>, worktrees /home/user/wt/sf-<id>. Heavy slots: 2 items per batch (3 global).
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p todo f - [U1] format 3, numbering code, message check, package forms; spec written; G1
T0 t todo l - demo script, dispatcher, world, text test; clauses red; no seed section
T0b t todo l - [new] seed section siteforms (jdoe, forms roles, lhartmann controller roles); after T0; r2
S2 p todo f - [U2a] permit kinds as pack data, with T-rp stacked; needs S1 branch; G2
Trp t todo l - [T-rp] permit_type to permit_kind re-point; stacked on S2; merges with S2
S3 p todo f - [U2b] SignOnPermit, Permit.SignedOn, raise binding, stage sources; needs S2 branch; G2b
S4 p todo f - [U3] distribution, numbering, my forms legs a b d, depth check; needs S1 branch; G3
Tmyc t todo f - [T-myc] my_forms leg c; needs S3 merged
S5 p todo f - [U4a] keyed confirm over a form plan, MESSAGE_FILL_COMMANDS, reserved-set and T9 grammar; G4a
S6 p todo f - [U4b1] ch_form_fill, verbs, purge, opt-out and HALT interplay; needs S1, S5; G4b
S7 p todo f - [U4b2] bindings, review, link, due notice, metering; needs S3, S4, S6; G4b
T1 t todo f - /web/forms/define; needs S1 merged
T2a t todo f - /web/forms/my; needs S4 merged (stubs)
T2b t todo f - signature canvas and upload; needs S1 merged
T3 t todo f - tl form my, distribute, distributions, tl permit kinds; needs S4 (and S2 for kinds)
T7 t todo l - docs; last; AGENTS.md row is OWNER (gates-and-rules, G5)
Ids: S<n> and T<nn> in file names are the board ids above; the README names the units (U1 ...). Spec files: S1-format3-package-forms.md, T0-demo-stub.md.
## DEC
D1 2026-12-20 G0 answered by owner defaults (OQ1 to OQ8 as written, ADR-0080 and ADR-0081 accepted, commit 6237157ca); no wait
D2 2026-12-20 P2-FIELD is on the trunk: message legs do not wait, no DEFERRED rows for clauses 3 5 6 7 10
D3 2026-12-20 no PLANCHK: F1 to F18 answered in the README, no new scope
D4 2026-12-20 T0 is lean (script, dispatcher, world, test; 4 files). The seed section skeleton is T0b, so no batch holds 3 items; the demo stays red at the generator until T0b, as P2-FIELD T01
D5 2026-12-20 one driver module per clause p2_siteforms_c<NN>_<name>.py, written by the unit that turns it green; clauses with several owners (3 5 8 9) take one leg_<unit> function per unit; no unit edits another unit's module except to add its own leg
D6 2026-12-20 LOOKUP_TYPES ships five types (scaffold.Scaffold, awp.IWP, awp.ScopeItem, permits.Permit, engineering.Tag); "register item" has no record type yet (S1 spec D1)
D7 2026-12-20 message limits are constants in tl_core/forms/types.py until S7 reads forms.message.* settings; message_problems takes them as arguments (S1 spec D2)
D8 2026-12-20 S1 carries the seed re-point and the four fixtures moving into co.throughline.site-forms@1.0.0; split trigger: over about 120 seed lines or a red determinism test, then ticket T-seedpkg (lite)
## SEC   (none yet; reviews at C2 over Sec-1, 8 to 12 and at DONE for the rest)
## OPEN
Q1 dev/integration-branches.txt needs `integration p2/siteforms`; orchestrator adds it (owner-class). Not blocking W1 branches cut from p2/siteforms needs raised r1
Q2 design "register item" lookup type has no record type (D6): accept five types until P2-REGISTER lands, or name a type; needs orch raised r1 (S1 report repeats it)
Q3 S1 touches the frozen forms contract (types.py) and forms.Template columns: G1 approval before MERGE, owner via orch (95 line) raised r1
## NEXT
1. Orchestrator: add the integration line (Q1); run S1 (builder) and T0 (workflow, review lite) from p2/siteforms; merge T0 first (S1 driver modules read its world).
2. r2 after S1 and T0 merged (C1 = S1 merged and T0 red): write S2 (permit kinds, ADR-0081 rewrite) and S4 (distribution) specs, T0b, Trp; W2 is S2 with Trp stacked beside S4; T0b rides with a ticket workflow.
3. Held for r2 reads: design 3 (permit kinds, S2, S3), 4 (distribution, S4), 6.1 to 6.4; pins table in README for S2 and S4 gate lines.
4. r3 W3: S3 on the S2 branch, S5 on the P2-FIELD head, then T1, T3. r4 W4: S6 beside Tmyc, T2a, T2b. C2 whole suite detached (just gate-bg) when S1 S2 S3 S4 S5 are merged; r5 W5 S7 and T7.
5. Every piece gate names explicit existing test paths and runs just pins (L-P2-FIELD-1, L-P2-RT1-6); security reviews at C2 and DONE.
## REFS
Specs: docs/tickets/P2-SITEFORMS/S1-format3-package-forms.md, T0-demo-stub.md. Models: dev/demos/P2-FIELD.sh, p2_field_demo.py, tests/tools/test_demo_p2_field_script.py (T0); docs/tickets/P2-RT1/S1-route-format.md (package section shape). Reserved words: packages/tl-core/src/tl_core/channels/reserved.py. Fixtures: schema/fixtures/forms/templates/*.yaml. Reports go to docs/reports/P2-SITEFORMS/<id>.md.
## TRAPS
Provided tests: none committed (S1 names its cases in the spec; T0 writes its own text test). dev/pins.list and tests/pins/manifest.json move with S1; the orchestrator owns counts. Allow-lists, event-schemas.json, openapi and compat baselines are owner-held: a red there is a finding. Seed forms.py is shared by S1 (re-point) and later S4; S4 rebases. No confidentiality test runs in piece gates (process v3 section 9). L-P2-FIELD-4: a ticket gate may queue behind the whole-suite gate, run named paths with -n 4 and say so.
## METRICS r1 wall -, owner-wait 0 (G0 by defaults), AUTO/OWNER 0/0, blocks 0, hidden-SQL headroom not read (no unit touches it)
