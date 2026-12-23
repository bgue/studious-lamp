# Increment plan — P2-SITEFORMS Site forms: define on one side, publish to the field (web on a phone and by message)

Status: units merged on `p2/siteforms`, owner gates pending (report `docs/reports/P2-SITEFORMS.md`, board `STATE.md`). The plan below
is as written on 2026-12-19; where it differs from the code, the report and the package READMEs hold.
Purpose: the units, order, gates and security rows that build the owner request of 2026-12-19 ("a generic forms
module for permits and other site forms - define on one side, publish (including mobile / message completion) on the
other"), the way of `docs/build-spec/process-v3.md` (demo first, units not tickets, stack do not wait).
Contract: ADR-0080 and ADR-0081 (both proposed). Design: `docs/build-spec/module-designs/site-forms.md`.
Integration branch `p2/siteforms`, cut from trunk once P2-RT1 is on it; unit branches `p2/siteforms-<unit>`,
worktrees `/home/user/wt/sf-<unit>`. Planning branch `p2/des-forms`.

## Objective
On the P200 demo project a form author defines a site form (sections, conditions, a lookup to a scaffold, a numbering
code) and a safety lead publishes a new permit kind as pack data with no code change; a controller distributes the
daily pre-start to the foremen each shift; a foreman fills it on a phone browser; a worker requests a hot-work permit
by text, a crew member signs on to it by chat, the holder hands it back by text, while the approver and the authority
act signed in on the web; every message write is confirmed first, `STOP` and `HALT` always win, and a record the
person cannot read answers exactly as a missing one.

## Preconditions
| # | Precondition | Owner | Needed by |
|---|---|---|---|
| P1 | P2-RT1 on trunk (`form_code`, Route evidence by code) | orchestrator | cut |
| P2 | From P2-FIELD, merged to its integration branch and stacked under `p2/siteforms`: S1 (types, reserved set), S2a (module `channel`, registry rows), S2b (binding), S3 (notifier, sources table, caps), S4 (`receive()`, session, thread post), S6a (`act_as_person`), S6b (`HALT` plan and `Y`), T3 and T4 (fakes), T9 (grammar parse) | orchestrator | U4a, U4b1, U4b2 |
| P3 | ADR-0080 and ADR-0081 accepted; OQ1 to OQ8 answered or defaulted | owner | G0 |
| P4 | `integration p2/siteforms` in `dev/integration-branches.txt` | owner (gates-and-rules) | cut |
If any P2 item is not merged when its unit is due, the clauses that need it stay red with a DEFERRED row ("P2-SITEFORMS
message clauses wait for P2-FIELD <item>"): S3 and T3/T4 gate clauses 3 (message leg), 5, 6, 7, 10; S6b gates clause 7
(`HALT` leg); T9 and S4 gate 5 to 8 (message legs). The web legs of every clause do not wait.

## Demo (`dev/demos/P2-SITEFORMS.sh`, drivers `dev/demos/p2_siteforms_demo*.py`; SQLite then Postgres; message clauses on the fake SMS and the fake chat; injected clock)
Written first (T0: script, world and a stub with every clause red at C1). Each piece writes the driver clauses it turns
green (no tail driver tickets, F7). People: author `jdoe`, controller `lhartmann` (holds `forms.template.publish`,
`forms.distribute`), foremen `rgarcia` (SMS) and `cbrooks` (web), worker `pnair` (chat), approver `lchen`, permit
authority `mokafor`.
1. **Define.** `jdoe` pastes `daily-prestart` (format 3: a section, a condition, a `time`, a `record` lookup to a
   scaffold, `numbering_code` PSC, channels web and message) on `/web/forms/define`: problems are listed by field id,
   then none; `lhartmann` publishes it (r3: the administrator `mokafor` publishes, a company template needs a company grant and `forms` has no company roles; STATE D15, Q7). A code `PTW` is refused at publish naming the clash; a choice label `Stop work`
   on a message template is refused naming the field. (U1, T1)
2. **A permit kind is data.** The project adopts `co.throughline.permits@1.0.0`: `GET /permits/kinds` lists six kinds
   (`loto` among them) and their stage forms are read-only (an edit is refused with one fixed text). Package
   `co.acme.permits@1.1.0` adds `roof_access` with its forms; after adoption a roof-access permit is requested and
   issued with no code change; a pack naming an unknown flag is refused. (U2a)
3. **Distribute and fill on a phone.** `lhartmann` distributes `daily-prestart` to `role:foreman`, `each_shift`, due
   06:30, on web and message. `cbrooks` sees it on `/web/forms/my` and `tl form my`, fills it and gets `P200-PSC-0001`;
   `pnair` (not a foreman) does not see it; the next shift lists it again; at 06:30 `rgarcia` gets the one fixed
   "form due" text. (U3, T2a, T3; message leg U4b2)
4. **Lookup.** A scaffold key on a restricted IWP and a key that does not exist are refused with the same text; a
   readable scaffold is accepted and shown by key; after that scaffold is re-classed, the answer shows `not available`
   for a reader who cannot read it. (U3)
5. **A permit by text, end to end.** `rgarcia` texts `FILL ptw-hot-work-request`; six questions come one per message
   (IWP key, area, work, window `1`, fire watch name, combustibles within 10 m); the review line and `YES <code>`
   request `P200-PTW-0007` as `user:rgarcia`, source `channel:<binding>`, with one system line in the permit thread.
   `lchen` approves on the web from the permit list (no notice, F2); a passing gas test is recorded; `mokafor` issues
   on the web with the kind's checks. `pnair` is told the key on site and texts `FILL ptw-sign-on P200-PTW-0007` in
   chat, presses Yes three times and "Send": `Permit.SignedOn` (no sign-on notice, F3). At the shift end `rgarcia`
   texts `FILL ptw-hand-back P200-PTW-0007`, a note, `YES <code>`: Handed back; `mokafor` closes on the web. No channel
   event holds an answer. (web legs U2b; message legs U4b2)
6. **Confirm guards.** Three wrong codes void a fill; a bare `Y` confirms no form; a redelivered `YES` writes nothing
   more; a `YES` after 30 idle minutes gets the refusal line; a permit suspended between review and `YES` answers
   `that changed`; `FILL` on an issue or revalidation form answers with the web link and runs nothing. (U4a, U4b2)
7. **STOP and HALT win.** Answering a text question with `stop valve swap` gives the single opt-out confirmation,
   which says the form was not sent and its answers are deleted; the fill row is gone. After `START`, `HALT crane zone
   B` in the middle of a fill gets the stop-work echo and `Y`, and the fill then carries on from the same question.
   (U4b1)
8. **Hidden equals missing.** `FILL ptw-sign-on P200-PTW-0099` (a permit on a restricted IWP) and `FILL ptw-sign-on
   P200-PTW-9999` (none) get the same line with the same length; no fill row and no event follow; `FORMS`,
   `/forms/my` and `/web/forms/for/<key>` omit or 404 it with the same bytes as a missing key; counts are equal. These
   legs are demo assertions and run on the SQLite fakes now (F15); the five-reader walk rows are written with U2b, U3
   and U4b2 and run at the pre-live checklist. (U3 web legs, U4b2 message legs)
9. **Web-only forms.** `job-hazard-assessment` with a required signature answers a text `FILL` with the web link; on
   the phone page the signature is drawn, uploaded and submitted; a template with `answer_class: restricted` cannot
   list `message` (publish refused). (U1 publish leg, T2b page leg, U4b1 link leg)
10. **Cost.** With the volume cap lowered, a fill in progress at the hard stop gets one line with the web link and
    nothing more; every prompt and reply is metered. (U4b2)

## Units (process-v3 rule 2; `p` builder piece, `t` cheapest-tier ticket per `docs/build-spec/01-tiers.md` section 6)
| Unit | Item | Tier | What | Clauses | Review | Gate |
|---|---|---|---|---|---|---|
| U0 demo stub | T0 | t | `dev/demos/P2-SITEFORMS.sh`, driver world and stub with clauses 1 to 10 red, seed section skeleton | none (red) | lite | none |
| U1 format 3 and package forms | U1 | p | `tl_core/forms/types.py`, `rules.py` (kinds `record`, `signature`, `time`; `LOOKUP_TYPES`; `message_problems` with the reserved-word and text-question rules of design 5.2; type-code refusal); `forms.Template` columns; package section `forms` with publish checks and the loader; refusals on package templates; the four fixture templates moved into `co.throughline.site-forms@1.0.0` | 1, 9 (publish) | full | G1 |
| U2 permit kinds | U2a | p | ADR-0081 rewrite in `permits` and schema: `permit_kind` and pin, `permits.kinds` section and checks, pack `co.throughline.permits@1.0.0` (six kinds, stage forms), issue form source re-pinned, `GET /permits/kinds`; enum, `types.yaml`, `types_table.py` removed; permit tests and seed re-pointed | 2 | full | G2 |
| | T-rp | t | re-point of the other `permit_type` uses (TUI texts, API client, testkit, catalog samples) to `permit_kind`; stacked on U2a and merged with it at G2 (the tree is not green between them) | 2 | lite | G2 (with U2a) |
| | U2b | p | `SignOnPermit`, `Permit.SignedOn`, request and hand-back answers, stage form sources, the raise binding for `RequestPermit` in `tl_mod_forms/bound.py`; walk rows for the permit stages (written) | 5 (web legs) | full | G2b |
| U3 distribution, numbering, my forms | U3 | p | `forms.Distribution`, `DistributeForm`, `WithdrawDistribution`; numbering rows (`{form}`, `FDS`) and `SubmitForm` passing the code; lookup check as the lowest reader and display; subject depth check and its no-flow-breaks test (F14); `my_forms` legs (a) distributions, (b) step evidence, (d) drafts; `GET /forms/my`, `/forms/distributions`; web stubs and `walk.py` blocks for T1, T2a (RT-1 D33) | 3, 4, 8 (web) | full | G3 |
| | T-myc | t | `my_forms` leg (c) permit stages (sign-on, hand-back) over U2b's sources, and its rows in the read route | 3, 5 | full | none |
| U4 message fill | U4a | p | keyed confirm over a form plan and the chat press (ADR-0037 d5, d14); `MESSAGE_FILL_COMMANDS`; the new verbs added to the S1 reserved-set test and the T9 grammar parse (owner of both files for this increment) | 6 | full, named human reviewer | G4a |
| | U4b1 | p | `ch_form_fill` (channel schema table and registry rows, added after S2a), verbs `FORMS FILL BACK SKIP SAVE NO`, runner driving, purge, opt-out and `HALT` interplay with the fill variant of the opt-out line, the web-link answer for web-only templates; needs U1 and U4a only | 7, 9 (link leg) | full | G4b |
| | U4b2 | p | bindings and the forms seam from a fill (`bound.record`, the raise binding, `SubmitForm`), review line and one-use link, run through `act_as_person`, thread system line, the "form due" notice source row and its due-time job (injected clock), metering and the hard-stop line, settings `forms.message.*`; walk rows (written) | 3 (message), 5, 6, 8 (message), 10 | full | G4b |
| U5 surfaces | T1 | t | `/web/forms/define` (GET, POST over the template commands) | 1 | full | none |
| | T2a | t | `/web/forms/my` page | 3 | full | none |
| | T2b | t | the signature canvas script (first-party, self only) and its upload on the fill page | 9 | full | none |
| | T3 | t | `tl form my`, `tl form distribute`, `tl form distributions`, `tl permit kinds` | 3 | full | none |
| U6 docs | T7 | t | forms and permits READMEs and AGENTS, runbook `forms.md`, field pre-live rows, DEFERRED rows, the `AGENTS.md` "Where things go" row (gates-and-rules: OWNER, named in G5) | none | lite | G5 |
Items: 7 pieces (U1, U2a, U2b, U3, U4a, U4b1, U4b2) and 8 tickets (T0, T-rp, T-myc, T1, T2a, T2b, T3, T7). Seven pieces
is over the rule-2 target of five: waived, because the plan check asked for the U2 and U4b splits (F4, F9) and each half
has its own gate. No piece is built by the supervisor. ADR amendment lines (ADR-0031 d3, ADR-0037 d2 and d5, ADR-0038 d1)
are written by the orchestrator in the G0 acceptance commit, not by a unit (F18).
Points: U1 3, U2a 3, U2b 2, U3 3, U4a 2, U4b1 2, U4b2 2.5 = 17.5; tickets about 6; about 24 planned, 30 to 36 expected at
the RT-1 overrun. Rounds: about 8 (r1 plan, r2 W1, r3 W2, r4 W3, r5 W4, r6 W5, r7 W6, r8 DONE).

Tier notes (section 6 checklist): T1, T2a, T2b, T3 each pass items 1 to 7 once their stubs and reads exist (one page or
one script or four read and write verbs over existing commands, under 400 lines). `tl report form-distributions` and a
CLI copy of a package form are cut (F11): a company copy is made by pasting the package YAML into the definition page.
T-rp is mechanical (a rename over named files). U2a and U2b fail item 6 (schema, safety); U4a, U4b1 and U4b2 are
security code (`act_as_person`, confirm codes, a new operational table): pieces.

## Waves (P2-FIELD has priority on the shared slots: while its W3 and W4 run, this plan uses slot A only and slot B waits; otherwise 2 of the 3 global heavy slots; 1 of the 2 heavy test runs)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | U1 format 3 and package forms | T0 demo stub | G0 answered |
| W2 | U2a permit rewrite with T-rp stacked (stacks on U1) | U3 distribution (stacks on U1) | U1 branch exists |
| W3 | U2b sign-on and raise binding (stacks on U2a) | U4a confirm (stacks on the P2-FIELD head), then T1, T3 | U2a branch exists; P2 holds for U4a |
| W4 | U4b1 fill state (stacks on U1 and U4a) | T-myc, T2a, T2b | U4a branch exists; U2b merged for T-myc |
| C2 | the whole suite on the integration head, started detached (`just gate-bg`), not waited on; W5 starts on the U4b1 head beside it | | U1, U2a, U2b, U3, U4a merged |
| W5 | U4b2 bindings, review, notices (stacks on U4b1, U2b, U3); its gate runs on touched directories (`just gate-changed`, `just pins`) | T7 docs | U4b1 branch exists |
| W6 | DONE: `just check`, `gate-changed`, `just pins`, the demo on both backends, the whole suite once more, the DONE security review | | all merged |
Merge order: U1, U2a with T-rp, U2b, U3 (rebases on U2a and U2b; off the critical path), U4a, U4b1, U4b2, then
tickets in wave order (F6). File owners: U2b owns `tl_mod_forms/bound.py`; U3 owns `handlers/submission.py`,
`views.py` and `routes.py`; U4a owns the reserved-set test and the T9 grammar file; U4b1 owns `ch_form_fill`. The
builder of the rebasing unit resolves conflicts. The orchestrator regenerates count pins after each merge (`just pins`,
printed delta).
Critical path: P2-FIELD items of P2 merged; U1; U2a; U2b; U4b2 (clause 5); the DONE security review.
Checkpoints: C1 U1 merged and T0 red; C2 U1, U2a, U2b, U3, U4a merged (commands and registrations; whole suite detached);
C3 every item merged; C4 DONE.

## Security rows (two reviews, rows only, first-parent: at C2 over `<p2/siteforms base>..<C2 head>` for Sec-1, 8 to 12; at DONE over the whole range for the rest; walks written per unit, runs at the pre-live checklist)
| Row | Threat | Control and where | Test (unit) |
|---|---|---|---|
| Sec-1 | A lookup leaks a hidden record | id only; checked as submitter and as the lowest reader; unknown-key text; display re-check | U3 |
| Sec-2 | A forged sender confirms a fill | keyed code with nonce, 3 attempts, 10 per day, constant time; press only from the bound user id on the recorded echo | U4a |
| Sec-3 | A bare `Y` confirms a form | `Y` binds only the one HALT plan; a form plan refuses it | U4a |
| Sec-4 | Answers reach the ledger, a log or a channel event before the confirm | answers only in `ch_form_fill`; payload and log scan; purge on idle, discard, opt-out, confirm | U4b1 |
| Sec-5 | An opt-out word inside a fill is read as an answer | core handles reserved words before the fill; discard and purge; choice labels and hints that start with a reserved word refused at publish | U1, U4b1 |
| Sec-6 | A sign-off by message | `MESSAGE_FILL_COMMANDS` closed; every controller command refused; issue and revalidate forms answer with a link | U4a, U4b2 |
| Sec-7 | A prompt carries record or project text | prompt class: question text of a message-checked Published template only; 160 characters; template set reviewed at G4b | U1, U4b1 |
| Sec-8 | A pack weakens a permit guard | closed flags; publish checks; issue guards in code; the shipped pack reviewed at G2; per-kind tests | U2a |
| Sec-9 | A hidden permit or record reached by `FILL` or my forms | the record's own hidden check before any answer; one unknown-key line; filter before limit and count | U2b, U3, U4b2, T-myc |
| Sec-10 | A form key collides with another record's key | numbering codes equal to any `type_code` refused | U3 |
| Sec-11 | A subject chain deeper than two hops stops the hidden check early | depth check at draft and submit; no-flow-breaks test; no `SUBJECT_LINKS` change | U3 |
| Sec-12 | A company edits a package form | template commands refuse package templates | U1 |
| Sec-13 | A fill runs for an ended, `notices_only`, opted-out or disabled binding, or an agent account | `act_as_person` refusals reused, tested from the fill path | U4b2 |
| Sec-14 | Message cost runaway | `max_fields`, metering, hard stop with a link | U4b2 |
| Sec-15 | A distribution heading leaks record text | no record on a distribution; heading is controller text (runbook); walk row | U3 |
| Sec-16 | The review line or its link shows answers to the wrong person | echo only to the bound sender of the fill, `internal` templates, within `review_segments`; the link has 80 random bits, lives 10 minutes, is used once, stores only its hash, opens only for the binding's own signed-in account (ADR-0037 d8); checked against ADR-0038 d1 at G4b | U4b2 |
| Sec-17 | A redelivered or repeated `YES` writes twice | `int_replay` dedupe of the inbound message; the fill row is consumed in the confirm unit of work; a second `YES` gets the expired line and writes nothing | U4a, U4b2 |
| Sec-18 | A signature answer names a file the submitter may not name | only `SubmitForm` claims the submitter's own held PNG into a file of the submission; added 2026-12-21 (STATE D21), gate G3c | S9 |

## Human gates (approver: the owner; one APPROVALS line each naming the commit range; the orchestrator never approves them)
| Gate | Item | What the owner approves | APPROVALS id |
|---|---|---|---|
| G0 | plan, ADRs, branch | ADR-0080, ADR-0081, OQ1 to OQ8, the integration branch line | P2-SITEFORMS-G0 |
| G1 | U1 | frozen forms contract change (format 3), schema `forms.Template` columns, the package `forms` section | P2-SITEFORMS-U1 |
| G2 | U2a with T-rp | permits schema rewrite (safety and contractual workflow), the six shipped kinds and their forms, the compat baseline break | P2-SITEFORMS-U2A |
| G2b | U2b | word `permits.signon`, `SignOnPermit`; permission pins: the module roles snapshot raw files and the `proposable_exclusions.toml` row (OWNER) | P2-SITEFORMS-U2B |
| G3 | U3 | schema `forms.Distribution`, word `forms.distribute`, numbering patterns and the code rule; the depth check as a confidentiality-adjacent diff (OWNER); permission pins: roles snapshot raw files, `proposable_exclusions.toml` rows | P2-SITEFORMS-U3 |
| G4a | U4a | the confirm path for form plans and the reserved-set and grammar additions (security, named human reviewer) | P2-SITEFORMS-U4A |
| G4b | U4b1, U4b2 | `ch_form_fill` (channel schema table and its registry rows), the new verbs, the prompt template class, the fill opt-out line and the "form due" template against ADR-0038 d1, the review echo and link (Sec-16), settings `forms.message.*`, message spend | P2-SITEFORMS-U4B |
| G5 | C2 and DONE | the two security reviews; the DEFERRED rows; the `AGENTS.md` row of T7 (gates-and-rules) | P2-SITEFORMS-SEC |
| G6 | pre-live (not this increment) | walks of this plan run on both databases; real providers | P2-FIELD-PRELIVE (shared) |
Waits: G0 now; G1 after W1; G2 and G3 after W2; G2b and G4a after W3; G4b after W5; G5 at C2 and DONE: about 6
batched questions.

## New access words and delegation classes (for the owner's permission and access review)
| Command or read | Module | Access word (table word) | New word? | Proposable | Delegation mark | By message |
|---|---|---|---|---|---|---|
| `DistributeForm`, `WithdrawDistribution` | forms | `forms.distribute` (controller) | **yes** | no | `excluded:reserved` | never |
| `SignOnPermit` | permits | `permits.signon` (user) | **yes** | no ("person acts directly") | `excluded:reserved` | tier A |
| `RequestPermit` (kind, answers) | permits | `permits.request` (user) | no | yes, `propose_permit` (unchanged) | unchanged | tier A |
| `HandBackPermit` (answers) | permits | `permits.handback` (user) | no | no | unchanged | tier A |
| `SubmitForm`, `SaveFormDraft` | forms | `forms.submit` (user) | no | `SubmitForm` yes, `propose_form_submission` (unchanged) | unchanged | tier A |
| `IssuePermit`, `ApprovePermit`, `ResumePermit`, `ClosePermit`, `RevalidatePermit` | permits | unchanged | no | unchanged | unchanged | never (link to the web) |
| Template commands | forms | `forms.template.edit`, `forms.template.publish` | no | no | unchanged | never |
| Package publish with `forms` or `permits.kinds` | schemareg | the registry's words | no | no | unchanged | never |
| reads: my forms, distributions | forms | `forms.view` (read) | no | n/a | closed to agents (`AGENT_MAY_NOT`) | `FORMS` lists my forms |
| read: `GET /permits/kinds` | permits | `permits.view` (read) | no | n/a | agents allowed (reference data) | n/a |
| settings `forms.message.enabled`, `.max_fields`, `.max_text_fields`, `.idle_minutes`, `.review_segments` | forms | settings admin (existing) | no | n/a | n/a | n/a |

## Pin-list files each unit moves (from `docs/tickets/P2-RT1/STATE.md` TRAPS, L-P2-RT1-2, L-P2-VP2-1; each `ls`-checked on 2026-12-19; name them in the gate line, L-P2-RT1-6)
The orchestrator owns every count pin (agent-command count, access-word count, twin-walk counts, mirror count, module
roles snapshot) and regenerates them after each merge; builders run and name the pins their diff moves. Items marked
OWNER are permission pins approved at the named gate.
| File | Moved by | Note |
|---|---|---|
| `packages/tl-api/tests/test_api_proposals.py` (agent-command count) | none expected (no new proposable) | a change here is a finding |
| `tests/tools/proposable_exclusions.toml` | U2b (`SignOnPermit`), U3 (two distribution commands) | OWNER, G2b and G3 |
| `packages/tl-core/tests/auth/test_access_words.py`, `schema/settings/access-words.yaml` | U2b, U3 | +1 each; OWNER |
| `tests/services/test_modules_offline.py` | U3 | `forms.Distribution` offline `none` |
| module roles snapshot `packages/tl-tui/tests/__snapshots__/test_module_roles_log/*.raw` | U2b, U3 | OWNER, G2b and G3 |
| `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (`MODULE_STREAMS`) | U2a, U2b, U3 | new and changed events |
| `packages/tl-core/src/tl_core/feed/cards.py` `POLICY_EVENT_TYPES` | U2b, U3, U4b2 | rows for any `feed_policy: none` event (L-P2-RT1-3) |
| `packages/tl-schema/tests/test_forms_schema.py` | U1, U3 | no slot named `code` (L-P2-RT1-3) |
| `schema/fixtures/numbering/patterns.yaml` | U3 | `{form}` row, `FDS` |
| `packages/tl-core/tests/test_hidden_sql_size.py` | none | print the spare only; a change is Blocked |
| `tests/confidentiality/test_twin_walk.py` (`_FULL` counts) | U2a, U3, T-myc | new GET routes (editing an existing walk is OWNER) |
| `AGENT_MAY` and `AGENT_MAY_NOT` rows (`packages/tl-api/tests/test_auth_review.py`) | U2a, U3 | every new GET route has a row; OWNER |
| `packages/tl-web/tests/walk.py` `NO_RECORD_TEXT`, `PAGE_MODULES`, `WebReadClient` mirror | U3 (stubs), T1, T2a | stubs committed with U3 so tickets share no file (RT-1 D33); `ruff format` after each merge (L-P2-RT1-4) |
| `packages/tl-mcp/src/tl_mcp/identity.py` `MCP_ACTIONS` | none (no tool) | |
| event-schema baseline (compat check) | U2a | intended break of `Permit.*`; orchestrator item at the tranche release |
| `dev/pins.list`, `tests/pins/manifest.json` | U1 to U4b2 | settings keys (+5), add any of the above not listed |
| `docs/reports/P2-TOOLS/durations-baseline.txt` | none by units | phase exit |

## Learnings to pass to each builder
L-P2-RT1-1 (detached long gates), L-P2-RT1-2 (pin-list paths), L-P2-RT1-3 (`POLICY_EVENT_TYPES`; no forms slot
`code`), L-P2-RT1-4 (`walk.py` markers), L-P2-RT1-5 (punch midnight flake), L-P2-RT1-6 (explicit `ls`-checked test
paths), L-P2-RT1-7 (match forms by `form_code`; a driver reaches state as users do), L-P2-RT1-8 (part cap), L-P2-RT1-9
(no Postgres confidentiality run before pre-live); L-P2-MOD3-4 (a copied text is re-checked per reader: lookups),
L-P2-MOD3-3 (run every demo mode once before review), L-P2-MOD3-7 (docs ticket last), L-P2-VP2-1 (pins in the same
ticket), L-P1-SEC1-1 (doer from the ledger, never the body), L-P1-I7A-15 (every new reader reads as a viewer),
L-P1-I6-6 (an event naming no record makes an unhideable card), L-P1-UX-3 (pass `today`, never read the clock),
L-P1-I1-8 (generic commands). Also P2-RT1 `STATE.md` TRAPS and the P2-FIELD plan's D4 (channel events carry no record id).

## Open owner questions (one batch at G0; the default applies if unanswered)
| # | Question | Recommended default |
|---|---|---|
| OQ1 | Accept ADR-0080 (format 3, package forms, distributions, message completion, the form prompt class)? | Yes |
| OQ2 | Accept ADR-0081 (permit kinds as pack data; enum and `types.yaml` removed; `isolation` renamed `loto`)? | Yes |
| OQ3 | Does a crew sign-on by message count toward any permit guard? | No in v1: recorded and shown only |
| OQ4 | May a holder revalidate a permit by message? | No in v1 (it extends validity) |
| OQ5 | Per-form numbering codes (`P200-PSC-0001`)? | Yes; codes equal to a record type code are refused |
| OQ6 | Who distributes a form? | A controller (`forms.distribute`) |
| OQ7 | Message limits: 15 fields, at most 5 of them text, 160 characters a question, 30 minutes idle, a 2-segment review | As listed |
| OQ8 | May the review line echo the person's own answers by SMS for `internal` templates? | Yes, within 2 segments, to the bound sender only; else a one-use link |

## Risks and escalation triggers
| Risk | Trigger and action |
|---|---|
| P2-FIELD slips | U1 to U3, U2b and the web tickets go ahead; the message clauses wait as in Preconditions, with DEFERRED rows |
| U2a is wide (72 files, 136 `permit_type` uses) | T-rp takes the mechanical re-point; split trigger over 1,500 lines or two failed gates: the pack fixture moves to its own ticket |
| A worker opts out by answering "stop ..." | owner rule stands; publish refuses labels and hints that start with a reserved word; the help line on every text question; the opt-out line says the form was not sent |
| The depth check refuses an existing flow | the no-flow-breaks test (U3) lists every form source and seed subject type; a red is Blocked, orchestrator decides |
| Any unit wants a `SUBJECT_LINKS`, `ALSO_SUBJECT_LINKS` or `OWN_CLASS_TYPES` change | Blocked; orchestrator decides (ADR-0041 headroom) |
| The raise binding needs a change to `tl_core/forms/types.py` (frozen) | Blocked; the binding lives in `tl_mod_forms/bound.py` |
| The pack loader needs a registry change beyond a section hook | Blocked; coordinate with P2-REGISTER (which also adds pack sections) |
| A lookup type outside `LOOKUP_TYPES` is wanted | new ADR, not a unit change |

## What not to build
A drag-and-drop designer or any commercial SurveyJS part; expressions, computed fields or repeating groups; a permit
state, guard or stage in pack data; a Route on a permit's lifecycle; sign-offs, approvals, issue, resume, close or
revalidation by message; notices to approvers or to a permit's crew (no crew list exists); the free-text interpreter or
`propose_command`; photos or signatures over message (media quarantine waits for field F2); a web outbox or service
worker (P2-FORMS-SF); distributions that name a record, or to parties and guests; agent tools that fill, distribute or
read my forms; fills in rooms; `tl report form-distributions` and a CLI package copy; any new subject row.

## Plan check
4 PLANCHK docs/tickets/P2-SITEFORMS/README.md
| F1 HI P2/preconditions: clauses 3,5,7,10 also need S3 notifier, S6b HALT plan, fakes T3/T4, T9 grammar; add to P2 or keep those clauses red with DEFERRED rows.
| F2 HI Notices: distribution-due (time-based), "needs your sign-on" and approver notice have no source row, trigger or owner (S3 `sources.py` is closed, punch only); U4b owns rows plus a due-time job.
| F3 HI Sign-on: Permit has no crew list, so nothing says why `pnair` is notified; add crew accounts to the request form or drop the notice.
| F4 HI U2 is 72 files, 136 `permit_type` uses (tui, api client, testkit, seed, catalog), 4 points: pre-split U2a rewrite+pack+kinds+GET; U2b SignOn+raise binding+answers; re-point of tui/client as t.
| F5 MD Seam: U3 `my_forms` leg (c) needs U2's sign-on/hand-back sources but runs parallel; ship legs a,b,d in U3, leg c and the read routes as a `t` ticket after U2.
| F6 MD Merge order U1,U3,U2 makes critical-path U2 rebase on U3; merge U2 first, let off-path U3 rebase; U3 owns submission.py, U2 bound.py.
| F7 MD Tail drivers T4-T6 put the first end-to-end run at W5 with clause 5 last; each piece owns its driver clauses, T5 (many actors, over 400 lines) fails checklist 4: fold into U4b.
| F8 MD C2 whole suite sits in the critical path before U4b; run it detached while U4b starts on the U4a head, gate U4b on touched dirs, whole suite once at DONE (rule 3).
| F9 MD U4b (3.5 pts) holds table, six verbs, runner, purge, STOP/HALT, review, notices, metering; split U4b1 fill state, grammar, purge, opt-out (needs U1,U4a only) and U4b2 bindings, review, notices after U2.
| F10 MD `ch_form_fill` is a channel-schema table (P2-FIELD S2a owns registry rows) and verbs touch S1/T9 reserved set; no owner or gate names them; add to G4b and U4a/U4b.
| F11 MD Tiers: T2 mixes page and canvas script, T3 mixes write CLI with unneeded `tl report form-distributions`, `tl form copy`; split or cut. T7 edits AGENTS.md and ADRs (OWNER, gates-and-rules): name in a gate.
| F12 MD Slots: 2 per wave, but P2-FIELD W3/W4 runs at once, so 4 over 3; say who alternates. Pieces 5 become 7, over the rule-2 target of 5.
| F13 MD Cost: about 8 rounds, 7 pieces, 11 tickets, 30 to 36 points. Dearest: U2 (split, F4), U4b (split, F9), T4-T6 plus C2 (own-driver, detached run, F7 F8).
| F14 MD Zero `SUBJECT_LINKS` holds, but the Sec-11 depth check adds refusals to Save/SubmitForm for existing 3-hop subjects: test no current flow breaks; a confidentiality diff is OWNER, name it in G3.
| F15 MD Clause 8 is walks written not run, yet U6 says all green: state which legs (same line and length, no row, 404, counts) run on the SQLite fakes now.
| F16 MD "stop ..." opt-out: `message_problems` should refuse choice labels and hints starting with a reserved word, put the help line on every text question, cap text questions; opt-out line says answers purged.
| F17 MD Sec: no row for the review-line echo (own answers by SMS, one-use link replay, OQ8) or a redelivered `YES`; add Sec-16/17, cover in G4b against ADR-0038 d1. Split the 450k review: C2 (Sec-1,8-12), DONE (rest).
| F18 LO G2 and G3 must also name permission-pin OWNER items (roles snapshot raw, proposable_exclusions); ADR amendment lines (0031 d3, 0037 d2/d5, 0038 d1) have no unit: give to T7 or orchestrator.
| 73 Sound: every item traces to the brief and owner request; gates named with approver and APPROVALS id; Sec scoped to rows and a first-parent range; lookup ids-only, lowest-reader check, no new subject row.
| 30

### Answers (2026-12-19; design v0.2, ADR-0080 revised, this plan)
| Id | Answer | Where |
|---|---|---|
| F1 | Fixed. P2 now lists S1, S2a, S2b, S3, S4, S6a, S6b, T3, T4, T9; the clauses each item gates stay red with a DEFERRED row while it is missing; web legs never wait | Preconditions |
| F2 | Fixed. U4b2 owns the one notice source row ("form due" of a message distribution) and its due-time job on the injected clock. The approver notice is dropped: the approver works from the web permit list | U4b2, demo 3 and 5, design 5.7, ADR-0080 d10 |
| F3 | Fixed by dropping the sign-on notice: a permit has no crew list. The crew member is told the key on site and texts `FILL ptw-sign-on <key>`; my forms leg (c) still lists sign-on for the holder | demo 5, design 4.3 and 5.7, What not to build |
| F4 | Fixed. U2a rewrite, pack, kinds, `GET /permits/kinds`; T-rp the TUI, client, testkit and catalog re-point, stacked on U2a and merged with it at G2; U2b sign-on, raise binding, answers, stage sources | Units, Waves, G2, G2b |
| F5 | Fixed. U3 ships `my_forms` legs (a), (b), (d) and the read routes; leg (c) is T-myc after U2b | Units |
| F6 | Fixed. Merge order U1, U2a with T-rp, U2b, U3; U3 rebases (off the critical path); U3 owns `submission.py`, U2b owns `bound.py` | Waves |
| F7 | Fixed. Each piece writes the driver clauses it turns green; T4 to T6 are gone; clause 5's message legs are in U4b2; T0 keeps the world and the red stub | Demo, Units |
| F8 | Fixed. C2 starts detached and W5 starts beside it; U4b2 is gated on touched directories; the whole suite runs once more at DONE | Waves |
| F9 | Fixed. U4b1 fill state, grammar, purge, opt-out and `HALT` (needs U1, U4a); U4b2 bindings, review, link, notices, metering (after U2b, U3) | Units, Waves |
| F10 | Fixed. U4b1 adds `ch_form_fill` and its registry rows after S2a; U4a owns the reserved-set test and the T9 grammar file for this increment; G4a and G4b name both | Units, Waves, G4a, G4b |
| F11 | Fixed. T2 split into T2a (page) and T2b (canvas script); T3 cut to four verbs (no `tl report form-distributions`, no CLI copy); T7's `AGENTS.md` row is gates-and-rules, OWNER at G5 | Units, G5 |
| F12 | Fixed. P2-FIELD has priority: during its W3 and W4 this plan runs slot A only. Seven pieces waived above the target of five, because F4 and F9 asked for the splits | Waves, Units |
| F13 | Accepted. About 8 rounds, 7 pieces, 8 tickets, 30 to 36 points expected | Units |
| F14 | Fixed. U3 adds a no-flow-breaks test (every form source, seed and demo subject type passes the depth check); the depth check is named a confidentiality-adjacent diff, OWNER at G3; it reads `SUBJECT_LINKS` and changes nothing in it | U3, G3, Risks |
| F15 | Fixed. Clause 8's legs (same line and length, no fill row, no event, the same 404 bytes, equal counts) are demo assertions and run on the SQLite fakes now; only the five-reader walks wait for pre-live (owner, 2026-12-19) | Demo 8 |
| F16 | Fixed. `message_problems` refuses choice labels and help text whose first word is a reserved word or a grammar verb, caps text questions at `forms.message.max_text_fields` (5); the help line is on every text question; the fill variant of the opt-out line says the form was not sent and its answers are deleted | design 5.2, 5.3; ADR-0080 d7, d8; demo 1 and 7 |
| F17 | Fixed. Sec-16 (review echo and link) and Sec-17 (redelivered `YES`) added, covered at G4b against ADR-0038 d1; two security reviews, at C2 (Sec-1, 8 to 12) and at DONE (the rest) | Sec rows, G4b, G5 |
| F18 | Fixed. G2b and G3 name the roles snapshot raw files and the `proposable_exclusions.toml` rows as OWNER pins; the ADR amendment lines are written by the orchestrator in the G0 acceptance commit | Gates, Pins, Units |
