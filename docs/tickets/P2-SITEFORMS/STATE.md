# P2-SITEFORMS STATE  r=5 base=a6338b26d C=C2 ck=1 gate=fail wt=/home/user/wt/siteforms
r5 (2026-12-21): board verified against git log (Trp, S3, T0c, S9 c6cce8f09, S5 a67ad7030 with fx 14665f8af, T1 38198f750, Tmyc d880c0491 merged; T0d running in sf-t0d). C2 reached: S1 to S5 and S9 are merged. ck=1 and gate=fail only for the owner-held `tl_schema.compat --check` (S2 `Permit.Requested` break, Q5); pyright 0. p2/siteforms is NOT pushed until the owner runs `just compat-update`. This round: S6 amended (every (S5?) line resolved, F5 to F7 obligations in), S7 written (dispatch after S6), T2a and T3 re-checked against S9 and Tmyc and ready, S8 ready. DISPATCH NOW: W5 workflow [T2a, T3] (one slot), S6 builder (second slot), S8 builder (third slot, or the one T0d frees). Plan: README.md. Branch p2/siteforms; unit branches p2/siteforms-<id>, worktrees /home/user/wt/sf-<id> (ids lower case).
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p mrg f 8a5592898 [U1] format 3, numbering code, message check, package forms, package_loaders seam; G1 owner items pending (95)
T0 t mrg l e11363c16 demo script, dispatcher, world, text test
T0b t mrg l 33aca3c31 [new] seed section siteforms (jdoe, lhartmann forms superuser on P200)
S2 p mrg f 11c6c91e5 [U2a] permit kinds as pack data; G2 pending with Trp; compat baseline owner-held red
S4 p mrg f a42593767 [U3] distribution, numbering, lookup, depth, my forms a d; G3 pending
Trp t mrg f 23e95d4aa [T-rp] permit_type to permit_kind in tl-tui, testkit, api client, mcp tests; rides G2
T0c t mrg l 39ef054aa [new] P2_FIELD_* exports; administrator publishes company templates; demo "3 4 8" "1 2 9" pass on sqlite
S3 p mrg f ac06aa96c [U2b] SignOnPermit, SignedOn, stage forms, my_rows, registry door; G2b pending; review notes = D25 to D27
S9 p mrg f c6cce8f09 [new, was T2b] stage query, subject, signature canvas and claim (Sec-18); G3c pending; review notes in DEFERRED row
S5 p mrg f a67ad7030 [U4a] keyed confirm, MESSAGE_FILL_COMMANDS, verbs, ch_form_try; fx 14665f8af F1 to F4; G4a pending, human reviewer
T1 t mrg f 38198f750 /web/forms/define (JSON paste, check, draft, publish by command)
Tmyc t mrg f d880c0491 [T-myc] my_forms lists source rows as kind `step`; review notes F1 to F4 LO in DEFERRED (With S8)
T0d t disp l - [new] P2-FORMS driver renamed (site-induction), clause 7 run, c05 permit driver run once; W4 remainder in sf-t0d
S6 p todo f - [U4b1] DISPATCH NOW (2nd slot): ch_form_fill, verbs, answer routing in receive, lock gating, purge, opt-out, HALT; spec amended r5; G4b
S8 p todo f - [Tlegb as a piece] DISPATCH NOW (3rd slot or T0d's): route form source with `my_rows` (leg b); spec S8-route-my-rows-source.md; G3b
T2a t todo f - DISPATCH NOW in W5 (one slot with T3): /web/forms/my page + read mirror (count 68 to 69); facts re-checked r5
T3 t todo f - DISPATCH NOW in W5: tl form my, distribute, distributions, tl permit kinds, publish key fix (D28); S9 merged, cli.py free
S7 p todo f - [U4b2] spec written r5 (S7-fill-bindings-review.md); DISPATCH AFTER S6 MERGED; two commit parts, cut point named; G4b with S6
T2b t esc f - escalated into S9 (D21): done
T7 t todo l - docs; last; AGENTS.md row is OWNER (G5); add Sec-18 to the plan, the CLI reference lines for T3, the JSON-only define page
Ids: S<n> and T<nn> in file names are the board ids. Specs in docs/tickets/P2-SITEFORMS/: S1 to S9 (S7 = S7-fill-bindings-review.md), T0, T0b, T0c, T0d, T1, T2a, T3, Tmyc, Trp (.md; full names in the directory).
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
D31 2026-12-21 (r5) a message fill's answers are routed in `receive` by one new optional `ReceiveEnv.form_answer` and a core read `formfill.store.state`: free or key text with a live fill, a live form plan or an expired fill is never posted to a thread and never sets the focus (closes S5 F5); a stop-work plan still wins `Y` and `NO` (S6)
D32 2026-12-21 (r5) every S6 handler calls `lock.locked` after `answer.standing` (S5 F6); `NO` is the discard word and never an answer, so a `yes_no_na` question is asked as 1 yes, 2 no, 3 n/a (S6)
D33 2026-12-21 (r5) `ch_form_fill` keeps answers only in `answers_json`, `state_json` is `{fmt, at, phase}`, `target_json` holds no `fixed_args`: the confirm rebuilds the binding as the person (D26); the digest of pin, command and arguments detects a moved target, since S9 left the hand-back unpinned (S6, S7)
D34 2026-12-21 (r5) the "form due" notice is a direct `NoticeRequest` from a forms job with a deterministic event id, not an event and not a `SOURCES` row (the table is event-driven; a due time is not an event; no schema change); no scheduler is built in P2 (S7 item 7)
D35 2026-12-21 (r5) S7 is one spec in two commit parts (part 1: keyed open, review, run, settings, clauses 5 6 8; part 2: link, due notice, metering, clauses 3 10); cut point at about 1,500 lines for part 1 or 2,200 in all, then part 2 becomes S7b. S7 adds one optional permit source method `message_entry` (D16 style) and splits `bound.command_of` out of `_send`
D36 2026-12-21 (r5) T2a keeps Haiku tier with 7 files (three are one-line pin edits; the demo leg may be cut to a DEFERRED line); a bare `FILL` lists like `FORMS` in S6 and starts the form of the last due notice in S7
## SEC   (Sec-1, 8 to 12 at C2; the rest at DONE; Sec-18 new, S9, G3c)
F1 MD fixed@14665f8af S5 review: try charged before the code check (the old order let a burst of guesses pass the cap)
F2 MD fixed@14665f8af S5 review: day count was read-then-write (lost increments, index collision); now one atomic statement
F3 MD fixed@14665f8af S5 review: a press on another sender's review counted on the OWNER's day; now the presser's own day only
F4 LO fixed@14665f8af S5 review: reply oracle for a foreign press; now one `form.expired` line for dead, void, used, unknown and foreign
F5 LO open S5 note: a typed code outside `YES <code>` posted to the thread while a plan is live; closed by S6 routing (D31), proven at S6 review
F6 LO open S5 note: FILL and form_verb not lock-gated in S5; closed by S6 (D32), proven at S6 review
F7 LO open S5 note: the `act_as_person` walk allows the whole channels package; DOORS covers three functions; S6 adds a formfill source walk
No security review has run; S3, S4, S5 and S9 diffs were full-reviewed by the reviewer agent only. C2 security review is now due (NEXT 5).
Wave security review 2026-12-22 (`a6338b26d..1fa3b8398`, all Sec rows): W-F1 HI, W-F2 to W-F6 MD, W-F7 to W-F9 LO. Rows Sec-2, 5, 6, 7, 8, 10, 11, 12, 14 to 17 pass.
W-F1 HI open S10 a form answer replaces a waiting stop-work plan: `Y` then stops nothing
W-F2 F3 F4 MD open S10 late answer posted to a thread after the purge; `FILL <number>` opens another project's form; the project cap picks a project unasked
W-F5 F6 MD open S11 a stage form sent as a general form; stage answers skip lookup and signature checks
W-F7 F8 F9 LO open S10 disabled account; digest outlives the answers; lists cut silently
## OPEN
Q12 N1: `RequestPermit` and `HandBackPermit` pass without the form a kind names (ADR-0081 calls the request form required; D25 says hand-back without one only where the kind names none). Default: unchanged. needs owner
Q13 N3: END, CANCEL, QUIT, LEAVE or ARRET as the first word of a form answer opts the person out of all texts; the prompt names only STOP. Default: unchanged. needs owner (with the SMS provider)
Q1 dev/integration-branches.txt needs `integration p2/siteforms` (owner-class); orchestrator adds it; not blocking. raised r1
Q3 G1 owner items (types.py contract, Template columns, package forms section, package_loaders seam, Draft default 3 in openapi, `just compat-update`); needs owner via orch raised r1
Q4 plan demo clause 3 says `role:foreman`; no such module role; default applied (account:rgarcia and account:cbrooks). Owner may name another way. raised r2
Q5 G2 line (S2 with Trp), G2b (S3), G3c (S9), G4a (S5): `just compat-update` (Permit.Requested break, S3's additions, S4's stale baseline, S9's additive `stage` query on GET /forms/for: one run now that S9 is merged), OWNER pins (AGENT_MAY row GET /permits/kinds, twin-walk 1293, access-words 120, SignOnPermit exclusion, permissions snapshot), shipped six kinds, D3 wording, D19; p2/siteforms is not pushed until then. needs owner via orch raised r2
Q8 bootstrap of `co.throughline.permits@1.0.0` for new projects (default: only after publish and adopt; the seed does it): follow-up only if the owner asks. needs owner (low) raised r3
Q9 TUI wording: the permit register says "type" for the kind; default unchanged; wording ticket later. needs owner (low) raised r3
Q10 the define page takes JSON only (D22); YAML paste would need pyyaml declared in tl-web and an alias guard. Default: JSON. needs owner (low) raised r4
Q11 S3 F2 (D25): the hand-back form is offered to the requester or holder, the handler also lets a controller hand back; a controller cannot reach the form from my forms. Default: unchanged. needs owner (low) raised r4
Q12 S3 saw 39 errors in tests/confidentiality/test_forms_sources_walk.py (rig had no pack adopted) before Trp; Trp edited that file (6327886f7) and D17 names it: orchestrator confirms it is green at the C2 whole-suite gate; S8 names it. needs orch raised r4
Q13 `photo` answers of format 1 and 2 have the same unchecked file id as the signature (S9 reports one line; not fixed here). needs owner (low) raised r4
Q14 Tmyc review notes (DEFERRED row "With S8"): `links.message` is true for an intake template (S6 `open_form` re-checks, so no leak), `ORDER BY template_version` ambiguity, the 1000 cap still calls later sources, a `FormSourceLoadError` fails the whole page. Default: a small Haiku ticket `Tmyc-fx` after S8 only if the owner wants it. needs orch (low) raised r5
Q15 S9 Q1: pin the hand-back with `expected_version`? As built a hand-back after a suspension goes through; S7 then detects "that changed" by the rebuilt binding and the digest only. Default: unchanged. needs owner (low) raised r5
Q16 S7 builds no scheduler for the due-notice run (no scheduler exists in P2; the world calls it after the clock moves, as it calls `NoticeWorker.run_once`): orchestrator adds a DEFERRED row at S7 merge. needs orch (low) raised r5
## NEXT
1. Orchestrator, now, three heavy slots: W5 workflow [T2a, T3] (review full, disjoint paths: tl-web pages and reads vs tl_mod_forms cli and permits cli; two worktrees, one slot); S6 builder (sf-s6; paths channels/formfill, receive.py, templates.py, channel module names and purge, testkit; heavy gate on test_channels_*); S8 builder (sf-s8; route module only) in the third slot, or the slot T0d frees. At most two heavy test runs at once: S6 and S8 gates do not run beside the C2 whole suite (L-P2-FIELD-4: queue or name paths with -n 4 and say so).
2. When S6 merges: r6 supervisor reads docs/reports/P2-SITEFORMS/S6.md, amends only the (S6?) line of S7 (and any name that moved), then dispatches S7. S7 needs S3, S4, S5, S6 merged: all but S6 are.
3. When T2a, T3 and S8 merge: T7 (docs) is written and dispatched last (AGENTS.md row is OWNER, G5; Sec-18 in the plan, CLI reference lines, JSON-only define page, one line on the message verbs after S6).
4. Owner gates batched, all pending: G1, G2 (with Trp), G2b, G3, G3c (S9), G4a (S5, human reviewer); G3b after S8, G4b after S6 and S7, G5 at DONE. The owner runs `just compat-update` ONCE now (S2 break, S3 and S4 baselines, S9 additive query) and then p2/siteforms may be pushed.
5. C2: start the whole suite detached (just gate-bg) on the p2/siteforms head and the security review over Sec-1, 8 to 12 and Sec-18 (`<base before wave>..<head>`, findings as F<n> HI|MD|LO file:line); run `CLAUSES="1 2 3 4 5 8 9"` on postgres once (T0c ran sqlite only); the c05 permit driver is run live by T0d.
6. Clauses 5 to 7 and 10 stay red until S6 and S7 merge; clause 7 turns green at S6, clauses 3 (message leg), 5, 6, 8 (message legs), 10 at S7.
7. Every piece gate names explicit existing test paths, includes dev/tests when it adds a file under dev/ or a docs literal, gate-pg on any directory with a [postgres] variant; run just pins (L-P2-FIELD-1, L-P2-RT1-2, L-P2-RT1-6).
## REFS
Specs: see Ids line. Reports: docs/reports/P2-SITEFORMS/{S1,S2,S3,S4,S5,S9,T0,T0b,T0c,T1,Tmyc,Trp}.md (S5: signatures, F1 to F7; S9: claim rules, stage reach); S3 report has the my_rows contract, the `_context` note and the 9 deviations; APPROVALS S3 line has review notes F1 to F4. Models: schema/fixtures/packages/co.throughline.permits@1.0.0.yaml (14 forms), tl_mod_permits/{kinds.py,form_source.py,handlers/permit.py}, tl_mod_forms/{bound.py,my_forms.py,routes.py,cli.py,distribution_views.py}, tl-web pages/{forms.py,forms_define.py,forms_my.py} (forms_my is a stub until T2a), tl_core/channels/{formplan,inbound/receive.py,notify/templates.py}, tl_mod_channel/{names.py,handlers/purge.py}, tl_testkit/channels/{inbox.py,formplan_world.py}, reads.py MIRRORS (68 until T2a), tl_core/files/{uploads.py,photo_attach.py}, tl_core/channels/{grammar.py,reserved.py,act.py,stopwork/,inbound/}, dev/demos/p2_siteforms_c0{1,2,3,4,5,8,9}_*.py (green but c05 never run live: T0d), docs/tickets/P2-RT1/STATE.md D33. Design: docs/build-spec/module-designs/site-forms.md 2 to 6.
## TRAPS
Provided tests: none committed (each spec names its cases). A gate over tests/tools or demo seeds costs about 45 min: name explicit files, run pin files alone first. A demo run generates the seed: 3 to 4 minutes per backend. The first merge after any change stales ok-keys. Allow-lists, event-schemas.json, openapi baseline and compat-update are owner-held; valid_time_baseline.toml never grows (tag a slot `tl:valid_time`). Haiku tickets never write auth, migration, schema or security code. T0 SECTIONS omits models on purpose (D9). L-P2-FIELD-4: a gate may queue behind the whole-suite gate, run named paths with -n 4 and say so. `just check` is red ONLY at `tl_schema.compat --check` until the owner runs `just compat-update`: every ticket says so. `check-pins.sh` reads added `len(<registry word>) == NN` lines: assert on names (the mirror count `len(MIRRORS) == 68` does not match its words; T2a raises it). A wide `just gen` rewrites gen_pin_manifest: run it before `just check`. A new module event needs a `tl:valid_time` slot. P2-FIELD's World reads P2_FIELD_WORKDIR and P2_FIELD_PASSWORD (T0c exports them). Forms cannot import permits, assign or route (D16). A new entry point in a package pyproject needs `uv sync` before tests see it (S8). `tl form publish` ignores unknown keys silently (fixed for two in T3). The define page and the fill page are plain forms or SurveyJS glue: no inline script, no `on*`, no `style=` (CSP; tests assert it). `session.prune` deletes any expired `ch_session` row on every receive: nothing operational may live there past a plan's life; a new operational table also needs `tl_mod_channel/names.py` OPERATIONAL_TABLES and its column list in `tl-modules/channel/tests/test_tables.py`; the `act_as_person` walk flags a docstring that names it. A driver's legs and imports are pinned by text tests in permits/tests/test_permit_driver.py and forms/tests/test_template_format3.py (S9). `sleep` calls in one tool block run at once. In a dev ledger `tl form for` reads as the file's owner, not `--actor` (T3 checks `my` first). `receive` posts any free or key text as a thread comment: only S6's routing stops that for a live fill (until then nothing wires `form_verb`, so nothing is live).
## METRICS r5 wall -, owner-wait G1 G2 G2b G3 G3c G4a pending (6 gates), AUTO/OWNER 0/G1 6 items, blocks 0, hidden-SQL headroom 1579 bytes (cap 20000; S6, S7, S8, S9 must not move it), pieces 9 (D29) plus S7 may split to S7b (D35)
