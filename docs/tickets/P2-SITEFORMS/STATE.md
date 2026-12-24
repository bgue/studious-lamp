# P2-SITEFORMS STATE  r=8 base=3d0c91ea2 C=C4 ck=1 gate=n/a wt=/home/user/wt/sf-r8
r8 (2026-12-23): planning only, S15 and S14a to S14d specs written, DEFERRED rows for the LO UTC uses; board matches git log (S13 9dc0549ef). `tl_schema.compat --check` stays red until the owner runs `just compat-update` (Q5). Owner gates are all pending. Increment report: docs/reports/P2-SITEFORMS.md. Plan: README.md.
## BOARD   <id> <t|p> <state> <l|f> <sha|-> <note>   (unit in README in brackets)
S1 p mrg f 8a5592898 [U1] format 3, numbering code, message check, package forms; G1 pending
T0 t mrg l e11363c16 demo script, world, text test
T0b t mrg l 33aca3c31 seed section siteforms
S2 p mrg f 11c6c91e5 [U2a] permit kinds as pack data; G2 pending with Trp
S4 p mrg f a42593767 [U3] distribution, numbering, lookup, depth, my forms; G3 pending
Trp t mrg f 23e95d4aa [T-rp] permit_type to permit_kind; rides G2
T0c t mrg l 39ef054aa demo env and publisher
S3 p mrg f ac06aa96c [U2b] SignOnPermit, stage forms, my_rows; G2b pending
S9 p mrg f c6cce8f09 [T2b escalated] fill page: stage forms, subject, signature (Sec-18); G3c pending
S5 p mrg f a67ad7030 [U4a] keyed confirm, verbs; fx 14665f8af; G4a pending, human reviewer
T1 t mrg f 38198f750 /web/forms/define (JSON only)
Tmyc t mrg f d880c0491 [T-myc] source rows in my forms
T0d t mrg l f9ba13927 P2-FORMS demo driver; c05 run live on SQLite
S8 p mrg f 58708a649 route form source (leg b); G3b pending
T2a t mrg f 11a66937a /web/forms/my
S6 p mrg f 7e5dae36e [U4b1] fill by message; G4b pending
T3 t mrg f b8c6655c8 tl form my|distribute|distributions, tl permit kinds
S7 p mrg f 4efdfbb7d [U4b2 part 1] review and send; G4b pending
BASEFIX t mrg l a91e13246 13 base-red tests
S7b p mrg f a65bf6fd5 [U4b2 part 2] link, due notice; form.capped not built; G4b pending
WHOLEFIX p mrg f a3b9ee8a4 six whole-suite reds
S11 p mrg f ce03de8b5 stage form is not a general form, K007 (W-F5, F6)
S10 p mrg f d9508e661 stop wins over a form (W-F1 to F4, F7 to F9)
T2b t esc f - done inside S9 (D21)
T7 t mrg l 1524f6a7f docs; p2/sf-t7-docs; root AGENTS.md row is OWNER (G5), text in the report
S12 p mrg f 13f10e3df project time zone (Q17), on p2/kit; setting and expiry rule: owner review pending
S13 p mrg f 9dc0549ef permit window, readiness moment, pack kinds compare, early issue refused
S15 p mrg f 09577bb03 pack `forms` compare as binding (Q24)
S14a p mrg f 3d012f503 correspondence dates and clocks, site day (HI)
S14b p mrg f 8ef6529dc document control dates, site day (MD)
S14c p mrg f bd3363154 lapsed permit says request a new one (HI)
S14d p mrg f 7225d6a2b scaffold due, my work, `t` shortcut (HI)
S16 p mrg f b601b62e1 saved readiness does not outlive its day (HI, older gap)
S14e p mrg f 1e2dbca35 last places with the wrong day; form runner red on the hosted run
Ids: S<n> and T<nn> in file names are the board ids. Specs in docs/tickets/P2-SITEFORMS/.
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
D36 2026-12-21 (r5) T2a keeps the cheapest tier with 7 files (three are one-line pin edits; the demo leg may be cut to a DEFERRED line); a bare `FILL` lists like `FORMS` in S6 and starts the form of the last due notice in S7
D37 2026-12-23 (r7) S13: a window date names the shifts starting that site day; a one-day window is one shift (no revalidate); readiness judges at now, or at the first shift start of a later plan day; kinds compare reuses p2/register `_keyed_section` byte for byte. No schema change (spec)
D38 2026-12-23 (S13 review) before merge: IssuePermit is refused before the first shift of `needed_from` starts (a next-shift permit issued ahead was live in a shift nobody asked for, then could not be extended); a Requested permit past its window counts as Lapsed in readiness; the card and terminal say `request a new one` for a one-day permit. Q26 default changed, owner may reverse
D39 2026-12-23 (r8) S14 is four pieces with disjoint files, no Haiku ticket (each needs a clock and zone world, none has a provided test); LO uses are DEFERRED rows committed here so no piece edits that file; every stored date is written by a handler, no projector reads a setting; rate limits stay UTC
## SEC   (Sec-1, 8 to 12 at C2; the rest at DONE; Sec-18 new, S9, G3c)
F1 MD fixed@14665f8af S5 review: try charged before the code check (the old order let a burst of guesses pass the cap)
F2 MD fixed@14665f8af S5 review: day count was read-then-write (lost increments, index collision); now one atomic statement
F3 MD fixed@14665f8af S5 review: a press on another sender's review counted on the OWNER's day; now the presser's own day only
F4 LO fixed@14665f8af S5 review: reply oracle for a foreign press; now one `form.expired` line for dead, void, used, unknown and foreign
F5 LO closed@7e5dae36e (S6 security review) S5 note: a typed code outside `YES <code>` posted to the thread while a plan is live; S6 routing (D31)
F6 LO closed@7e5dae36e S5 note: FILL and form_verb not lock-gated in S5; S6 lock gate (D32)
F7 LO open S5 note: the `act_as_person` walk allows the whole channels package; DOORS covers three functions; S6 adds a formfill source walk
Wave security review 2026-12-22 (`a6338b26d..1fa3b8398`, all Sec rows): W-F1 HI, W-F2 to W-F6 MD, W-F7 to W-F9 LO. Rows Sec-2, 5, 6, 7, 8, 10, 11, 12, 14 to 17 pass.
W-F1 HI fixed@5da76b070 S10 a form answer replaces a waiting stop-work plan: `Y` then stops nothing
S10 review HI: `FILL` while a stop waits leads the person to `NO`, which cancels the stop; ruling: an allow list decides what passes while a stop-work waits (confirm, bare yes, decline, halt, help, opt-out words), every other kind asks the stop question again
W-F2 F3 F4 MD fixed@5da76b070 S10 late answer posted to a thread after the purge; `FILL <number>` opens another project's form; the project cap picks a project unasked
W-F5 F6 MD fixed@daba87a2d S11 a stage form sent as a general form; stage answers skip lookup and signature checks
W-F7 F8 F9 LO fixed@5da76b070 S10 disabled account; digest outlives the answers; lists cut silently
## OPEN (all owner items are pending)
Q21 a permit asked for one day or shift is never revalidated; the next shift asks again (also a typed `--from D --until D`). Default: yes. needs owner raised r7
Q22 dates cannot name a shift: a day-shift request issued after that shift ended runs in the later shift of the same date. Exact fix: optional UTC `needed_until_at` (end of the last shift asked) on `Permit.Requested`, `RequestPermit` and a `permits.Permit` column. Default: not added. needs owner raised r7
Q23 the last night shift of a window now runs to its end next morning, not to midnight. Default: yes. needs owner raised r7
Q24 (built: S15) classify compares no pack `forms`: a new version that drops a precaution question is still auto-adopted. Default: compare forms as binding, a new piece before a site uses permits. needs owner raised r7
Q25 stored readiness is as of its last evaluation and no scheduler runs the lapse job: a work package can show a permit live until the next event. Default: accept until the scheduler (permit screens judge live). needs owner raised r7
Q26 issue does not check `needed_from`: a next-shift permit can be issued into the current shift. Default (changed by D38): refused until that shift starts. needs owner raised r7
Q27 S15 compares every pack form, not only those a kind names; `version` and `title` are free. Default: yes. needs owner raised r8
Q28 'my work today' is the site calendar day, not the shift that began yesterday (at 02:00 it shows the new date). Default: yes. needs owner raised r8
Q29 a lapsed permit that cannot be revalidated may still offer the Revalidate action (refused when tried); only the text changes. Default: yes. needs owner raised r8
Q30 evidence `as_of` a day means the site day (cut-off at site midnight). Default: yes. needs owner raised r8
Q15 with `channel.reply_max_hours` under 24 (default 24) a key typed after a stop-work expired can end its marker early, so a later `Y` is read as with no stop; lock the floor at 24 or add a `ch_session` column. needs owner before the setting is lowered
Q14 an opt-out word while a stop-work waits sends two messages; carriers may allow one. `STOP work now` opts out and stops no work (2026-12-19 ruling). needs owner (SMS provider)
Q12 N1: request and hand-back pass without the form a kind names. Default: unchanged. needs owner
Q13 N3: END, CANCEL, QUIT, LEAVE or ARRET first in an answer opts out; the prompt names only STOP. Default: unchanged. needs owner (SMS provider)
Q17 built with defaults (S12); the owner may change them. needs owner
Q3 G1 owner items; Q5 `just compat-update` and the G2, G2b, G3c, G4a lines (p2/siteforms is not pushed until then). needs owner raised r1, r2
G4b items: S6, S7, S7b reports (essential line ids, prompt class, `form.expired` wording, `ch_form_fill` and `ch_form_link`, `form.capped`, the dead `{link}` of the due notice, pack `message` lists)
Q4 demo clause 3 `role:foreman` names no module role; default account entries. Q8 permits pack bootstrap only if asked. Q9 "type" wording in the TUI register. Q10 define page JSON only. needs owner (low)
Q11 a controller cannot reach the hand-back form from my forms; a named holder who did not request sees a row the command refuses. needs owner (low) `is_party` takes the requester or a controller, while its text says "the permit holder or a controller". An access rule, so unchanged; proposed: the holder may hand back (asked 2026-12-23).
Q18 (was Q13) `photo` answers take any 26-character id. Q19 (was Q15) hand-back is not pinned with `expected_version`. needs owner (low)
Q20 (was Q14) Tmyc review notes (DEFERRED). needs orch (low)
Q31 Readiness uses the later of the UTC and the site day: in Toronto from 19:00 (20:00 in summer) a scaffold due today already blocks sign-off. The site day alone is sound too (S16 review), if job, gate and follower change together. Default: stays, the safe side. needs owner raised S16
Closed: Q1 (integration line present), Q2, Q6, Q7, old Q12 (sources walk: green in S8), Q16 (DEFERRED row added by T7).
## NEXT
1. Dispatch S15, S14a, S14c, S14d (disjoint files; 3 slots, so S14d and then S14b as slots free).
2. Each from p2/sf-r8-plan (specs and DEFERRED rows) once merged into p2/kit; merge order free.
3. S15: `git merge-tree` with p2/register before merge.
4. Put Q21 to Q30 to the owner with the pending batch: G1 to G5 (G4a needs a named human reviewer), `just compat-update`, the ADR amendment lines and the AGENTS.md row (report), Q12 to Q15, Q17.
5. Later, rows in DEFERRED: S7c, `form.capped`, scheduler, inbound route (G8).
## REFS
Reports: docs/reports/P2-SITEFORMS/ and docs/reports/P2-SITEFORMS.md. Docs: packages/tl-modules/{forms,permits,channel}/README.md and AGENTS.md, docs/runbooks/{forms,field-channel-prelive,new-module}.md. Design: docs/build-spec/module-designs/site-forms.md; ADR-0080, ADR-0081. Code: tl_mod_forms/{my_forms,due_notice,message_catalog,bound,signature_claim}.py, tl_mod_permits/{kinds,form_source}.py, tl_core/{forms/registry.py,channels/{formfill,formplan,inbound/receive.py}}.
## TRAPS
Provided tests: none committed (each spec names its cases). A gate over tests/tools or demo seeds costs about 45 min: name explicit files, run pin files alone first. A demo run generates the seed: 3 to 4 minutes per backend. Allow-lists, event-schemas.json, openapi baseline and compat-update are owner-held; valid_time_baseline.toml never grows (tag a slot `tl:valid_time`). Cheapest-tier tickets never write auth, migration, schema or security code. L-P2-FIELD-4: a gate may queue behind the whole-suite gate, run named paths with -n 4 and say so. `check-pins.sh` reads added `len(<registry word>) == NN` lines: assert on names. A wide `just gen` rewrites gen_pin_manifest: run it before `just check`. A new module event needs a `tl:valid_time` slot. Forms cannot import permits, assign or route (D16). A new entry point needs `uv sync --all-packages`. The define and fill pages: no inline script, no `on*`, no `style=`. `session.prune` deletes expired `ch_session` rows on every receive; a new operational table needs `tl_mod_channel/names.py` OPERATIONAL_TABLES and `tests/test_tables.py`; the `act_as_person` walk flags a docstring that names it. Driver legs and imports are pinned by text tests in permits and forms tests. `tl form for` in a dev ledger reads as the file's owner, not `--actor`. A demo leg that submits a form settles every distribution of its code in the period. The demo takes the day from the clock in UTC: clause 3 failed at 01:45 UTC until 0840b98cb.
## METRICS r6 wall -, owner-wait 9 gates (G1 G2 G2b G3 G3b G3c G4a G4b G5), pieces 12 (S1 to S9, S7b, S10, S11), hidden-SQL headroom 1579 bytes (cap 20000)
