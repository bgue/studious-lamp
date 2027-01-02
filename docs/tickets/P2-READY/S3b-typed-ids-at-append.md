# S3b: one check where events are written, instead of one per text field

kind: piece | tier: builder | review: full (security) | Branch `p2/ready-s3` (goes on) | Worktree `/home/user/wt/ready-s3`

## Why
S3 refuses a typed record id field by field. Its security review (changes requested) proved the same question still gets
an answer through every field that was not listed: a proposed `key` or property value, `foreman`, `key` and `local_no` of a
register item, property values and import rows, void and reject reasons, transmittal voids. The rule turns round: an id is
refused everywhere in an event that can be hidden by what it names, unless the field is a reference.

## Read
The S3 spec and report, `tl_core/confidentiality.py` (`SCANNED_STREAM_TYPES`, `payload_record_ids`, `names_hidden_record`),
`tl_core/text.py`, `tl_core/services/proposals.py`, `tl_adapters/_unit.py` (`append`), `tl_adapters/_payload_check.py`, ADR-0016.

## Do
1. **The rule**, pure, in a new `tl_core/typed_ids.py`: `refuse_typed_ids(stream_type, event_type, payload)` walks the
   payload (any depth, dictionary keys too; no depth limit that skips) and raises a `ValueError` subclass with the fixed
   message `MSG_RECORD_ID` and the field name, never the value, when an id-shaped token stands anywhere but as the WHOLE
   value of a reference field. Only for `SCANNED_STREAM_TYPES`, less `core.Thread` (its text tags records by design).
2. **Reference fields**: names that end in `_id` or `_ids`, and a short closed list in the same file for the others
   (`cause_ref`, `record_refs`, `reassigned_from`, `items` ...). Find them by evidence: run the module tests with a
   recording hook, list every (stream type, event type, field) that holds an id, and put that table in the report. A field
   a person types into is never on the list, whatever its name (`location_ref`, `activity_ref`, `source_ref`, `key`,
   `local_no`, `foreman`, property values). A `_id` field that no handler resolves is a finding: report it.
3. **Where**: `BaseUnitOfWork.append`, beside `validate_events`, so nothing is written. Replay, rebuild and reading of old
   events are untouched. Give the error its HTTP answer (422) like the refusals of the models; add the row in
   `tl_api/errors.py` and the same for CLI and MCP if they need one.
4. **Proposals** (`propose`, `propose_for_rule`, `propose_action`): the same walker on the command or the parameters,
   before any lookup, in place of the four field names. `summary` may hold an id only when the command carries it in a
   reference field; for `DispatchFromThread` also the ids found in its `text` (F6). A missing or padded value answers the
   same for a hidden and a never-made id.
5. **Agents' text** (F5): the character rule goes over every string of an agent's command and over the summary. Add U+00AD,
   U+115F, U+1160, U+2065, U+206A to U+206F, U+2800, U+3164, U+FFA0, U+FFF9 to U+FFFB, U+FE00 to U+FE0D, U+E0100 to
   U+E01EF; U+FE0E or U+FE0F passes once, right after a visible character (emoji). Reference fields and keys of people's
   own commands are not touched.
6. Keep S3's field validators: they answer earlier and name the field. `foreman` of `CommitIwpToWeek` also gets the check
   `CreateIwp` has for its foreman. `tl_web/pages/step_confirm.py`: an id in the location shows the id message (F9).
7. Test helpers that build keys with an id (techreg and completions `testing.py` and tests) build them another way.

## Decided after round 1 (ADR-0103 row 16; the table of evidence is in the S3 report on the branch)
a. **Form answers.** `ProposableCommand` gets an optional last field `reference_paths: Callable[[Connection, Command],
   frozenset[str]] | None = None`: dotted paths (`answers.3.value`) the module says are references for THIS command. The
   forms module answers from the named template (questions of kind `record`), never from the value. Unknown template or
   question: no path. `check_lookups` already answers alike for a hidden and a never-made id. The summary may quote them.
b. **Append** does not walk `command` and `parameters` of a `core.Proposal`: `proposals.py` is the only writer of that
   stream and has walked them with (a). A test pins that no other source file appends that stream type.
c. **Never a reference**, whatever the key's name: anything below `psets`, `values`, `inputs`, `parameters`, `answers` (but
   for a), or below a change key `psets.*`.
d. **Per command or event**, not by name alone: `system` is a reference in `AssignMembers`, typed in `RaisePunchItem`;
   `iwp`, `items` of `AddIwpScope`; `targets` of `InvokeAction`; `target`, `goal_ref` of `intent`; `cause_ref` of
   `Step.Added`; `gate_inspections.*`; `trigger` of `SampleSelected`; `checks[].resolve_via[].key`.
e. `Proposal.Failed.error` is the program's text, `result_stream_id` may be `thread:<id>`: both pass.
f. `PostToFeed.post_id` in a proposal is not a reference: an id there is refused.
g. The recording hook is `scratchpad/s3b/hook/s3b_record.py` (the brief gives the path). The recording is done: do not
   repeat it. Use it once at the end only for a module whose tests go red.

## Tests (red first)
Use a really RESTRICTED register item against a never-made id, as a viewer without clearance (F7). For each of: proposal
`key`, proposal property value, padded value, value nested ten deep, `propose_action` parameter, `foreman`, CreateItem
`key`, `local_no`, property value, import row, SetPsetValues on a register item, VoidItem reason, quality issue void,
RedoItrs, proposal reject, transmittal void: same answer, same events, both ids. Every command of the module demos still
writes. A whole-value reference still passes. Replay of an old event with an id in its reason works. Each character class;
an emoji with U+FE0F passes. Both databases. Mutants: sentinel, whole-value test dropped, `_ids` list dropped, keys not
walked, append call removed, one unseen range removed.

## Allowed paths
S3's, and `tl_core/typed_ids.py`, `tl_core/modules.py` (the one field), `tl_mod_forms/module.py` and `lookups.py`, `tl_adapters/_unit.py`, `tl_api/errors.py` (one row), `tl_web/pages/step_confirm.py`,
the named test helpers, `packages/tl-core/tests/test_typed_ids.py`, `docs/reports/P2-READY/S3.md` (rewrite, max 60 lines).
Never `tests/confidentiality`: if one of its files writes an id as typed text, give file, line and new text in the report.

## Gate
Touched test files on both databases, `just check`. The full suite on both databases runs on GitHub.

## Round 3 (security review of 406dad9b5: changes requested)
The rule is right; its list blocks two legal agent acts and has one way round. Probes of the review: `/tmp/claude-0/rev-s3b.gBX6`.
| F | Do |
|---|---|
| F1 HI | `Step.Recorded`: `("proposal", "id")` is a reference (the server stamps it when a person accepts an agent's `RecordStep`). Then look for every other event field that the SERVER fills with an id and that no test of this branch wrote: run the suites below and read every `model`/payload class of the scanned streams |
| F2 HI | `CreateFromFragment.fragment`: in `tl_core/typed_ids.py`, for this command and field only, a canonical fragment (`tl_core.locators.fragment`, parse only) passes with the ids of its path, which count as carried for the summary. Free text in its query stays refused. Do NOT touch `packages/tl-modules/models` or `tl_core/viewer` |
| F3 HI | `numbering` and `options` join the open dictionaries. The rule: inside any open dictionary of a command (`dict[str, Any]`-like field of a command model) nothing is a reference by its name. Add a test that walks every proposable command's model and fails when it holds an open dictionary that is neither in `_TYPED` nor on a short list with a reason |
| F4 MD | Typed message text: `PostThreadMessage.body` and the text of a dispatch from a thread (person or agent) refuse an id, in the handler, with the same message (ADR-0103 row 20). `record_refs`, cards and server lines stay. A message that arrives from outside (SMS, chat bridge) is never refused or lost: it is stored as it came, as today; say so in the report and the docstring |
| F5 MD | `packages/tl-web/tests/test_web_step_confirm_register.py:144-145` use `new_ulid()[-12:]`. The report lists every suite that was run |
| F6 LO | `refuse_record_ids` on the source fields whose text is copied into checked streams: scope item description, document number, crew name, system title, tag title and service, so the author gets the error, not the next person. Only for new text: an unchanged old value never blocks an edit of another field |
| F7 LO | The technical register's import preview marks a row with an id in its text invalid, with its line number, as other invalid rows |
| F8 LO | `goal_ref` leaves the intent list |
| F9 LO | The report says that photo and signature answers are refused in a proposal. `reference_paths` of the forms module answers the same for an unknown template and one the proposer may not read |

Suites, each its own session, SQLite: `packages/tl-mcp/tests`, `packages/tl-modules/models/tests`, route, assign, techreg,
quality, completions, documents, forms, awp, materials, requisitions, engineering tests, `tests/services`, `tests/kit`,
`packages/tl-web/tests/test_web_step_confirm*.py`, `test_web_create*.py`, `test_registers.py`; touched files on Postgres too.
The full run of round 2 is GitHub run 53203452310: read its failed jobs with `gh api` (REST only) when it is done and
account for each in the report. Allowed paths, added: the files named above, the handlers of F4 and F6, and their tests.
Mutants: sentinel, and one per F1 to F4 and F6.

## Round 4 (review of 2b88c5946: 1 HI, 1 MD, 1 LO; no new oracle)
Base 2b88c5946 (p2/register with S4, S7, S9 is merged in). Nothing else changes; the rule stays as it is.

**G1 HI `_OPEN_IN["CreateFromFragment"] = {"target_args"}` is too wide** (round 3's F3 wording caused it).
`target_args` is the body of the command that `target_command` names. Walk it as that command: its own
`_OF` and `_OPEN_IN` rows, `_TYPED` and the `_id`/`_ids` names as usual. An unknown or missing
`target_command`, or a `target_args` that is no mapping: no name in it is a reference, as now. The id
found is returned with the others, so the proposal looks it up with the one answer.
Do not touch `packages/tl-modules/models`. Tests in `packages/tl-mcp/tests`: an agent proposes
`PlanInspection` with a readable `subject_id` and `RaisePunchItem` with `from_record_id`, a person accepts
both; a hidden and a never-made `subject_id` answer alike; an id in a title inside `target_args` is refused;
an unknown `target_command` gives no reference.

**G2 MD an import preview must know the rule.** The validators of F6 raise inside apply, so one cell stops
the whole file with no line number, and `--skip-invalid` does not skip it. Mark the row invalid in the plan,
as F7 did for the register, with the message `<column>: use the record's key, not its address or id`:
- tags: `tl_mod_engineering/imports/diff.plan_import` (tag number, service, and a title when it is typed);
- documents: the plan of `tl doc import` (document number, and any text column its command refuses);
- `tl load` (the legacy loader): its plan says the same rows are invalid, for tags and for documents.
Apply then refuses or, with `--skip-invalid`, skips exactly those rows. Wherever apply catches
`ServiceError` only (legacy load service, documents publish at 476 and 517), a pydantic `ValidationError`
ends as the same clean failure: recorded as the others are, no traceback in the command line.
Tests: for each of the three, a file of three rows with one bad cell: the plan names the line, apply
refuses, `--skip-invalid` writes two.

**G3 LO** `POST /records/{id}/thread/preview`: a text with an id answers 422 as the dispatch does.

Gate: the new tests and the whole suites of tl-mcp, engineering, documents, `tests/` of the loader,
`test_typed_ids.py`, models (unchanged and green), on SQLite; the new tests on Postgres; `just check`.
