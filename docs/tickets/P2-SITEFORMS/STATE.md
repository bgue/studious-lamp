# P2-SITEFORMS STATE  r=3 base=a42593767 C=C1 ck=0 gate=fail wt=/home/user/wt/siteforms
r3 (2026-12-21): board verified against git log (T0b, S2, S4 merged; S2 and S4 reports read). ck=0 only because pyright is red by design in 12 Trp files; gate=fail only for the owner-held compat baseline (S2 report). Batch written: workflow [Trp full, T0c lite] (one slot) + S3 builder (second slot); S5 spec written and held for the next free slot; T1, T2a, T2b, T3 wait for r4 (no slot). Plan: README.md. Branch p2/siteforms; unit branches p2/siteforms-<id>, worktrees /home/user/wt/sf-<id> (ids lower case: trp, t0c, s3, s5).
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p mrg f 8a5592898 [U1] format 3, numbering code, message check, package forms, package_loaders seam; G1 owner items pending (95)
T0 t mrg l e11363c16 demo script, dispatcher, world, text test
T0b t mrg l 33aca3c31 [new] seed section siteforms (jdoe, lhartmann forms superuser on P200); T0 test edit recorded by orchestrator
S2 p mrg f 11c6c91e5 [U2a] permit kinds as pack data (S2 P@ca4cf91dd); G2 pending with Trp; compat baseline owner-held red
S4 p mrg f a42593767 [U3] distribution, numbering, lookup, depth, my forms a d (S4 P@61d87de83 fx f13547d68 50bb7f2e3); G3 pending; leg b Blocked (Q6)
Trp t disp f - [T-rp] URGENT: 12 pyright errors block pushing p2/siteforms; spec Trp-permit-kind-repoint.md; merge first, rides G2
T0c t disp l - [new] demo env names (P2_FIELD_* exports) and publish as mokafor; two demo runs and P2-FORMS clause 7 run; spec T0c-demo-env-and-publisher.md
S3 p disp f - [U2b] SignOnPermit, Permit.SignedOn, request and hand-back answers, raise and stage bindings, my_rows; spec S3-permit-stages.md; G2b
S5 p stg f - [U4a] keyed confirm over a form plan, press, MESSAGE_FILL_COMMANDS, verbs; spec S5-keyed-confirm.md written; dispatch on the next free heavy slot; G4a, named human reviewer
Tmyc t todo f - [T-myc] my_forms leg c: reads `my_rows` of every registered source (S3 defines the row keys); needs S3 merged; write r4
Tlegb t todo f - [new] my_forms leg b: waits for Q6
S6 p todo f - [U4b1] ch_form_fill, verbs, purge, opt-out and HALT interplay; needs S1 (mrg), S5; G4b
S7 p todo f - [U4b2] bindings, review, link, due notice, metering; needs S3, S4, S6; G4b
T1 t todo f - /web/forms/define; S1 and the S4 stub page (pages/forms_define.py) are merged: ready, write r4
T2a t todo f - /web/forms/my; S4 merged (stub page pages/forms_my.py, walk blocks): ready, write r4
T2b t todo f - signature canvas and upload; S1 merged: ready, write r4
T3 t todo f - tl form my, distribute, distributions, tl permit kinds; S4 and S2 merged: ready, write r4
T7 t todo l - docs; last; AGENTS.md row is OWNER (gates-and-rules, G5)
Ids: S<n> and T<nn> in file names are the board ids above. Spec files in docs/tickets/P2-SITEFORMS/: S1-format3-package-forms, S2-permit-kinds, S3-permit-stages, S4-distribution-my-forms, S5-keyed-confirm, T0-demo-stub, T0b-seed-siteforms, T0c-demo-env-and-publisher, Trp-permit-kind-repoint (.md).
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
D10 2026-12-21 W2 was T0b + S2, then S4 into the freed slot; all merged
D11 2026-12-21 S2 owns the permit rename in permits, schema, seed, testkit permits and channel worlds; Trp owns tl-tui, tui fakes, api client, tl-mcp tests. Trp merges first at G2 so the tree is green again
D12 2026-12-21 shipped pack co.throughline.permits@1.0.0 carries shared ptw-sign-on and ptw-hand-back beside per-kind request and checks forms (14 forms); co.acme.permits@1.1.0 (roof_access) carries request and checks only
D13 2026-12-21 numbering: second pattern id forms.SubmissionCoded read by `get`, not `find`; no allocator code change (S4)
D14 2026-12-21 clause 8 permit-key legs wait for S3; S4 turned the distribution legs only
D15 2026-12-21 (r3) a company template is published by the administrator `mokafor`: `PublishFormTemplate` has scope company, `forms` declares no company roles (a company grant is refused), lhartmann holds `forms` superuser on P200 only (forms.distribute). Clauses 1 and 9 publish as mokafor (T0c); README clause 1 annotated. Owner may want otherwise: Q7
D16 2026-12-21 (r3) forms and permits depend on neither package, so stage forms reach people only through optional methods on the source found in `load_form_sources()` (the convention of `fields`, `problems`, `arguments`): S3 adds `raise_binding`, `stage_binding`, `my_rows` on the permit source and `bound.record(stage=)`, `bound.raise_record`; `tl_core/forms/types.py` stays frozen. T-myc reads `my_rows`
D17 2026-12-21 (r3) the Trp gate names every tests/confidentiality/test_forms_*.py file, the whole tl-mcp tests directory and the twin-walk (run, never edited; expected 1293). The TUI type filter now cycles the kinds of the unfiltered rows, in code order (as the area filter does): one TUI test expectation moves (hot work first becomes confined space first)
D18 2026-12-21 (r3) the P2-FORMS clause 7 demo run is T0c step 7; the orchestrator may run it instead and strike the step
D19 2026-12-21 (r3) S3 adds `form_pin` to `Permit.HandedBack` beside ADR-0081's `answers` (an answer cannot be read later without its pin); named for G2b
D20 2026-12-21 (r3) S5 takes the plan life as a parameter (U4b2 passes forms.message.idle_minutes) and adds no setting; the new verbs FORMS FILL BACK SKIP SAVE YES are S5's: U4b1 and U4b2 add none
## SEC   (none yet; reviews at C2 over Sec-1, 8 to 12 and at DONE for the rest)
## OPEN
Q1 dev/integration-branches.txt needs `integration p2/siteforms` (owner-class; not in this worktree's file); orchestrator adds it. Not blocking. raised r1
Q3 G1 owner items (APPROVALS P2-SITEFORMS-U1 logged pending): types.py contract, Template columns, package forms section, package_loaders seam, Draft default 3 in openapi, `just compat-update`; needs owner via orch. raised r1
Q4 plan demo clause 3 says audience `role:foreman`, no module role named foreman exists; default applied (account:rgarcia and account:cbrooks; role and word entries are built and tested). Owner may name another way. needs orch raised r2
Q5 G2 line (S2 with Trp): `just compat-update` for the `Permit.Requested` break, the OWNER pins (AGENT_MAY row for GET /permits/kinds, twin-walk count now 1293 after S2 and S4), the shipped six kinds, D3 wording (pack in force per project once published and adopted); the compat baseline stays one owner-held red at the tranche (S4 adds an additive stale baseline; S3 adds more: one `compat-update` after S3). needs owner via orch raised r2
Q6 my forms leg (b) (an open assignment's step-evidence form) is Blocked from S4: forms has no dependency on assign or route and both read forms by raw SQL. Options: A recommended: route (or assign) registers a form source for its record type with the optional `my_rows(conn, viewer, now, scope)` method of D16 (the read view lives in that module, no pyproject edit in forms, the viewer's filter applies there); B approve a forms dependency on assign or route (pyproject edit, module conformance tests); C drop leg (b) from v1: steps are reached from the traveler page and its QR. Needs the orchestrator, owner if B. raised r3 (S4 report)
Q7 who publishes a company template: `forms` has no company-level roles, so only the administrator can; the controller lhartmann publishes nothing. Recommend keep (templates belong to the company; v1 demo uses mokafor, D15). Changing it means `company_roles=True` on the forms module spec and a roles-table decision: auth-adjacent, owner gate. needs owner raised r3
Q8 the new-project bootstrap of `co.throughline.permits@1.0.0` (it sits in schema/fixtures/packages, which the default provider does not read, so a project has it only after publish and adopt; the seed does this): a follow-up if the owner wants every project to start with it. needs owner raised r3 (S2 report item 3, D3)
Q9 TUI wording: the permit register still says "type" for the kind (filter caption, summary, column). Default: unchanged; a wording ticket if the owner asks. needs owner (low) raised r3
## NEXT
1. Orchestrator: run the workflow [Trp full, T0c lite] and the S3 builder now (disjoint paths: tui, testkit tui fakes, api client, mcp tests vs demo script and drivers vs permits, schema, forms bound.py, c05 driver). Merge Trp first, it un-reds pyright; then `just check` and push p2/siteforms to hosted CI. Merge T0c next. S3 `git merge p2/siteforms` before its last `just check` if Trp merged by then.
2. Free slot: dispatch S5 (spec ready, held; independent of S3). Orchestrator may run `TL_DEMO_BACKENDS=sqlite just demo P2-FORMS` itself (D18).
3. r4 (after Trp and T0c merged and the S3 branch exists): write T1, T2a, T2b, T3 (all ready, disjoint pages and CLI), Tmyc (after S3 merged), Tlegb (after Q6). W4 beside S5: T1, T2b, T3.
4. Gates for the owner, batched: G1, G2 (with Trp), G3 pending now; G2b after S3; G4a after S5; G4b after W5; G5 at C2 and DONE.
5. C2 whole suite detached (just gate-bg) when S1 S2 S3 S4 S5 are merged; r5 W4 S6 beside Tmyc, T2a; r6 W5 S7 and T7.
6. Every piece gate names explicit existing test paths, includes dev/tests when it adds a file under dev/ or a docs literal, and gate-pg on any directory with a [postgres] variant; run just pins (L-P2-FIELD-1, L-P2-RT1-6).
## REFS
Specs: see Ids line. Reports: docs/reports/P2-SITEFORMS/{S1,S2,S4,T0,T0b}.md; S2 report has the Trp grep list; S4 report has the pins a new command moves and the Blocked leg b. Models: schema/fixtures/packages/co.throughline.permits@1.0.0.yaml (pack, 14 forms), tl_mod_permits/{kinds.py,form_source.py,handlers/permit.py}, tl_mod_forms/bound.py, tl_core/channels/{grammar.py,reserved.py,act.py,stopwork/{store,confirm}.py,inbound/{receive,env,handlers}.py}, dev/demos/p2_siteforms_c0{1,2,3,4,8,9}_*.py (green drivers), docs/tickets/P2-RT1/STATE.md D33 (web stubs; stubs for T1 and T2a are committed by S4). Design: docs/build-spec/module-designs/site-forms.md 3, 4, 5, 6.
## TRAPS
Provided tests: none committed (each spec names its cases). A gate over tests/tools or demo seeds costs about 45 min: name explicit files, run pin files alone first. A demo run generates the seed: 3 to 4 minutes per backend. The first merge after any change stales ok-keys. Allow-lists, event-schemas.json, openapi baseline and compat-update are owner-held; valid_time_baseline.toml never grows (tag a slot `tl:valid_time`). Haiku tickets never write auth, migration, schema or security code. T0 SECTIONS omits models on purpose (D9). L-P2-FIELD-4: a gate may queue behind the whole-suite gate, run named paths with -n 4 and say so. Pyright is RED at p2/siteforms until Trp merges (12 errors: tl_testkit/tui/fakes_permits.py 3, tl-tui embedded.py 1, permit_text.py 2, widgets/permit_log.py 2, tests 4): a builder's `just check` shows exactly these, anything else is its own. `check-pins.sh` reads added `len(...) == NN` lines: assert on names. A wide `just gen` rewrites gen_pin_manifest: run it before `just check`. A new module event needs a `tl:valid_time` slot. P2-FIELD's World reads P2_FIELD_WORKDIR and P2_FIELD_PASSWORD (T0c exports them from the script). Forms cannot import permits, assign or route (D16, Q6).
## METRICS r3 wall -, owner-wait G1 G2 G3 pending, AUTO/OWNER 0/G1 6 items, blocks 1 (S4 leg b, Q6), hidden-SQL headroom 1579 bytes (cap 20000), S3 must not touch it
