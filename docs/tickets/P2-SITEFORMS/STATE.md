# P2-SITEFORMS STATE  r=4 base=0ade05bcd C=C1 ck=1 gate=fail wt=/home/user/wt/siteforms
r4 (2026-12-21): board verified against git log (Trp 23e95d4aa, S3 ac06aa96c, T0c 39ef054aa merged; S5 running in sf-s5). ck=1 and gate=fail only for the owner-held `tl_schema.compat --check` (S2 `Permit.Requested` break, Q5); pyright 0. p2/siteforms is NOT pushed until the owner runs `just compat-update`. Batch: workflow W4 [T0d lite, T1 full, Tmyc full] (one slot) + S9 builder (second slot) beside S5 (third). Written and held: S6 (after S5), S8 (after Tmyc, a free slot), T2a and T3 (W5, after S9). T2b is escalated into S9. S7 is written r6 after the S6 report. Plan: README.md. Branch p2/siteforms; unit branches p2/siteforms-<id>, worktrees /home/user/wt/sf-<id> (ids lower case).
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p mrg f 8a5592898 [U1] format 3, numbering code, message check, package forms, package_loaders seam; G1 owner items pending (95)
T0 t mrg l e11363c16 demo script, dispatcher, world, text test
T0b t mrg l 33aca3c31 [new] seed section siteforms (jdoe, lhartmann forms superuser on P200)
S2 p mrg f 11c6c91e5 [U2a] permit kinds as pack data; G2 pending with Trp; compat baseline owner-held red
S4 p mrg f a42593767 [U3] distribution, numbering, lookup, depth, my forms a d; G3 pending
Trp t mrg f 23e95d4aa [T-rp] permit_type to permit_kind in tl-tui, testkit, api client, mcp tests; pyright 0; rides G2
T0c t mrg l 39ef054aa [new] P2_FIELD_* exports; clauses 1 and 9 publish as mokafor; demo "3 4 8" and "1 2 9" pass on sqlite
S3 p mrg f ac06aa96c [U2b] SignOnPermit, SignedOn, stage forms, my_rows, registry door; review pass; G2b pending; notes F1 to F4 = D25 to D27
S5 p disp f - [U4a] keyed confirm, MESSAGE_FILL_COMMANDS, verbs; running in sf-s5 (nothing to write); G4a, named human reviewer
T0d t disp l - [new] P2-FORMS driver renamed (site-induction), clause 7 run, c05 permit driver run once; W4; spec T0d-demo-forms-and-permit-run.md
T1 t disp f - /web/forms/define (JSON paste, check, draft, publish by command); W4; spec T1-web-forms-define.md
Tmyc t disp f - [T-myc] my_forms lists `my_rows` of every source as kind `step` (legs b and c); W4; spec Tmyc-my-forms-rows-of-sources.md
S9 p disp f - [new, replaces T2b] stage forms (route, web, CLI), subject on the fill page, signature canvas and upload claim, F4; G3c; spec S9-fill-page-reach.md
S8 p todo f - [Tlegb as a piece] route form source with `my_rows` (leg b); written, dispatch after Tmyc on a free slot; G3b; spec S8-route-my-rows-source.md
S6 p todo f - [U4b1] ch_form_fill, verbs, purge, opt-out, HALT; written against S5, DISPATCH AFTER S5 MERGED; amend the (S5?) lines from its report; G4b
S7 p todo f - [U4b2] bindings, review, link, due notice, metering; needs S3 (mrg), S4 (mrg), S6; spec written r6 from the S6 report
T2a t todo f - /web/forms/my + read mirror (count 68 to 69); spec written, W5 after Tmyc and S9
T3 t todo f - tl form my, distribute, distributions, tl permit kinds, publish key fix; spec written, W5 after S9 (shared cli.py)
T2b t esc f - signature canvas and upload: escalated to S9 (D21)
T7 t todo l - docs; last; AGENTS.md row is OWNER (G5); add Sec-18 to the plan, the CLI reference lines for T3, the JSON-only define page
Ids: S<n> and T<nn> in file names are the board ids. Spec files in docs/tickets/P2-SITEFORMS/: S1 to S6, S8, S9 (S5 and S6 hold), T0, T0b, T0c, T0d, T1, T2a, T3, Tmyc, Trp (.md; full names in the directory).
## DEC
D1 2026-12-20 G0 answered by owner defaults (OQ1 to OQ8 as written, ADR-0080 and ADR-0081 accepted, 6237157ca); no wait
D2 2026-12-20 P2-FIELD is on the trunk: message legs do not wait, no DEFERRED rows for clauses 3 5 6 7 10
D3 2026-12-20 no PLANCHK: F1 to F18 answered in the README, no new scope
D4 2026-12-20 T0 is lean (script, dispatcher, world, test; 4 files); the seed section is T0b
D5 2026-12-20 one driver module per clause p2_siteforms_c<NN>_<name>.py, written by the unit that turns it green; clauses with several owners (3 5 8 9) take one `leg_<unit>` function per unit; no unit edits another unit's module except to add its own leg
D6 2026-12-20 LOOKUP_TYPES ships five types; "register item" stays out until P2-REGISTER lands (Q2 closed)
D7 2026-12-20 message limits are constants (tl_core/forms/types.py; S6 `FILL_IDLE_MINUTES`) until S7 reads forms.message.* settings
D8 2026-12-20 S1 carried the seed re-point; merged without the T-seedpkg split
D9 2026-12-21 the `models` omission in SECTIONS (P2-SITEFORMS.sh) stays as P2-FIELD lists it
D10 2026-12-21 W2 was T0b + S2, then S4 into the freed slot; all merged
D11 2026-12-21 S2 owns the permit rename in permits, schema, seed, testkit permits and channel worlds; Trp owned tl-tui, tui fakes, api client, tl-mcp tests (merged first at G2)
D12 2026-12-21 shipped pack co.throughline.permits@1.0.0 carries shared ptw-sign-on and ptw-hand-back beside per-kind request and checks forms (14 forms); co.acme.permits@1.1.0 (roof_access) carries request and checks only
D13 2026-12-21 numbering: second pattern id forms.SubmissionCoded read by `get`, not `find`; no allocator code change (S4)
D14 2026-12-21 clause 8 permit-key legs wait for S3 (now merged); S4 turned the distribution legs
D15 2026-12-21 a company template is published by the administrator `mokafor` (`forms` has no company roles); lhartmann holds `forms` superuser on P200 only (forms.distribute); clauses 1 and 9 publish as mokafor (T0c). Owner kept admin-only publishing (Q7 closed, r4)
D16 2026-12-21 forms and permits depend on neither package: stage forms reach people only through optional methods on the source found in `load_form_sources()` (`raise_binding`, `stage_binding`, `my_rows`); `types.py` stays frozen
D17 2026-12-21 the Trp gate named every tests/confidentiality/test_forms_*.py and the twin-walk (expected 1293); TUI type filter cycles the kinds of the unfiltered rows
D18 2026-12-21 the P2-FORMS clause 7 run moved from T0c step 7 to T0d (T0c did not run it)
D19 2026-12-21 S3 added `form_pin` to `Permit.HandedBack` beside ADR-0081's `answers`; named for G2b
D20 2026-12-21 S5 takes the plan life as a parameter and adds no setting; the verbs FORMS FILL BACK SKIP SAVE YES are S5's: S6 and S7 add none
D21 2026-12-21 (r4) T2b is escalated to the builder piece S9: nothing in tl_mod_forms checks a signature answer (any 26-character id passes `_format3_value_problem`) and nothing turns the held upload of `POST /web/uploads/p/{project}` into a file at submit; the claim is file and access code. New security row Sec-18 (a signature answer names a file the submitter may not name): covered in S9, G3c
D22 2026-12-21 (r4) the define page takes JSON (tl-web has no pyyaml; a YAML paste admits alias bombs in the 64 KiB cap); `tl form publish FILE` keeps YAML (Q10)
D23 2026-12-21 (r4) rows from a form source's `my_rows` are kind `step` in `MyFormRow` (no new Kind: OpenAPI and its baseline do not move); a row may carry `web` (must start `/web/`); permit rows link `/web/forms/for/<key>?stage=`, opened by S9; a source that raises is skipped with its exception type logged (Tmyc)
D24 2026-12-21 (r4) Q6 option A applied: S8 registers a form source `route.Traveler` in the route package (entry point; `binding` answers None; no forms or pyproject edit in forms); a step row links `/web/forms/t/<id>?project=P&subject=<traveler key>`, the `subject` query is S9 part B
D25 2026-12-21 (r4) S3 review F2 kept: `my_rows` offers the hand-back form to the requester or holder only, the handler allows requester or controller; a controller hands back without the form pin only where the kind names no hand-back form (Q11)
D26 2026-12-21 (r4) S3 review F3: `fixed_args["_context"]` of the stage and raise bindings is never serialised: S6 stores the target after `arguments` and tests it, S9 tests the stage page, S7 inherits both
D27 2026-12-21 (r4) S3 review F4: the sign-on binding carries no `expected_version` (a sign-on by one person must not stale another's open page); the hand-back keeps it. One line in tl_mod_permits/form_source.py (~217) inside S9, with a test
D28 2026-12-21 (r4) `tl form publish` filtered out `numbering_code` and `channels` (a format 3 file lost both): fixed in T3
D29 2026-12-21 (r4) pieces are now nine (U1, U2a, U2b, U3, U4a, U4b1, U4b2, S8, S9): over the rule-2 target, waived: S8 and S9 each close a gap found in S3 and S4 and have their own gate
D30 2026-12-21 (r4) Q8 and Q9 stay owner defaults: Q8 bootstrap of the permits pack only if the owner asks, Q9 wording ticket later
## SEC   (Sec-1, 8 to 12 at C2; the rest at DONE; Sec-18 new, S9, G3c)
none yet: no security review has run; S3 and S4 diffs were full-reviewed by the reviewer agent only (pass; F1 to F4 above)
## OPEN
Q1 dev/integration-branches.txt needs `integration p2/siteforms` (owner-class); orchestrator adds it; not blocking. raised r1
Q3 G1 owner items (types.py contract, Template columns, package forms section, package_loaders seam, Draft default 3 in openapi, `just compat-update`); needs owner via orch raised r1
Q4 plan demo clause 3 says `role:foreman`; no such module role; default applied (account:rgarcia and account:cbrooks). Owner may name another way. raised r2
Q5 G2 line (S2 with Trp), G2b (S3): `just compat-update` (Permit.Requested break, S3's additions, S4's stale baseline: one run after S3), OWNER pins (AGENT_MAY row GET /permits/kinds, twin-walk 1293, access-words 120, SignOnPermit exclusion, permissions snapshot), shipped six kinds, D3 wording, D19; p2/siteforms is not pushed until then. needs owner via orch raised r2
Q8 bootstrap of `co.throughline.permits@1.0.0` for new projects (default: only after publish and adopt; the seed does it): follow-up only if the owner asks. needs owner (low) raised r3
Q9 TUI wording: the permit register says "type" for the kind; default unchanged; wording ticket later. needs owner (low) raised r3
Q10 the define page takes JSON only (D22); YAML paste would need pyyaml declared in tl-web and an alias guard. Default: JSON. needs owner (low) raised r4
Q11 S3 F2 (D25): the hand-back form is offered to the requester or holder, the handler also lets a controller hand back; a controller cannot reach the form from my forms. Default: unchanged. needs owner (low) raised r4
Q12 S3 saw 39 errors in tests/confidentiality/test_forms_sources_walk.py (rig had no pack adopted) before Trp; Trp edited that file (6327886f7) and D17 names it: orchestrator confirms it is green at the next gate; S8 and S9 name it too. needs orch raised r4
Q13 `photo` answers of format 1 and 2 have the same unchecked file id as the signature (S9 reports one line; not fixed here). needs owner (low) raised r4
## NEXT
1. Orchestrator: run workflow W4 [T0d lite, T1 full, Tmyc full] and the S9 builder now, beside S5 (three heavy slots; two heavy test runs at once at most). Disjoint paths: dev/demos and tests/tools; tl-web forms_define; tl_mod_forms my_forms.py; tl_mod_forms cli, routes, bound, submission, tl-web fill page, permits form_source (one line).
2. When S5 merges: dispatch S6 (r5 supervisor amends the (S5?) lines from docs/reports/P2-SITEFORMS/S5.md first). When Tmyc merges and a slot frees: S8.
3. When S9 merges: W5 [T3, T2a] (shared cli.py, reads.py and the mirror count pin). T2a also wants Tmyc merged.
4. r5 or r6: write S7 from the S6 report (needs S3, S4, S6); S7 must keep D26 and add the review line, link, notices, metering.
5. Orchestrator also: run `CLAUSES="1 2 3 4 5 8 9"` on postgres once at C2 (T0c ran sqlite only); the full P2-SITEFORMS demo needs S6 and S7 for clauses 5 to 7 and 10.
6. Owner gates batched: G1, G2 (with Trp), G2b, G3 pending now; G3b after S8, G3c after S9, G4a after S5, G4b after S6 and S7, G5 at C2 and DONE; owner runs `just compat-update` once after S9 (S9 adds an additive query).
7. C2 whole suite detached (just gate-bg) when S1 to S5 and S9 are merged; security review at C2 over Sec-1, 8 to 12 and Sec-18.
8. Every piece gate names explicit existing test paths, includes dev/tests when it adds a file under dev/ or a docs literal, and gate-pg on any directory with a [postgres] variant; run just pins (L-P2-FIELD-1, L-P2-RT1-2, L-P2-RT1-6).
## REFS
Specs: see Ids line. Reports: docs/reports/P2-SITEFORMS/{S1,S2,S3,S4,T0,T0b,T0c,Trp}.md; S3 report has the my_rows contract, the `_context` note and the 9 deviations; APPROVALS S3 line has review notes F1 to F4. Models: schema/fixtures/packages/co.throughline.permits@1.0.0.yaml (14 forms), tl_mod_permits/{kinds.py,form_source.py,handlers/permit.py}, tl_mod_forms/{bound.py,my_forms.py,routes.py,cli.py,distribution_views.py}, tl-web pages/{forms.py,forms_define.py,forms_my.py} (the two are stubs), reads.py MIRRORS (68), tl_core/files/{uploads.py,photo_attach.py}, tl_core/channels/{grammar.py,reserved.py,act.py,stopwork/,inbound/}, dev/demos/p2_siteforms_c0{1,2,3,4,5,8,9}_*.py (green but c05 never run live: T0d), docs/tickets/P2-RT1/STATE.md D33. Design: docs/build-spec/module-designs/site-forms.md 2 to 6.
## TRAPS
Provided tests: none committed (each spec names its cases). A gate over tests/tools or demo seeds costs about 45 min: name explicit files, run pin files alone first. A demo run generates the seed: 3 to 4 minutes per backend. The first merge after any change stales ok-keys. Allow-lists, event-schemas.json, openapi baseline and compat-update are owner-held; valid_time_baseline.toml never grows (tag a slot `tl:valid_time`). Haiku tickets never write auth, migration, schema or security code. T0 SECTIONS omits models on purpose (D9). L-P2-FIELD-4: a gate may queue behind the whole-suite gate, run named paths with -n 4 and say so. `just check` is red ONLY at `tl_schema.compat --check` until the owner runs `just compat-update`: every ticket says so. `check-pins.sh` reads added `len(<registry word>) == NN` lines: assert on names (the mirror count `len(MIRRORS) == 68` does not match its words; T2a raises it). A wide `just gen` rewrites gen_pin_manifest: run it before `just check`. A new module event needs a `tl:valid_time` slot. P2-FIELD's World reads P2_FIELD_WORKDIR and P2_FIELD_PASSWORD (T0c exports them). Forms cannot import permits, assign or route (D16). A new entry point in a package pyproject needs `uv sync` before tests see it (S8). `tl form publish` ignores unknown keys silently (fixed for two in T3). The define page and the fill page are plain forms or SurveyJS glue: no inline script, no `on*`, no `style=` (CSP; tests assert it).
## METRICS r4 wall -, owner-wait G1 G2 G2b G3 pending (4 gates), AUTO/OWNER 0/G1 6 items, blocks 0 (Q6 answered), hidden-SQL headroom 1579 bytes (cap 20000), S8, S9 and S6 must not touch it
