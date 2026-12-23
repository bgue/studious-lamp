# tl-mod-forms

Forms (ADR-0031, ADR-0032, ADR-0080; `docs/build-spec/module-designs/site-forms.md`): templates, submissions with drafts,
distributions (asking people for a form) and intake codes. Five record types (`forms.Template`, `forms.Submission`,
`forms.Distribution`, `forms.IntakeCode`, `forms.IntakeItem`) with tables `cur_forms_*`, and one operational table,
`forms_intake_body`, that no event produces. Seventeen commands. How people use it: the
[forms runbook](../../../docs/runbooks/forms.md).

## What it does

A template is company-wide and its questions are checked again at publish. A submission belongs to a project and takes its
number when it is submitted; a draft is its author's alone until then. A reviewer (never the author) accepts, returns or
voids it. A record that offers a form (an inspection, a permit stage) sends the answers through its own command, in one unit
of work. An agent may only propose a submission. A controller distributes a form to an audience on a cadence, and each
person sees what is due from them.

| Feature | Rule |
|---|---|
| Format 3 | question kinds `record` (a lookup of one of `tl_core.forms.types.LOOKUP_TYPES`), `signature`, `time`; `numbering_code` (2 to 4 capitals, keys `P200-PSC-0001`; a record type code is refused); `channels` `web` and `message` |
| Package forms | a schema package section `forms` is written as Published templates at publish; the template commands refuse to change one (`package form: copy it to a new form code to change it`) |
| Stage forms | a form code a permit kind names for a stage is not a general form: distribute, draft and submit refuse it (`this form belongs to a record's own step`) |
| Lookups | checked at `SubmitForm`, as the submitter and as the lowest reader of the submission; an unreadable target displays `not available` |
| Signature | one PNG (1 MiB at most) held by the submitter's upload and claimed into a file of the submission at `SubmitForm`; only the web page wires the store, so the JSON API and the terminal refuse a signature answer |
| Due notice | `due_notice.run_due(open_uow, env, now)` sends one `notice.form_due` per person and period; **no scheduler calls it** |

## Surfaces

| Surface | Where |
|---|---|
| CLI | `tl form` (`ls`, `show`, `publish`, `fill`, `submit`, `drafts`, `my`, `distribute`, `distributions`, `review`, `for`, `record`; `for` and `record` take `--stage sign_on` or `hand_back`); `tl intake` (`code issue`, `revoke`, `ls`; `ls`, `show`, `accept`, `reject`, `purge`); `tl report form-submissions`, `form-templates` |
| Terminal | palette `forms` (submissions, templates, runner) and `intake` |
| Web | `/web/forms`, `/web/forms/my` (phone landing page), `/web/forms/define` (paste a template as JSON, check, save, publish), `/web/forms/t/<template id>` (`?subject=<key>`), `/web/forms/for/<key>` (`?stage=`), `/web/forms/done/<key>` |
| API (reads) | `/forms/templates`, `/forms/templates/{key}/versions/{version}`, `/forms/for/{key}`, `/forms/submissions[/{key}]`, `/forms/my`, `/forms/distributions[/{key}]`, `/forms/intake/{codes,items}` |
| MCP | `list_form_templates`, `get_form`, `list_form_submissions`, `get_form_submission`, `propose_form_submission` |
| Text and chat | `message_catalog.py` is the forms side of the message fill; the verbs are in the [channel README](../channel/README.md). No server process receives messages yet |
| Scan card | an inspection or a permit that offers a form links to `/web/forms/for/<key>` |

`my forms` (`my_forms.py`) is, in order: the distributions that ask the person and are not yet submitted this period, the
rows of each registered form source (permit sign-on and hand-back, route step evidence; kind `step`), then their own drafts.
The day and the shift are worked out from UTC (see Known limits in the runbook). Forms imports no permits, assign or route
code: a source joins through the `throughline.form_sources` entry point and optional methods (`my_rows`, `claims_form`,
`message_entry`, `raise_binding`, `stage_binding`).

## Who reads what (P2-FORMS CR1)

One `confidential` source (`confidential.py`) classes a submission by its `answer_class` (null is `internal`). The subject
rows in `tl_core.confidentiality` hide a submission when its subject is hidden and an intake item when its code's context
is (two hops; a chain deeper than that stops). `OWN_CLASS_TYPES` makes the submission's own class count even when its
subject is readable. A draft (`submitted_on` null, kept or discarded) is read by its author alone; after `SubmitForm` the
class rules govern. A proposal naming a template whose class the viewer may not read is absent for them, and a draft makes
no feed card. An intake code or item with no context is not hidden by this module (S7c and T03 guard those reads).

## Commands (`module.py` `FORMS_COMMANDS`)

| Command | Word (table word) | Does |
|---|---|---|
| `DraftFormTemplate` | `forms.template.edit` (user) | company scope; a Draft, key `TPL-0001`; the field list must be clean |
| `EditFormTemplate` | `forms.template.edit` | Draft only; `title`, `fields`, `answer_class`, `intake`, `purpose`, `accepts_as` |
| `PublishFormTemplate` | `forms.template.publish` (controller) | Draft to Published; questions checked again; public needs `intake_problems` clean; sets `content_hash`, `published_on` |
| `ReviseFormTemplate` | `forms.template.edit` | Published or Retired to a new Draft, version n+1; one open Draft per lineage |
| `RetireFormTemplate` | `forms.template.publish` | Published or Draft to Retired |
| `SaveFormDraft` | `forms.submit` (user), offline draft | `template_id` starts a draft, `draft_id` continues it; answers may be partial |
| `DiscardFormDraft` | `forms.submit` | the author's own Draft; takes no number |
| `SubmitForm` | `forms.submit`, offline draft; the proposable row `propose_form_submission` | complete answers; takes the number |
| `AcceptFormSubmission` | `forms.review` (controller) | Submitted only; never the author |
| `ReturnFormSubmission` | `forms.review` | as Accept; `note` required |
| `VoidFormSubmission` | `forms.void` (controller) | Submitted, Accepted or Returned; also `Record.Voided` on the envelope |
| `DistributeForm` | `forms.distribute` (controller) | project scope, key `P123-FDS-0001`; audience of 1 to 20 `role:`, `word:` or `account:` entries; cadence `once`, `daily` or `each_shift`; names no record |
| `WithdrawDistribution` | `forms.distribute` | Active to Withdrawn |
| `IssueIntakeCode` | `forms.intake.issue` (controller) | project scope; takes `code_hash`, never a code; a Published public template (version and hash pinned); optional readable `context_id`; `heading` 1-60; `expires_on` today to today + `forms.intake.code_max_days` |
| `RevokeIntakeCode` | `forms.intake.issue` | Active only; `reason` |
| `AcceptIntakeItem` | `forms.intake.review` (controller) | Pending only; runs `command_type` (in the template's `accepts_as`, a module proposable) with the controller's `command_args` as the controller, then `IntakeItem.Accepted`, the `accept` move, body delete, `IntakeItem.Purged`; one unit |
| `RejectIntakeItem` | `forms.intake.review` | Pending only; `reason` of `spam`, `duplicate`, `not_ours`, `unclear`; the body stays for retention |

None of the six from `DistributeForm` down is proposable (`tests/tools/proposable_exclusions.toml`, `person acts directly`).

Generic commands: none on a template; on a submission `SetPsetValues`, `AddLink`, `AttachFile` and the link life, only
once it is submitted (`guards.submitted_or_later`).

## Messages (`errors.py`; each is a fixed text, none carries an answer)

| Constant | Text |
|---|---|
| `MSG_UNKNOWN` | no record with that id (absent, hidden, other project, another author's draft) |
| `MSG_PROJECT` | a form is filled in a project |
| `MSG_STALE` | the record changed since it was read |
| `MSG_DRAFT_SAVES` | the draft was saved as often as it may be; submit it or discard it |
| `MSG_SELF_REVIEW` | the person who filled a form may not review it |
| `MSG_NOT_FILLABLE` / `MSG_NOT_PUBLISHED` | bound or public template / template not published |
| `MSG_CODE_TAKEN` | that code is already in use (a second issue of the same hash) |
| `MSG_NOT_INTAKE` | that template is not open to public intake (not public, or bound) |
| `MSG_EXPIRY` | the expiry is in the past or beyond the days a code may last |
| `MSG_NOT_ACCEPTED_AS` | that template does not accept an item as that command |
| `MSG_ONE_DRAFT` | that template already has a version in draft |
| `FormAnswersError`, `FormTemplateError` | the rules' problem texts, joined (field ids, never an answer value) |

## Decisions applied (P2-FORMS; code comments cite these numbers)

- D6: the number is taken at submit. A first save appends `Record.Created` with `key: null`; `SubmitForm` allocates. A
  resubmit keeps its number. D7: a template is company scope, a submission project scope.
- D8: the nested seam runs only module `ProposableCommand`s. D9: one record per template version; revise makes a Draft.
- D10: `SaveFormDraft` and `SubmitForm` take general, Published templates; a draft finishes after Retired.
- D11: refusals go scope, subject (hidden looks absent), the actor's own submission and state, template, version, save
  bound, answers.
- D15, D16: intake codes come from `tl_core.qr.codes`; the server takes only `code_hash`.
- D17, D18: accept runs the controller's own `command_args` as the controller, never the staged body; it deletes the
  body row and appends `IntakeItem.Purged` in the same unit. Reject keeps the body until the purge.

## Intake

Signed-in intake is `tl intake`, `/forms/intake/` and the terminal Intake log. The code is made by the CLI, only its hash is
sent, and it is printed once. An agent is refused. The public `/i/<code>` route is not built.
