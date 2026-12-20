# ADR-0080 — Site forms: format 3, package forms, distributions, and completion by message

Status: accepted (owner defaults, 2026-12-20)
Date: 2026-12-19
Deciders: orchestrator (draft by the site-forms design); the owner decides. A change to the frozen forms contract
(`tl_core/forms/types.py`), a schema change (module `forms`, two package sections), new access words and settings, a
numbering pattern, a new fixed-template class over the field channel and a confirm path that runs as a person: human
gates (§25.5), a security review and APPROVALS lines before each merge.
Brief sections: §9 M3 and M5, §16, §18.12, §20, §22, §22.9, §25.5. Builds on ADR-0016, ADR-0030, ADR-0031 (decision 3
asks for a new ADR for any format change), ADR-0032, ADR-0034, ADR-0035 to ADR-0038, ADR-0040, ADR-0041.
Design: `docs/build-spec/module-designs/site-forms.md`. Plan: `docs/tickets/P2-SITEFORMS/README.md`.

## Context
The owner asked (2026-12-19): "We should have a generic forms module for permits and other site forms - define on one
side, publish (including mobile / message completion) on the other." The forms engine of ADR-0031 is built (templates,
versions, `form_code`, submissions, drafts, form sources, fill pages, terminal runner, intake). Missing: lookups,
signatures and per-form numbering in a template; forms shipped in packages; a way to say who gets a general form; and
any way to fill a form by text or chat. The field channel (ADR-0035 to ADR-0038) gives binding, notices, `STOP`,
`HALT`, the thread as log and `act_as_person`; it confirms nothing but a stop-work in its first slice.

## Decision
1. **Format 3 is format 2 plus kinds `record`, `signature`, `time` and keys `lookup`, `numbering_code`, `channels`.**
   Nothing else: no expressions, computed values, repeating groups, HTML, URLs or scripts. `lookup` names a record type
   from a closed list in core (`LOOKUP_TYPES`); extending the list is an ADR.
2. **A lookup stores an id and is checked as the lowest reader of the submission.** At submit the target must be
   readable by the submitter and by the lowest viewer who reads the submission; any failure is refused with the
   unknown-key text. No text of the target is copied. Display re-checks under each reader and shows one fixed text,
   `not available`, for voided, retired and hidden targets. A lookup is never a subject.
3. **A signature is a drawn image, an attachment, and grants nothing** (ADR-0031 decision 12 stands). It is filled on
   the web only; a template with a required signature cannot list `message`.
4. **Package forms.** A schema package may hold a `forms` section. At package publish the registry's loader writes each
   form as a Published `forms.Template` with `package_id` and `package_version`, in the publish unit of work. Template
   commands refuse a package template; a company changes one by copying it to a new lineage with a new `form_code`.
   `form_code` stays unique per company across both.
5. **A distribution names no record.** `forms.Distribution` (project scope, no subject, lowest class) holds a form
   code, a version policy, an audience (a closed list of role, word and account entries, resolved at read time), a
   cadence (`once`, `daily`, `each_shift`), a due time and surfaces. Commands `DistributeForm` and
   `WithdrawDistribution` under the new controller word `forms.distribute`. A form about a record reaches people only
   through that record (form source, Route step, QR card, intake code). No `SUBJECT_LINKS` row is added by this ADR.
6. **Per-form numbering.** A lineage with `numbering_code` (2 to 4 capitals) numbers its submissions
   `{project}-{form}-{seq:4}`, one gap-free counter per project and code, through the allocator's existing extra
   segment. A code equal to any `type_code` of the numbering patterns is refused at publish.
7. **A form prompt is a new fixed-template class** (amends ADR-0038 decision 1). Its only variable parts are the
   question text of a Published template whose `channels` holds `message`, the question's position, and the reply
   words; plus the record key and link as in every template. A template may hold `message` only if it passes
   `message_problems` at publish: at most `forms.message.max_fields` fields, each text at most 160 characters,
   `answer_class` `internal`, no required photo or signature, choices at most 8, at most
   `forms.message.max_text_fields` text questions, and no choice label, help or question text whose first word is a
   reserved word or a grammar verb. Every text question carries a help line about `NO` and `STOP`.
8. **A message fill is the pure runner of `tl_core/forms/runner.py` driven by deterministic grammar** (amends ADR-0037
   decision 2): verbs `FORMS`, `FILL`, `BACK`, `SKIP`, `SAVE`, `NO`, and `YES <code>`. No agent reads or writes a fill.
   Reserved opt-out words win inside a fill and discard it, and the opt-out line says the
   form was not sent and its answers are deleted; `HALT` interrupts it. Fill state is one operational row per
   binding (`ch_form_fill`), never in the ledger, purged at idle (`forms.message.idle_minutes`), discard, opt-out and
   confirm, and never kept past `channel.retention_days`.
9. **Confirm before write uses the keyed code of ADR-0037 decision 5 over a form plan.** The code is HMAC over the
   binding id, the fill id, a digest of the template pin, command and arguments, and a nonce; the attempt caps and the
   daily lock of decision 5 apply; chat uses the press of decision 14. The bare `Y` of decision 9 never confirms a form.
   On confirm the server rebuilds the binding as the person and runs the command through `act_as_person` (ADR-0036
   decision 9), source `channel:<binding id>`. Only commands in the closed core list `MESSAGE_FILL_COMMANDS` may end a
   fill: `SubmitForm`, `SaveFormDraft`, `RequestPermit`, `SignOnPermit`, `HandBackPermit`. Sign-offs and every
   controller act stay off the channel (ADR-0037 decision 8, tiers B and C).
10. **The thread is the log.** A confirmed fill posts one system line in the record's thread (ADR-0037 decision 17);
    questions and answers are control and are not posted; the answers are in the typed event. Answers never relay. One notice
    template is added ("form due" for a message distribution, one source row and a due-time job); no notice goes to an
    approver or to a permit's crew.
11. **The review line may echo the person's own answers** for an `internal` template within
    `forms.message.review_segments`; otherwise it sends a count and a one-use signed-in link.
12. **Offline is the carrier's queue.** Receipt time governs (ADR-0031 decision 17). No outbox is added here; the
    phone outbox stays in P2-FORMS-SF.

## Consequences
- Contracts changed: `tl_core/forms/types.py` and `rules.py` (format 3, `LOOKUP_TYPES`, `message_problems`); module
  `forms`: `Template` columns `numbering_code`, `channels`, `package_id`, `package_version`; record type
  `forms.Distribution` with events `Distribution.Issued` and `.Withdrawn`; numbering pattern rows for `forms.Submission`
  with `{form}` and for `forms.Distribution` (`FDS`); word `forms.distribute` (controller); settings
  `forms.message.enabled` (off), `.max_fields` (15), `.max_text_fields` (5), `.idle_minutes` (30), `.review_segments` (2); the schema package
  section `forms` and its loader; channel: table `ch_form_fill`, grammar verbs, the prompt template class, the keyed
  confirm over a form plan, `MESSAGE_FILL_COMMANDS`. No `SUBJECT_LINKS`, `ALSO_SUBJECT_LINKS` or `OWN_CLASS_TYPES` change.
- Amends: ADR-0031 decision 3 (format), ADR-0037 decision 2 (verbs) and decision 5 (a form plan), ADR-0038 decision 1
  (the prompt class). The orchestrator writes a dated amendment line in each in the G0 acceptance commit.
- Offline classes: `forms.Distribution` `none`.
- Gates: core interface (format 3); schema merge (forms, package sections); words and settings; numbering; the
  template class against the content rule; security review of the fill path, the confirm code and the lookup check;
  spend (message volume).

## Alternatives considered
| Option | Why not |
|---|---|
| Fill a form by message through the free-text interpreter and proposals | Puts an agent between a person and a safety record; a runner already exists and needs no agent |
| Save a server draft after every message | One ledger event per answer; drafts are bounded at 50 saves and answers would become permanent before the person confirms |
| Distribution with a context record | Needs a `SUBJECT_LINKS` row (about 1,000 of 1,579 spare bytes) and duplicates the record's own form path |
| Copy lookup text into answers | A copied text outlives the target's class change (L-P2-MOD3-4) |
| Use the bare `Y` to confirm a form | No nonce; the field plan allows it only for one stop-work plan |
| A drag-and-drop designer | The good one is commercial (Survey Creator); YAML with a preview covers authors who build packs |
| One counter for every form (`FRM`) only | The owner asked for a numbering code per form |
