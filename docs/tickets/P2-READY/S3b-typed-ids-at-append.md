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

## Tests (red first)
Use a really RESTRICTED register item against a never-made id, as a viewer without clearance (F7). For each of: proposal
`key`, proposal property value, padded value, value nested ten deep, `propose_action` parameter, `foreman`, CreateItem
`key`, `local_no`, property value, import row, SetPsetValues on a register item, VoidItem reason, quality issue void,
RedoItrs, proposal reject, transmittal void: same answer, same events, both ids. Every command of the module demos still
writes. A whole-value reference still passes. Replay of an old event with an id in its reason works. Each character class;
an emoji with U+FE0F passes. Both databases. Mutants: sentinel, whole-value test dropped, `_ids` list dropped, keys not
walked, append call removed, one unseen range removed.

## Allowed paths
S3's, and `tl_core/typed_ids.py`, `tl_adapters/_unit.py`, `tl_api/errors.py` (one row), `tl_web/pages/step_confirm.py`,
the named test helpers, `packages/tl-core/tests/test_typed_ids.py`, `docs/reports/P2-READY/S3.md` (rewrite, max 60 lines).
Never `tests/confidentiality`: if one of its files writes an id as typed text, give file, line and new text in the report.

## Gate
Touched test files on both databases, `just check`. The full suite on both databases runs on GitHub.
