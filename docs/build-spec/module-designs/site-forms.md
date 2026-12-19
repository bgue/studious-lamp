# Site forms — define on one side, publish to the field on the other (web on a phone and by message)

This design answers the owner request of 2026-12-19: "We should have a generic forms module for permits and other site
forms - define on one side, publish (including mobile / message completion) on the other." Status: design v0.2 (plan check F1 to F18 applied),
2026-12-19, nothing built. Contract: ADR-0080 (forms format 3, package forms, distributions, completion by message;
proposed) and ADR-0081 (permit kinds as data; proposed). Plan: `docs/tickets/P2-SITEFORMS/README.md`.
Read with ADR-0031 (forms engine), ADR-0032 (public intake), `forms-eval.md`, `forms-store-and-forward.md`,
`permits.md`, ADR-0035 to ADR-0038 (field channel), ADR-0040 (Route), `technical-register.md` (packs),
`quality-issue-engine.md` (evidence forms), process v3 (`docs/build-spec/process-v3.md`).

## 0. Verdict: most of the engine exists; the gap is definition by data, distribution, and the message runner

The forms engine of ADR-0031 is built and merged on `p2/rt1` (P2-FORMS, about 5,800 source lines in `tl_mod_forms`
and 1,180 in `tl_core/forms`). This design adds to it; it does not start a second forms module.

| Owner asks for | Exists today (checked on `p2/rt1`) | Gap this design fills |
|---|---|---|
| Fields and types, sections, required, conditions | Format 1 and 2 (`tl_core/forms/types.py`, `rules.py`): kinds `yes_no_na`, `number`, `text`, `choice`, `multi`, `date`, `photo`; `section`, `help`, `visible_when` (closed grammar, 3 deep), `required`, bounds | Kinds `record` (lookup), `signature`, `time`; a per-template message check (format 3, section 2) |
| Versioning, draft-publish-retire | `forms.Template` Draft, Published, Retired; `ReviseFormTemplate` makes version n+1; `content_hash`; `form_code` (RT-1 S7) | Nothing new for company forms |
| A numbering code | Submissions number `P123-FRM-0001` for every template | `numbering_code` per lineage: `P123-JHA-0001` (section 2.3) |
| Package form versus company form | Template fixtures sit beside packages (`schema/fixtures/forms/templates/*.yaml`) and no loader reads them ("A loader is not part of this piece") | A `forms` section in a schema package, loaded as read-only templates (section 2.4) |
| Permit types as definitions | Six types are an enum in `schema/modules/permits/permit.yaml` plus a repo file `schema/fixtures/permits/types.yaml` read from the source tree; a seventh type is a schema change | Permit kinds as package data: closed guard flags and stage forms (section 3, ADR-0081) |
| Who gets a form | Every holder of `forms.submit` sees every Published general template; a record offers its form through a form source; a Route step names evidence by `form_code`; a QR card links `/web/forms/for/<key>`; intake codes (ADR-0032) | A distribution (audience, cadence, surface) and one "my forms" read (section 4) |
| Web on a phone | Fill page `/web/forms/t/<id>`, `/web/forms/for/<key>` (vendored SurveyJS, server drafts) | A "my forms" page and a plain definition page (section 4.4, 2.6) |
| Completion by message | Field channel planned (P2-FIELD, not merged): binding, notices, STOP, `HALT` with a bare `Y`, thread as log, relay B, `act_as_person`. The keyed `YES <code>`, raises by text and media quarantine are not in its first slice | The form conversation over the channel, its confirm code, its prompt templates (section 5) |
| Offline | Store and forward designed (Phase 3, `forms-store-and-forward.md`), not built | No new outbox. Message completion is the low-signal path now (section 5.8) |

Rough split: about 70 percent of what the owner describes exists (engine, lifecycle, fill surfaces, bindings,
evidence by code, intake); about 30 percent is new, and most of that new part is the message runner and the permit
kind rewrite.

## 1. The five decisions

1. **Permit kinds are package data; the permit lifecycle stays one typed state machine.** A kind (hot work, confined
   space, LOTO, excavation, work at height, general, or a company's own) is a row of a `permits.kinds` section in a
   schema package: label, a closed set of guard flags, and the form code of each stage (request, issue checks,
   sign-on, hand-back). Authority, separation of duties, issue guards, validity, lapse, suspend and resume, gas tests
   and isolations stay code in `permits`. A Route never drives a permit's own lifecycle (ADR-0081).
2. **Format 3 adds three kinds and three template keys, nothing else.** `record` (a lookup that stores an id, checked
   as the lowest reader of the submission), `signature` (a drawn image, an attachment that grants nothing, web only),
   `time`; keys `numbering_code`, `channels` (`web`, `message`) and `lookup`. Package forms are read-only templates
   loaded from a `forms` package section (ADR-0080 decisions 1 to 4 and 6).
3. **A distribution carries no record; record forms reach people only through their record.** `forms.Distribution`
   (project scope, no subject, lowest class) says who gets a general form, how often and on which surface. A form about
   a record (a permit stage, Route step evidence, an inspection, a QR scan, an intake code with a context) is reached
   through that record's existing binding, so every hidden check is one that exists. Zero new `SUBJECT_LINKS` rows
   (ADR-0080 decision 5).
4. **A message fill is the existing pure runner, driven by the channel's grammar, with no agent.** One question per
   message; answers held in an operational row, never in the ledger until the confirm; confirm-before-write by a keyed
   `YES <code>` or one button press (tier A), never by message for a sign-off (tier B or C); the command runs as the
   person through `act_as_person`; the result is a system line in the record thread; `STOP` and `HALT` always win
   (ADR-0080 decisions 8 to 12).
5. **A form prompt is a new fixed-template class with one variable: published question text.** It amends ADR-0038
   decision 1: a prompt may carry the text of a question from a Published template that passed the message check
   (company reference data, lowest class, at most 160 characters). It never carries a record title, an answer from
   anyone else, or text above `internal` (ADR-0080 decision 7).

## 2. DEFINE: what an author can define

### 2.1 Who defines, where

| What | Defined by | Surface | Word |
|---|---|---|---|
| A company form (toolbox talk, JHA, daily report, pre-start, pre-use check, induction) | A form author; published by a controller | `tl form` (exists), the definition page (2.6), the terminal | `forms.template.edit`, `forms.template.publish` (exist) |
| A package form (shipped with a pack: weld record, NCR disposition, permit stage forms) | The pack author in the schema workbench; published through the registry | `tl schema ...`, terminal `Ctrl+O` (exist) | the registry's existing words, unchanged |
| A permit kind | A safety lead, as a pack (`co.acme.permits@1.1.0`) | the schema workbench | the registry's words; adoption per project as today |
| Who gets a general form, how often | A project controller | `tl form distribute`, a web page | `forms.distribute` (new, controller) |

### 2.2 Fields (format 3 is format 2 plus these keys; ADR-0031 decision 3 required a new ADR for any change)

| Kind | Answer | Web | Message | Notes |
|---|---|---|---|---|
| `yes_no_na`, `choice`, `multi` | as today | as today | numbered reply (`1`, `1 3`); yes, no, na words | `fails_when` unchanged |
| `number`, `text`, `date` | as today | as today | typed; `text` at most 160 characters over message | date accepts `today`, `yesterday`, `2026-12-19` |
| `time` (new) | `HH:MM` in the project zone | time input | `0730`, `7:30`, `now` | `now` is the receipt time, never the device time |
| `photo` | file ids | upload | not in v1 (needs ADR-0037 d11 quarantine): an optional photo is skipped, a required one makes the template web-only | |
| `signature` (new) | one file id of a PNG drawn on the page | canvas, uploaded through the existing upload routes | never; a template with a required signature is web-only | grants nothing (ADR-0031 d12); evidence only |
| `record` (new) | a record id | a picker over the viewer's readable rows of `lookup.record_type`, typed key with completion | the typed key | section 2.5 |

Template keys added: `numbering_code` (2.3), `channels` (default `[web]`; `message` only if the message check passes
at publish, 5.2), `lookup` on a `record` field: `{record_type}` from a closed list (`LOOKUP_TYPES` in core: scaffold,
register item, engineering tag, IWP, scope item, permit; extended only by ADR). Still never: expressions,
computed values, repeating groups, HTML, URLs, scripts.

### 2.3 Numbering code

A template lineage may carry `numbering_code`, 2 to 4 capital letters, the same on every version. A submission of
that lineage is numbered `{project}-{form}-{seq:4}` with its own counter per project and code (`P123-JHA-0001`); a
lineage without a code keeps `P123-FRM-0001`. The allocator already takes extra segment values and keeps one counter
per prefix (`tl_core/numbering/allocator.py` `segment_values`, `counter_id`), so the change is one pattern row and the
value passed by `SubmitForm`; no allocator code changes. A code equal to any `type_code` in
`schema/fixtures/numbering/patterns.yaml` (`PTW`, `ISL`, `GAS`, `FRM`, `TPL`, `WO`, ...) is refused at publish, so a
form key never collides with another record's key. Numbering code is gated work (`AGENTS.md`: never from a cheap-tier
ticket).

### 2.4 Package forms and company forms

- A schema package may hold a `forms` section: a list of template documents with `form_code` and a version. When the
  registry publishes the package version, the loader writes one `forms.Template` per form as Published, with
  `package_id` and `package_version` set, actor the publishing controller, in the publish unit of work.
- A package template is read-only: `EditFormTemplate`, `ReviseFormTemplate` and `RetireFormTemplate` refuse it with one
  fixed text. A new package version brings a new template version that supersedes it.
- A company that wants to change a package form copies it to a new lineage with a new `form_code` (a CLI and page
  action over `DraftFormTemplate`); a route or a kind of the package keeps naming the package code.
- A `form_code` is unique per company across both kinds (the existing check); a package that brings a code the company
  already uses is refused at publish with the code named.
- The existing fixtures (`pre-use-check`, `toolbox-talk`, `job-hazard-assessment`, `concrete-pour-record`) and the
  register's planned fixtures move into package `forms` sections; the seed stops creating them by command.

### 2.5 Lookups into registers and records

- The answer is the record id only. No title, key or other text is copied into the answers (L-P2-MOD3-4).
- At submit, the server resolves the id under the submitter's viewer and then checks it **as the lowest reader of the
  submission** (the RT-1 S4 rule for evidence ids): the target must be readable by everyone who can read the
  submission. A target that fails either check is refused with the same text as an unknown key, `no record <typed key>
  found for you`, so a refusal never tells hidden from missing.
- Display resolves the id under each reader's viewer. A target voided, retired or re-classed later shows one fixed
  text for all three, `not available`.
- Over message the person types a key; the same check runs; a miss re-asks the question with the unknown-key line.
- A lookup adds no subject and no `SUBJECT_LINKS` row; the submission's subject stays `subject_id`.

### 2.6 The definition page (web)

A plain server-rendered page under `/web/forms/define`: paste or upload a template as YAML, see the problems of
`validate_questions` and the message check by field id, preview the runner one question at a time and the fill page,
save a Draft, and (for a controller) publish. No drag-and-drop designer: Survey Creator stays banned (commercial,
ADR-0031 d7). The page is a front end to the existing template commands; it adds no word and no event.

### 2.7 Lifecycle summary

| Template | Draft | Published | Retired |
|---|---|---|---|
| Company | edit, publish | fill, distribute, revise (new Draft), retire | revise |
| Package | never | fill, distribute, copy to company | by a later package version only |

A fill pins template id, version and hash at its start (web page load or message `FILL`). A version that is superseded
or retired during a fill is accepted against its pin if it was Published at the start and the fill is inside
`forms.late_accept_hours` (ADR-0031 d10); else refused `template_retired` with the answers kept for the person.

## 3. Permits: a kind is a definition plus the permit workflow, not a module

### 3.1 What stays in `permits` and what moves

| Stays typed code in `permits` (unchanged) | Moves to data (a kind in a pack) | Moves to the engine (generic) |
|---|---|---|
| States Requested, Approved, Active, Suspended, Handed back, Closed, Rejected, Cancelled; Lapsed derived | The list of kinds, their codes and labels | Capture, validation and rendering of every stage form |
| Who may approve, issue, resume, close; never the requester (separation of duties) | Which closed guards apply: gas test before issue, verified isolation before issue | Web fill, terminal runner, CLI, message conversation |
| Issue guards: passing gas test newer than `permits.gas_test.valid_minutes`, verified linked isolation, every precaution ticked | The precautions (now the questions of the kind's issue form, `fails_when: no`) | Prompts and review lines over message |
| Validity to the shift end, revalidation, the lapse job | Longest validity (one shift, or 2 to 7 days) | |
| Suspend by anyone, resume by the authority; `HALT`; the tightening list of ADR-0031 d14 | Request extras (depth of dig, fire watch name, client permit number): questions of the request form | |
| `permits.Isolation` and `permits.GasTest` records, gas limits in settings, computed results | Sign-on and hand-back questions | |
| Numbering `P123-PTW-0001`, readiness `permits_planned`, scan card, form sources | | |

### 3.2 The kind row (section `permits.kinds` of a schema package)

```yaml
permits.kinds:
  - code: hot_work                 # lower case, unique per company across adopted packages
    label: Hot work
    gas_test: before_issue         # none | before_issue
    isolation: none                # none | verified_before_issue
    validity: shift                # shift | days:2 .. days:7  (revalidated each shift in every case)
    forms:                         # form codes of the same package; each a Published template at publish
      request: ptw-hot-work-request    # must hold the reserved ids of 3.3
      issue: ptw-hot-work-checks       # yes_no_na questions with fails_when: no; the precautions
      sign_on: ptw-sign-on             # optional; questions a crew member answers
      hand_back: ptw-hand-back         # optional
```

Checked at package publish: every flag from the closed list; every named form in the same package and Published;
the request form holds the reserved ids; the issue form holds only `yes_no_na` questions with `fails_when: no`; no stage
form has an `answer_class` above `internal` (a permit has no own class; ADR-0016). A new flag, a new stage or a change
to the state machine is code and an ADR, never pack data.

The shipped pack `co.throughline.permits@1.0.0` holds today's six rows of `types.yaml` (with `isolation` renamed `loto`,
label "Lockout and tagout") and their forms. Under ADR-0034 this is a rewrite, not a migration: the `PermitType` enum,
`types.yaml` and `types_table.py` go, `permit_type` becomes `permit_kind` (a code) with the kind's package pin on the
permit, fixtures and seed are regenerated, and no old shape is kept readable.

### 3.3 Stage forms and the typed commands they feed

| Stage | Form source answers when | Command (word) | Reserved ids the form must hold | Where the answers go |
|---|---|---|---|---|
| Request | anyone with `permits.request` asks for a kind (no host record: a raise) | `RequestPermit` (`permits.request`, user; proposable `propose_permit` unchanged) | `for_record` (`record` kind, IWP or scope item), `area`, `work`, `window` (choice `this_shift`, `next_shift`) | the reserved ids map to the typed fields; the rest go to `answers` on `Permit.Requested` with the template pin |
| Issue checks | the permit is Approved (exists: `form_source.py`) | `IssuePermit` (`permits.issue`, controller) | none | ticks, as today; the pin is now the kind's issue form, not the type table |
| Sign-on | the permit is Active and the person has not signed on this shift | `SignOnPermit` (new, `permits.signon`, user) | none | `Permit.SignedOn` `{person, shift, template pin, answers}` |
| Hand back | the permit is Active or Lapsed and the person is the holder | `HandBackPermit` (`permits.handback`, user) | `note` | the note as today; other answers on `Permit.HandedBack` |

Sign-on is the person's own act, recorded with actor and source. In v1 it is shown on the permit board and counts
toward no guard (owner question OQ3). A public poster sign-on stays attendance only (ADR-0032 d9).

### 3.4 Why not a Route for the permit lifecycle

A Route (ADR-0040) is a partial order of field steps with a dial; in `guide` a step may be skipped with one line, and
a traveler is reconfigured by a person. A permit's guards must never be skippable or reconfigured, and its authority
is a separation-of-duties rule over typed commands. So the kind binds to the one permit workflow; a Route may later
drive the work done under a permit (a confined-space entry log as steps), which is not built here.

## 4. PUBLISH: who gets a form, and where

### 4.1 Five ways to reach a form

| Way | For | Built | Hidden check |
|---|---|---|---|
| By record (form source) | permit stages, inspections; anything a module registers | yes (`throughline.form_sources`) | the record's own, before anything is answered |
| By Route step | evidence on a step, matched by `form_code` and the pinned version; the Assignment carries it | yes (RT-1 S7) | the traveler's own (submission to traveler to item, 2 hops) |
| By QR scan | a label on a record opens its card, then the record's form | yes (ADR-0030; `open_path` to `/web/forms/for/<key>`) | sign-in, then the record's own |
| By public link | a poster for strangers, write-only, staged for a controller | contract yes, the `/i/` route not yet | ADR-0032 |
| By distribution (new) | a general form to people by role, word or name, once or on a cadence | no | none needed: no record |

### 4.2 The distribution record

`forms.Distribution`, project scope, key `P123-FDS-0001`, offline class `none`, no subject, lowest class.

| Field | Meaning |
|---|---|
| `form_code`, `version_policy` | the lineage, and `latest` (the newest Published version at each fill start) or a pinned version |
| `audience` | a closed list of `role:<module role>`, `word:<access word>`, `account:<name>`; at most 20 entries; resolved at read time, never copied |
| `cadence` | `once`, `daily`, `each_shift` (shift from `permits.shift_start` and `shift_hours`) |
| `due_time` | `HH:MM` in the project zone; optional |
| `surfaces` | `web`, `message`; `message` only if the template's `channels` holds it |
| `active_from`, `active_until` | dates |
| `heading` | at most 60 characters, typed by the controller, shown on the my-forms list; never record text (runbook) |

Commands: `DistributeForm` and `WithdrawDistribution` (`forms.distribute`, controller, `excluded:reserved`). Events:
`Distribution.Issued`, `Distribution.Withdrawn`. A distribution never names a record; a general form that should be
about a record is filled from that record (4.1), so its subject is set by a binding the server built.

### 4.3 My forms (one read)

`my_forms(conn, viewer, today)`: the union of (a) distributions whose audience holds the viewer, due today and not yet
submitted by them in the period; (b) the viewer's open Assignments' step evidence forms; (c) permits where a stage
form waits for the viewer as holder (sign-on not yet given this shift, hand-back); a permit has no crew list, so
other crew reach sign-on by key;
(d) the viewer's own drafts. Each row: form code, heading or record key, due time, surface links. Read under the viewer,
filtered before any limit and count; takes `today`, reads no clock (L-P1-UX-3). Closed to agents in v1.

Surfaces: `GET /forms/my`, `/web/forms/my` (the phone landing page), `tl form my`, the message verb `FORMS`, and a
blocking notice at `due_time` for a `message` distribution (5.6).

### 4.4 On a phone browser

`/web/forms/my` lists the rows of 4.3 as large tap targets; each opens the existing fill page with the template pinned.
A signature field draws on a canvas and uploads a PNG through the existing routes. No service worker or outbox is
added (5.8).

## 5. Completion by message (SMS and chat, on the fakes)

### 5.1 Shape

The runner in `tl_core/forms/runner.py` (built for the terminal: `start`, `step`, `answer`, `skip`, `back`, `review`,
`confirm`) is already a pure state machine over one question at a time. The channel drives it; nothing in the runner
changes. No agent reads or writes anything in a fill: the free-text interpreter of ADR-0037 d3 is not used.

### 5.2 Which templates may go over message (checked at publish, `message_problems(fields)`)

A template may list `message` in `channels` only if: at most `forms.message.max_fields` fields (default 15,
counted before conditions hide any); every question text at most 160 characters; `answer_class` null (`internal`); no required `photo` or
`signature`; every `choice` at most 8 options; no `multi` over 8; at most `forms.message.max_text_fields` (5) `text`
questions; no choice label, help text or question text whose first word, normalised as for opt-outs, is a reserved
word (`STOP`, `CANCEL`, `END`, `QUIT`, `ARRET` and the rest) or a grammar verb. Otherwise it is web-only and a message
`FILL` answers with the web link.

### 5.3 Grammar (deterministic; added to ADR-0037 d2; none collides with a reserved word, tested)

| Message | Meaning |
|---|---|
| `FORMS` | the numbered list of my forms (4.3) that allow message, at most 5 lines |
| `FILL <n>` or `FILL <form code> [<record key>]` or `FILL` after a notice | start a fill; a record key goes through the record's form source as the person |
| an answer | answers the current question (parsed by its kind) |
| `BACK`, `SKIP`, `SAVE` | previous question; skip an optional one; save a server draft (one `SaveFormDraft`, for general forms) and end the fill |
| `NO` | discard the fill (never `CANCEL` or `END`: those are opt-out words) |
| `YES <code>` or the "Send" button | confirm after the review line |

Reserved words always win (ADR-0037 d2): a message whose first word is `STOP`, `CANCEL`, `END`, `QUIT`, `ARRET` and the
rest is an opt-out even inside a fill; the fill is discarded and its answers purged. Every text question carries one help line: "Reply NO to stop this form. A reply that starts with STOP ends all texts." The opt-out
confirmation sent during a fill is a variant of the fixed line that adds "Your form was not sent and its answers are
deleted." `HALT`
interrupts a fill: the stop-work plan takes the session's plan slot and the fill waits, unchanged, until its idle
limit.

### 5.4 State and retention

- `ch_form_fill` (operational, not ledgered, one row per binding): template pin, binding target (command, fixed
  arguments, expected version), runner state, answers, started and touched times, nonce, attempts.
- Answers in it are record text: never in an event, log line, error text, feed card or metric; read only by the fill
  code; purged at `forms.message.idle_minutes` (default 30) of silence, at discard, at opt-out, at confirm, and never
  kept past `channel.retention_days`.
- One fill per binding. A second `FILL` asks to discard the first.

### 5.5 Confirm before write

At the end the person gets one review line and a code:
- `internal` template, review within `forms.message.review_segments` (default 2): the person's own answers, short form
  (`1 yes 2 yes 3 no 4 Bay 3`), then `Reply YES 4821 to send, BACK to change, NO to drop.`
- Longer: `12 answers ready. Reply YES 4821 to send, or check them: <link>`; the link is the signed-in fill page with
  the answers preloaded from the fill row (one use, 10 minutes, ADR-0037 d8 link rules).
- Chat: "Send", "Back", "Drop" buttons; the press id is the keyed code at full length (ADR-0037 d14).

The code is ADR-0037 d5: 4 digits from HMAC-SHA-256 over (binding id, fill id, digest of pin, command and arguments,
nonce), a new nonce per review, 3 wrong attempts void the fill, 10 per binding per day lock replies until a web
sign-in, constant-time compare. P2-FIELD builds only the bare `Y` for `HALT`, so this design's unit U4a builds the
keyed code; the bare `Y` never confirms a form.

On `YES <code>` the server rebuilds the binding as the person (state, expected version, word, hidden check) and runs
the command through the forms seam (`tl_mod_forms.bound.record` for a bound form, `SubmitForm` for a general one) as
`user:<name>`, source `channel:<binding id>`, through the one gated `act_as_person` (ADR-0036 d9). A target that moved
answers `that changed` and re-reviews; a fact is accepted late with the receipt time, an act on a moved target is
refused (ADR-0031 d10).

### 5.6 What may finish by message (assurance tiers, ADR-0037 d8)

| Command | Tier | By message |
|---|---|---|
| `SubmitForm`, `SaveFormDraft` (general forms) | A | yes |
| `RequestPermit` (a raise) | A | yes |
| `SignOnPermit`, `HandBackPermit` | A | yes |
| `SuspendPermit` | A, stop-work | only through `HALT` and its bare `Y` (P2-FIELD) |
| `RecordStep` with evidence | A | later (needs media and the step evidence row; DEFERRED) |
| `RevalidatePermit` | extends validity, so it makes work more permitted | no in v1 (owner question OQ4) |
| `ApprovePermit`, `IssuePermit`, `ResumePermit`, `ClosePermit`, any controller act | B or C | never by message; the notice carries the web link and the person acts signed in |

The closed list lives in core beside the reserved words (`MESSAGE_FILL_COMMANDS`); adding to it is an owner decision.

### 5.7 Thread as the log, notices, relay

- A confirmed fill posts one system line into the record thread (ADR-0037 d17): `Form <code> v<n> sent by <account> via
  sms` and the resulting key. For a general form with no record, the line goes to the new submission's own thread.
- The question and answer messages are control, not discussion: they are not posted to the thread (as `YES` and `HALT`
  are not). The answers live in the typed event, which is the record.
- One notice (ADR-0038 fixed template, class `blocking`): `Throughline: form <code> due <time>. Reply FILL to start.
  <link>` for a message distribution, from one notice source row and a due-time job on an injected clock. No notice
  goes to an approver (they work from the web permit list) or to a permit's crew (a permit has no crew list); a crew
  member is told the key on site and texts `FILL ptw-sign-on <key>`. Quiet hours, caps and the record window apply. Answers never relay (ADR-0038 relay B is for thread messages only).

### 5.8 Offline and store-and-forward

- SMS is store-and-forward at the carrier: a text written without signal leaves when signal returns. The server uses
  the receipt time only (ADR-0031 d17); a late reply past `channel.reply_max_hours` gets one refusal line; a fill idle
  past its limit is gone and the person starts again.
- Chat apps hold an unsent message on the phone the same way.
- The web outbox (service worker, `POST /forms/deliveries`) stays in slice P2-FORMS-SF (Phase 3). Nothing here
  pre-empts it; the fill row's shape (pin, answers, binding) is what the outbox item will carry.

### 5.9 Cost

A 12-question fill is about 26 segments by SMS (prompt and answer each, review, confirm). Every message is metered
(ADR-0037 d13, d16) and counts toward the volume and spend caps; at a hard stop a fill in progress gets one line with the
web link and nothing more. `forms.message.max_fields` bounds the worst case.

## 6. Data model

### 6.1 Records, events, operational tables

| Item | Module | Kind | New or changed |
|---|---|---|---|
| `forms.Template` | forms | record | changed (additive columns): `numbering_code`, `channels`, `package_id`, `package_version`; `form_fields` holds format 3 |
| `forms.Distribution` | forms | record | new; events `Distribution.Issued`, `Distribution.Withdrawn` |
| `forms.Submission` | forms | record | unchanged shape; key segment `{form}` when the lineage has a code |
| `permits.Permit` | permits | record | rewritten (ADR-0034): `permit_type` enum to `permit_kind` code, `kind_package`, `kind_version`; `Permit.Requested` gains `request_pin`, `answers`; new event `Permit.SignedOn`; `Permit.HandedBack` gains `answers` |
| `ch_form_fill` | channel | operational table | new; never in events, archive, lake, feeds or webhooks |
| schema package sections `forms`, `permits.kinds` | schemareg | package data | new sections, checked at publish |

### 6.2 Commands

| Command | Module | Word (table word) | New word? | Proposable | Delegation mark | Tier by message |
|---|---|---|---|---|---|---|
| `DistributeForm`, `WithdrawDistribution` | forms | `forms.distribute` (controller) | yes | no | `excluded:reserved` | never |
| `SignOnPermit` | permits | `permits.signon` (user) | yes | no ("person acts directly") | `excluded:reserved` | A |
| `RequestPermit` (answers, kind) | permits | `permits.request` (user) | no | yes, `propose_permit` (unchanged) | unchanged | A |
| `HandBackPermit` (answers) | permits | `permits.handback` (user) | no | no | unchanged | A |
| `SubmitForm`, `SaveFormDraft` | forms | `forms.submit` (user) | no | `SubmitForm` yes (unchanged) | unchanged | A |
| `DraftFormTemplate` (copy from a package) | forms | `forms.template.edit` | no | no | unchanged | never |
| Package publish with `forms` or `permits.kinds` | schemareg | the registry's words | no | no | unchanged | never |

No command is added for the message fill itself: it ends in one of the commands above.

### 6.3 Read paths

| Read | Word | Agents |
|---|---|---|
| `GET /forms/my`, `/web/forms/my`, `tl form my`, message `FORMS` | `forms.view` | closed (`AGENT_MAY_NOT`) |
| `GET /forms/distributions`, `/forms/distributions/{key}`, `tl form distributions` | `forms.view` | closed |
| `GET /permits/kinds` (the adopted kinds of the project, from the registry) | `permits.view` | allowed (reference data) |
| Existing template and submission reads, with format 3 rendering and lookup display (2.5) | unchanged | unchanged |

### 6.4 Settings (new; project scope, ledgered)

`forms.message.enabled` (false), `forms.message.max_fields` (15), `forms.message.max_text_fields` (5),
`forms.message.idle_minutes` (30),
`forms.message.review_segments` (2). No permit setting changes.

## 7. Confidentiality (designed in; test runs wait for the pre-live checklist, owner 2026-12-19)

Hidden-SQL headroom is about 1,579 bytes if ADR-0041 option A lands (347 today); a row costs about 1,000. This design
adds **zero** `SUBJECT_LINKS` rows and changes no hidden statement.

| Surface | Reads | Check | Hops | Hidden answer |
|---|---|---|---|---|
| Distribution list, detail, my forms (a) | distributions | own record, lowest class, project scope | 0 | n/a; the heading is controller text (runbook rule) |
| My forms (b) step evidence | assignments, travelers | the existing assign and route views under the viewer | 2 (assignment to traveler to item) | row absent |
| My forms (c) permit stages | permits | the existing permit view under the viewer | 1 (permit to IWP) | row absent |
| A submission about a permit stage | submission to permit to IWP | existing rows | 2 | absent |
| A submission whose subject would need 3 hops (a gas test, an assignment, an intake item) | n/a | refused at `SaveFormDraft` and `SubmitForm` by a depth check that reads the `SUBJECT_LINKS` table (changes nothing in it), after the readable check; a test shows no existing form source, seed or demo flow is refused | n/a | refused with `MSG_UNKNOWN` if unreadable, else a fixed `that record cannot be a form's subject` |
| `record` lookup answer | target record | submitter's viewer, then the lowest reader of the submission | 0 extra | refused as an unknown key; display shows `not available` |
| Message `FILL <code> <key>` | record by typed key | bound person's viewer (lowest class if none) | 0 | `unknown_key` line; no fill row, no event |
| Message review line | the fill row | own answers only, `internal` templates only | 0 | n/a |
| Permit request answers, sign-on answers | on the permit stream | the permit's row | 1 | absent with the permit |
| Package templates and kinds | company reference | lowest class; no project text (publish runbook; the reviewer is a controller) | 0 | n/a |
| `ch_form_fill` | operational | the fill code only; never a read route | n/a | n/a |

Hidden equals missing, in words, on every surface: a key the person cannot read, a key that does not exist and an
unknown sender get the same line (`no record <typed key> found for you`), the same status code and length on the web,
and the same count. Walk rows (five readers) are written with each unit and run at the pre-live checklist.

## 8. Reuse versus new, and the migration-free rewrite

| Reused unchanged | Reused with an additive change | New |
|---|---|---|
| `tl_core/forms/runner.py` (the message conversation), `jsonschema.py`, `surveyjs.py`, `registry.py` | `rules.py` (format 3 kinds, `message_problems`, numbering-code check) | `forms.Distribution` and its two commands |
| The form source contract and `bound.record` (the send path for permit stages) | `types.py` constants (format 3, `LOOKUP_TYPES`, message limits): frozen contract, so an owner gate | `my_forms` view and its surfaces |
| `SubmitForm` seam `run_nested_command`, drafts, review, void | `forms.Template` columns; `SubmitForm` passes the `{form}` value | the `forms` and `permits.kinds` package sections and loaders |
| Fill pages, `tl form`, the terminal runner, MCP tools | the permit form source (pins the kind's issue form) | `SignOnPermit`, `Permit.SignedOn`, request and hand-back answers |
| Intake (ADR-0032), QR cards (ADR-0030), Route evidence by code | | `ch_form_fill`, grammar verbs, prompt templates, the keyed confirm code |
| Field channel binding, notices, STOP, `HALT`, thread posts, `act_as_person` (P2-FIELD) | | the definition page |

The rewrite allowed by ADR-0034: the permit type enum, `types.yaml`, `types_table.py`, `TypeRule` and the
`permits.PermitType` template source go; `permit_kind` and the kind pin replace them; fixtures, the seed section and
the event-schema baseline are regenerated once (the compat check records an intended break, an orchestrator item). The
form fixtures move into package sections. No upcaster, no dual read, no compatibility shim.

## 9. Risks

| # | Risk | Answer |
|---|---|---|
| R1 | A worker answers a text question starting with "stop" and opts out of all texts | Stop wins by law and owner decision; publish refuses labels and hints that start with a reserved word; the help line on every text question; the opt-out confirmation names `START`; the web form still works |
| R2 | Pack data drives safety (a kind with no gas test for hot work) | Kinds are published through the registry by a controller, reviewed; the shipped pack is reviewed at gate G2; flags are a closed list; the authority still issues by hand |
| R3 | Inner platform: kinds or forms grow a workflow | No state, guard or stage beyond the closed lists; a new one is code and an ADR (ADR-0081) |
| R4 | A lookup leaks a hidden record | Stores ids only; checked as the lowest reader; refusals use the unknown-key text; display re-checks per reader |
| R5 | Question text carries project text over SMS | Templates are company reference data; the publish runbook and controller review; the 160-character cap; owner gate on the prompt class |
| R6 | Answers sit in an operational table | Purged on idle, discard, opt-out, confirm; never logged; 30-day ceiling; pre-live checklist row |
| R7 | SMS cost of long forms | `max_fields`, metering, caps, hard stop with a web link |
| R8 | Dependency on P2-FIELD (S1 to S4, S6a) merging first | U4 waits; U1 to U3 do not need the channel |
| R9 | The permit rewrite touches a safety module mid-phase | One unit, owner gate G2, demo clauses on both databases, the existing permit tests kept and re-pointed to kinds |
| R10 | Numbering code collides with a record type code | Refused at publish against every `type_code` |

## 10. What NOT to build

- A drag-and-drop designer, Survey Creator, `survey-pdf` or `survey-analytics` (commercial).
- Expressions, computed fields, repeating groups, scripts or URLs in templates.
- A permit state, guard or stage defined in a pack; a Route driving a permit's lifecycle.
- Sign-offs, approvals, issue, resume, close or revalidation by message.
- The free-text interpreter, `propose_command`, photos or signatures over message, media quarantine (ADR-0037 d11,
  later with field F2).
- A web outbox, service worker or device clock as valid time (P2-FORMS-SF, Phase 3).
- A distribution that names a record; distributions to parties or guests; a status page for intake.
- Agent tools that fill, distribute or read my forms.
- Rooms as a place to fill a form (direct messages only).
- Any new `SUBJECT_LINKS` row, `ALSO_SUBJECT_LINKS` row or `OWN_CLASS_TYPES` member.

## 11. Open owner questions (each with a recommended default)

| # | Question | Recommended default |
|---|---|---|
| OQ1 | Accept ADR-0080 (format 3, package forms, distributions, message completion, the form prompt class)? | Yes |
| OQ2 | Accept ADR-0081 (permit kinds as pack data; enum and `types.yaml` removed; `isolation` renamed `loto`)? | Yes |
| OQ3 | Does a crew sign-on by message count toward any permit guard? | No in v1: recorded and shown, guards nothing; a kind flag `sign_on: required_before_work` is a later ADR |
| OQ4 | May a holder revalidate a permit by message? | No in v1 (it extends validity); web only |
| OQ5 | Per-form numbering codes (`P123-JHA-0001`)? | Yes, with type codes refused |
| OQ6 | Who may distribute a form? | A controller (`forms.distribute`) |
| OQ7 | Message limits: 15 fields, at most 5 text questions, 160 characters per question, 30 minutes idle, review in 2 segments | As listed |
| OQ8 | May the review line echo the person's own answers by SMS for `internal` templates? | Yes, within 2 segments; else a link |
