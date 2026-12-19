# Increment plan — P2-SITEFORMS Site forms: define on one side, publish to the field (web on a phone and by message)

Status: planning (design v0.1, 2026-12-19; plan check pending; no unit is dispatched before the owner answers G0)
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
act signed in on the web from their notices; every message write is confirmed first, `STOP` and `HALT` always win,
and a record the person cannot read answers exactly as a missing one.

## Preconditions
| # | Precondition | Owner | Needed by |
|---|---|---|---|
| P1 | P2-RT1 on trunk (`form_code`, Route evidence by code) | orchestrator | cut |
| P2 | P2-FIELD S1, S2a, S2b, S4, S6a merged to its integration branch (channel types, binding, `receive()`, session, thread post, `act_as_person`) and that branch merged or stacked under `p2/siteforms` | orchestrator | U4a, U4b |
| P3 | ADR-0080 and ADR-0081 accepted; OQ1 to OQ8 answered or defaulted | owner | G0 |
| P4 | `integration p2/siteforms` in `dev/integration-branches.txt` | owner (gates-and-rules) | cut |

## Demo (`dev/demos/P2-SITEFORMS.sh`, drivers `dev/demos/p2_siteforms_demo*.py`; SQLite then Postgres; message clauses on the fake SMS and the fake chat; injected clock)
Written first (T0, stub with every clause red at C1); each unit turns clauses green.
People: author `jdoe`, controller `lhartmann` (holds `forms.template.publish`, `forms.distribute`), foremen `rgarcia`
(SMS) and `cbrooks` (web), worker `pnair` (chat), approver `lchen`, permit authority `mokafor`.
1. **Define.** `jdoe` pastes `daily-prestart` (format 3: a section, a condition, a `time`, a `record` lookup to a
   scaffold, `numbering_code` PSC, channels web and message) on `/web/forms/define`: problems are listed by field id,
   then none; `lhartmann` publishes it. A code `PTW` is refused at publish naming the clash. (U1, T1)
2. **A permit kind is data.** The project adopts `co.throughline.permits@1.0.0`: `GET /permits/kinds` lists six kinds
   (`loto` among them) and their stage forms are read-only (an edit is refused with one fixed text). Package
   `co.acme.permits@1.1.0` adds `roof_access` with its forms; after adoption a roof-access permit is requested and
   issued with no code change. A pack whose hot-work kind drops `gas_test` is published only as written and the issue
   guard follows it; a pack naming an unknown flag is refused. (U1, U2)
3. **Distribute and fill on a phone.** `lhartmann` distributes `daily-prestart` to `role:foreman`, `each_shift`, due
   06:30, on web and message. `cbrooks` sees it on `/web/forms/my` and `tl form my`, fills it and gets `P200-PSC-0001`;
   `pnair` (not a foreman) does not see it; the next shift lists it again. (U3, T2, T3)
4. **Lookup.** A scaffold key on a restricted IWP and a key that does not exist are refused with the same text; a
   readable scaffold is accepted and shown by key; after that scaffold is re-classed, the answer shows `not available`
   for a reader who cannot read it. (U3)
5. **A permit by text, end to end.** `rgarcia` texts `FILL ptw-hot-work-request`; six questions come one per message
   (IWP key, area, work, window `1`, fire watch name, combustibles within 10 m); the review line and `YES <code>`
   request `P200-PTW-0007` as `user:rgarcia`, source `channel:<binding>`, with one system line in the permit thread.
   `lchen` gets a notice with a link and approves on the web; a passing gas test is recorded; `mokafor` issues on the
   web with the kind's checks. `pnair` gets "needs your sign-on" in chat, replies `FILL`, presses Yes three times and
   "Send": `Permit.SignedOn`. At the shift end `rgarcia` texts `FILL ptw-hand-back P200-PTW-0007`, a note, `YES
   <code>`: Handed back; `mokafor` closes on the web. No channel event holds an answer. (U2, U4a, U4b)
6. **Confirm guards.** Three wrong codes void a fill; a bare `Y` confirms no form; a `YES` after 30 idle minutes gets
   the refusal line; a permit suspended between review and `YES` answers `that changed`; `FILL` on an issue or
   revalidation form answers with the web link and runs nothing. (U4a, U4b)
7. **STOP and HALT win.** Answering a text question with `stop valve swap` gives the single opt-out confirmation and
   discards the fill (its row is gone); after `START`, `HALT crane zone B` in the middle of a fill gets the stop-work
   echo and `Y`, and the fill then carries on from the same question. (U4b)
8. **Hidden equals missing.** `FILL ptw-sign-on P200-PTW-0099` (a permit on a restricted IWP) and `FILL ptw-sign-on
   P200-PTW-9999` (none) get the same line with the same length; no fill row and no event follow; `FORMS`,
   `/forms/my` and `/web/forms/for/<key>` omit or 404 it exactly as a missing key; counts are equal. (U2, U3, U4b;
   walk rows written, run at the pre-live checklist)
9. **Web-only forms.** `job-hazard-assessment` with a required signature answers a text `FILL` with the web link; on
   the phone page the signature is drawn, uploaded and submitted; a template with `answer_class: restricted` cannot
   list `message` (publish refused). (U1, T2)
10. **Cost.** With the volume cap lowered, a fill in progress at the hard stop gets one line with the web link and
    nothing more; every prompt and reply is metered. (U4b)

## Units (process-v3 rule 2; `p` builder piece, `t` cheapest-tier ticket per `docs/build-spec/01-tiers.md` section 6)
| Unit | Items | Tier | What | Clauses | Review | Gate |
|---|---|---|---|---|---|---|
| U0 demo stub | T0 | t | `dev/demos/P2-SITEFORMS.sh`, driver stub with clauses 1 to 10 red, seed section skeleton | none (red) | lite | none |
| U1 format 3 and package forms | U1 | p | `tl_core/forms/types.py` and `rules.py` (kinds `record`, `signature`, `time`; `LOOKUP_TYPES`; `message_problems`; type-code refusal); `forms.Template` columns; schema package section `forms` with publish checks and the loader into Published read-only templates; refusals on package templates; copy to company; the four fixture templates moved into `co.throughline.site-forms@1.0.0` | 1, 2 (forms), 9 (publish) | full | G1 |
| U2 permit kinds | U2 | p | ADR-0081 rewrite: `permit_kind` and pin, `permits.kinds` section and checks, pack `co.throughline.permits@1.0.0` (six kinds, stage forms), form sources per stage, the raise binding for `RequestPermit` in `tl_mod_forms/bound.py`, `SignOnPermit` and `Permit.SignedOn`, request and hand-back answers, `GET /permits/kinds`; enum, `types.yaml`, `types_table.py` removed; permit tests re-pointed; seed regenerated | 2, 5 (web legs), 8 (permit) | full | G2 |
| U3 distribution, numbering, my forms | U3 | p | `forms.Distribution`, `DistributeForm`, `WithdrawDistribution`; numbering rows (`{form}`, `FDS`) and `SubmitForm` passing the code; lookup check as the lowest reader and display; subject depth check; `my_forms` view; `GET /forms/my`, `/forms/distributions` | 1, 3, 4, 8 (web) | full | G3 |
| U4 message fill | U4a, U4b | p, p | U4a: keyed confirm over a form plan and the chat press (ADR-0037 d5, d14), `MESSAGE_FILL_COMMANDS`, reserved-word test for the new verbs. U4b: `ch_form_fill`, verbs `FORMS FILL BACK SKIP SAVE NO`, runner driving, prompt class and two notice templates, review line, run through `act_as_person`, thread system line, purge, STOP and HALT interplay, metering, settings `forms.message.*` | 5, 6, 7, 8 (message), 10 | full, named reviewer on U4a | G4a, G4b |
| U5 surfaces | T1, T2, T3 | t | T1 `/web/forms/define` (GET, POST over template commands); T2 `/web/forms/my` and the signature canvas (first-party script, self only); T3 `tl form my|distribute|distributions|copy`, `tl permit kinds`, `tl report form-distributions` | 1, 3, 9 | full (T1, T2), full (T3: access path) | none |
| U6 driver, walks, docs | T4, T5, T6, T7 | t | T4 driver clauses 1 to 4; T5 clauses 5 to 7; T6 clauses 8 to 10 and the walk rows (written, not run); T7 docs: forms and permits READMEs and AGENTS, runbooks `forms.md` and the field pre-live rows, DEFERRED rows, `AGENTS.md` "Where things go" row | all green | lite (T4, T5, T7), full (T6) | none |
Items: 5 pieces (U1, U2, U3, U4a, U4b) and 8 tickets (T0 to T7): 13, so a planner-tier plan check is required (process
v3 rule 3). No piece is built by the supervisor. Points: U1 3, U2 4, U3 3, U4a 2, U4b 3.5 = 15.5; tickets about 7;
about 23 planned, 32 to 35 expected at the RT-1 overrun.

Tier notes (section 6 checklist): T1 and T2 pass items 1 to 7 once U1 and U3 are merged (routes over existing commands,
under 400 lines each); T3 is CLI over service functions; driver tickets are split by clause groups (RT-1 D40). U2 fails
item 6 (schema, safety) and U4a and U4b are security code (`act_as_person`, confirm codes): pieces.

## Waves (at most 2 of the 3 global heavy-agent slots; 1 of the 2 heavy test runs; the third slot stays with other increments)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W1 | U1 format 3 and package forms | T0 demo stub | G0 answered |
| W2 | U2 permit kinds (stacks on U1) | U3 distribution (stacks on U1) | U1 branch exists |
| W3 | U4a confirm (stacks on the P2-FIELD head) | T1, T3 (workflow) | P2 holds; U3 branch exists for T1 and T3 |
| C2 | whole suite on the integration head (one heavy run); T2 may run beside it, nothing else | | U1, U2, U3, U4a merged |
| W4 | U4b message fill (stacks on U2, U3, U4a) | T4 driver 1 to 4 | C2 green |
| W5 | T5, T6 drivers | T7 docs | U4b merged |
| W6 | DONE: gates, demo on both backends, one security review over the Sec rows | | all merged |
Merge order: U1, U3, U2, U4a, U4b, then tickets in wave order. U2 rebases on U3 (both touch `tl_mod_forms`; U2 owns
`bound.py`, U3 owns `handlers/submission.py`, `views.py` and `routes.py`); the U2 builder resolves conflicts. The
orchestrator regenerates count pins after each merge (`just pins`, printed delta).
Critical path: P2-FIELD S4 and S6a merged; U1; U2; U4b; T5 (clause 5); the DONE security review.
Checkpoints: C1 U1 merged and T0 red; C2 U1, U2, U3, U4a merged (commands and registrations; whole suite); C3 every item
merged; C4 DONE (`just check`, `just gate-changed`, `just pins`, the demo on both backends, the security review).

## Security rows (one review at DONE over `<p2/siteforms base>..<head>`, first-parent, rows only; walks written per unit, runs at the pre-live checklist)
| Row | Threat | Control and where | Test (unit) |
|---|---|---|---|
| Sec-1 | A lookup leaks a hidden record | id only; checked as submitter and as the lowest reader; unknown-key text; display re-check | U3 |
| Sec-2 | A forged sender confirms a fill | keyed code with nonce, 3 attempts, 10 per day, constant time; press only from the bound user id on the recorded echo | U4a |
| Sec-3 | A bare `Y` confirms a form | `Y` binds only the one HALT plan; a form plan refuses it | U4a |
| Sec-4 | Answers reach the ledger, a log or a channel event before the confirm | answers only in `ch_form_fill`; payload and log scan; purge on idle, discard, opt-out, confirm | U4b |
| Sec-5 | An opt-out word inside a fill is read as an answer | core handles reserved words before the fill; discard and purge | U4b |
| Sec-6 | A sign-off by message | `MESSAGE_FILL_COMMANDS` closed; every controller command refused; issue and revalidate forms answer with a link | U4a, U4b |
| Sec-7 | A prompt carries record or project text | prompt class: question text of a message-checked Published template only; 160 characters; template set reviewed at G4b | U1, U4b |
| Sec-8 | A pack weakens a permit guard | closed flags; publish checks; issue guards in code; the shipped pack reviewed at G2; per-kind tests | U2 |
| Sec-9 | A hidden permit or record reached by `FILL` or my forms | the record's own hidden check before any answer; one unknown-key line; filter before limit and count | U2, U3, U4b |
| Sec-10 | A form key collides with another record's key | numbering codes equal to any `type_code` refused | U3 |
| Sec-11 | A subject chain deeper than two hops stops the hidden check early | depth check at draft and submit; no `SUBJECT_LINKS` change | U3 |
| Sec-12 | A company edits a package form | template commands refuse package templates | U1 |
| Sec-13 | A fill runs for an ended, `notices_only`, opted-out or disabled binding, or an agent account | `act_as_person` refusals reused, tested from the fill path | U4b |
| Sec-14 | Message cost runaway | `max_fields`, metering, hard stop with a link | U4b |
| Sec-15 | A distribution heading leaks record text | no record on a distribution; heading is controller text (runbook); walk row | U3 |

## Human gates (approver: the owner; one APPROVALS line each naming the commit range; the orchestrator never approves them)
| Gate | Item | What the owner approves | APPROVALS id |
|---|---|---|---|
| G0 | plan, ADRs, branch | ADR-0080, ADR-0081, OQ1 to OQ8, the integration branch line | P2-SITEFORMS-G0 |
| G1 | U1 | frozen forms contract change (format 3), schema `forms.Template` columns, the package `forms` section | P2-SITEFORMS-U1 |
| G2 | U2 | permits schema rewrite (safety and contractual workflow), the six shipped kinds and their forms, word `permits.signon`, the compat baseline break | P2-SITEFORMS-U2 |
| G3 | U3 | schema `forms.Distribution`, word `forms.distribute`, numbering patterns and the code rule | P2-SITEFORMS-U3 |
| G4a | U4a | the confirm path for form plans (security, named human reviewer) | P2-SITEFORMS-U4A |
| G4b | U4b | the prompt template class against ADR-0038 d1, the two notice templates, settings `forms.message.*`, message spend | P2-SITEFORMS-U4B |
| G5 | DONE | the security review over Sec-1 to Sec-15; the DEFERRED rows | P2-SITEFORMS-SEC |
| G6 | pre-live (not this increment) | walks of this plan run on both databases; real providers | P2-FIELD-PRELIVE (shared) |
Waits: G0 now; G1 after W1; G2 and G3 after W2; G4a after W3; G4b after W4; G5 at DONE: about 5 batched questions.

## New access words and delegation classes (for the owner's permission and access review)
| Command or read | Module | Access word (table word) | New word? | Proposable | Delegation mark | By message |
|---|---|---|---|---|---|---|
| `DistributeForm`, `WithdrawDistribution` | forms | `forms.distribute` (controller) | **yes** | no | `excluded:reserved` | never |
| `SignOnPermit` | permits | `permits.signon` (user) | **yes** | no ("person acts directly") | `excluded:reserved` | tier A |
| `RequestPermit` (kind, answers) | permits | `permits.request` (user) | no | yes, `propose_permit` (unchanged) | unchanged | tier A |
| `HandBackPermit` (answers) | permits | `permits.handback` (user) | no | no | unchanged | tier A |
| `SubmitForm`, `SaveFormDraft` | forms | `forms.submit` (user) | no | `SubmitForm` yes, `propose_form_submission` (unchanged) | unchanged | tier A |
| `IssuePermit`, `ApprovePermit`, `ResumePermit`, `ClosePermit`, `RevalidatePermit` | permits | unchanged | no | unchanged | unchanged | never (link to the web) |
| Template commands incl. copy from a package | forms | `forms.template.edit`, `forms.template.publish` | no | no | unchanged | never |
| Package publish with `forms` or `permits.kinds` | schemareg | the registry's words | no | no | unchanged | never |
| reads: my forms, distributions | forms | `forms.view` (read) | no | n/a | closed to agents (`AGENT_MAY_NOT`) | `FORMS` lists my forms |
| read: `GET /permits/kinds` | permits | `permits.view` (read) | no | n/a | agents allowed (reference data) | n/a |
| settings `forms.message.enabled`, `.max_fields`, `.idle_minutes`, `.review_segments` | forms | settings admin (existing) | no | n/a | n/a | n/a |

## Pin-list files each unit moves (from `docs/tickets/P2-RT1/STATE.md` TRAPS, L-P2-RT1-2, L-P2-VP2-1; each `ls`-checked on 2026-12-19; name them in the gate line, L-P2-RT1-6)
The orchestrator owns every count pin (agent-command count, access-word count, twin-walk counts, mirror count, module
roles snapshot) and regenerates them after each merge; builders run and name the pins their diff moves.
| File | Moved by | Note |
|---|---|---|
| `packages/tl-api/tests/test_api_proposals.py` (agent-command count) | none expected (no new proposable) | a change here is a finding |
| `tests/tools/proposable_exclusions.toml` | U2 (`SignOnPermit`), U3 (two distribution commands) | permission-pin class |
| `packages/tl-core/tests/auth/test_access_words.py`, `schema/settings/access-words.yaml` | U2, U3 | +1 each |
| `tests/services/test_modules_offline.py` | U3 | `forms.Distribution` offline `none` |
| module roles snapshot `packages/tl-tui/tests/__snapshots__/test_module_roles_log/*.raw` | U2, U3 | OWNER (permission pin) |
| `packages/tl-testkit/src/tl_testkit/webhooks/scenario.py` (`MODULE_STREAMS`) | U2, U3 | new events |
| `packages/tl-core/src/tl_core/feed/cards.py` `POLICY_EVENT_TYPES` | U2, U3, U4b | rows for any `feed_policy: none` event (L-P2-RT1-3) |
| `packages/tl-schema/tests/test_forms_schema.py` | U1, U3 | no slot named `code` (L-P2-RT1-3) |
| `schema/fixtures/numbering/patterns.yaml` | U3 | `{form}` row, `FDS` |
| `packages/tl-core/tests/test_hidden_sql_size.py` | none | print the spare only; a change is Blocked |
| `tests/confidentiality/test_twin_walk.py` (`_FULL` counts) | U3, U2 | new GET routes (editing an existing walk is OWNER) |
| `AGENT_MAY` and `AGENT_MAY_NOT` rows (`packages/tl-api/tests/test_auth_review.py`) | U2, U3 | every new GET route has a row |
| `packages/tl-web/tests/walk.py` `NO_RECORD_TEXT`, `PAGE_MODULES`, `WebReadClient` mirror | T1, T2 | stubs committed with U3 so tickets share no file (RT-1 D33); `ruff format` after each merge (L-P2-RT1-4) |
| `packages/tl-mcp/src/tl_mcp/identity.py` `MCP_ACTIONS` | none (no tool) | |
| event-schema baseline (compat check) | U2 | intended break of `Permit.*`; orchestrator item at the tranche release |
| `dev/pins.list`, `tests/pins/manifest.json` | U1 to U4b | settings keys (+4), add any of the above not listed |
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
| OQ7 | Message limits: 15 fields, 160 characters a question, 30 minutes idle, a 2-segment review | As listed |
| OQ8 | May the review line echo the person's own answers by SMS for `internal` templates? | Yes, within 2 segments; else a one-use link |

## Risks and escalation triggers
| Risk | Trigger and action |
|---|---|
| P2-FIELD slips (U4a and U4b wait) | U1 to U3 and T0 to T4 go ahead; if P2-FIELD S6a is not merged at C2, U4 moves to a follow-up and clauses 5 to 7 and 10 stay red with a DEFERRED row |
| U2 is wide (schema rewrite, pack, sources, command, seed) | split trigger over 1,500 lines or two failed gates: U2a rewrite and pack, U2b sign-on, stage sources and the raise binding |
| A worker opts out by answering "stop ..." | accepted by owner rule; the help line and the demo clause 7 show it; no change to the reserved set |
| Any unit wants a `SUBJECT_LINKS`, `ALSO_SUBJECT_LINKS` or `OWN_CLASS_TYPES` change | Blocked; orchestrator decides (ADR-0041 headroom) |
| The raise binding needs a change to `tl_core/forms/types.py` (frozen) | Blocked; the binding lives in `tl_mod_forms/bound.py`, not the core contract |
| The pack loader needs a registry change beyond a section hook | Blocked; coordinate with P2-REGISTER (which also adds pack sections) |
| A lookup type outside `LOOKUP_TYPES` is wanted | new ADR, not a unit change |

## What not to build
A drag-and-drop designer or any commercial SurveyJS part; expressions, computed fields or repeating groups; a permit
state, guard or stage in pack data; a Route on a permit's lifecycle; sign-offs, approvals, issue, resume, close or
revalidation by message; the free-text interpreter or `propose_command`; photos or signatures over message (media
quarantine waits for field F2); a web outbox or service worker (P2-FORMS-SF); distributions that name a record, or to
parties and guests; agent tools that fill, distribute or read my forms; fills in rooms; any new subject row.

## Plan check
pending
