# P2-TOOLS-PV2: module events carry the slots their catalog entry requires

Deviations: (1) `tl_mod_forms/intake.py` (the retention purge, outside `handlers/`) also writes
`IntakeItem.Purged` and now sends `record_id`; (2) the create helper `create_with_event` lives in
`quality/handlers/punch.py` and `forms/handlers/template.py` (both named handlers), not in
`handlers/common.py`, which the spec does not name; (3) `Channel.MessageSent.status` is the literal
`sent`: `SendReceipt` has no status field, and both callers reach `record_send` only after the
adapter accepted the message (the other writer, `notify.send.settle`, does the same on `ok`).

## What changed
- quality (`inspection.py`, `punch.py`, `checklist.py`) and forms (`submission.py`, `review.py`,
  `template.py`, `distribution.py`, `intake.py`): every event names its own stream in `record_id`.
  A `create_module_record` create now appends the module event after the record (same events,
  order, versions, unit of work). Forms paths that mint the id put it in the one append.
- channel `proof.py`: `status` on the proof send and the told change.
- `payload_known.toml`: 31 entries removed (`Inspection.Planned` was already gone). `IntakeCode.Issued`
  `record_id` stays as "test fixture raw": `tl_testkit/forms/forms_world.py` `stage_code` omits it.
- Not done (event schema, owner): `IntakeCode.Issued` null `context_id`/`context_type`, `Link.*`.

## Who reads these payloads
- Webhooks: the body now holds `record_id`, the event's own stream. Which events a subscription
  owner gets is still decided per stream by the class filter; `PAYLOAD_REFS` is unchanged.
- Projectors: none reads `record_id` of these types; an old event without it projects as before.
- Feed, notices: quality and forms events stay `feed_policy: none`; no text gained anything.
- Command results and event reads: the payload now repeats the `stream_id` they already carried.

## Recorded values changed (`record_id`, `status` only)
- `forms/tests/test_distribution_commands.py`: the Issued payload and the Withdrawn payload.
- `forms/tests/test_intake_purge.py`: the key set of the Purged payload.
- `channel/tests/test_review_fixes.py`: the raw `MessageSent` fixture sends `status`.
- No pin, baseline, schema, projector or viewer file is touched.

## Tests added
`quality/tests/test_event_record_id.py`, `forms/tests/test_event_record_id.py`,
`channel/tests/test_event_status.py`: each command's events name their stream (every declared type
except `IntakeItem.Received`, which no command writes), channel sends say `sent`, a refused module
event leaves no record, an old-form event of each module survives a rebuild.

## Mutation (the three new files; baseline 15 passed)
Sentinel (quality create helper raises): killed. `_step` drops the id: killed (also by the
ratchet). Forms create helper writes another id: killed. `status` changed: killed. 3/3.

## Gates (`TL_GATE_PART_CAP=7000`)
- At `0dbf4c8da`: `just check` rc 0;
  `just pins` 248 passed (hidden-SQL headroom warns at 1403 bytes; no SQL changed).
- `gate-pg`: forms 941 passed; quality 426 passed; channel 411 passed, 1 skipped.
- `gate` quality, forms, channel, route, assign, tests/webhooks, tests/tools at `28e4ccc70`: 1758
  passed, 3 failed plus one ratchet line; the four were the test values above, fixed in
  `0dbf4c8da` and rerun green by the forms and channel `gate-pg` (both adapters).
- `gate` tests/confidentiality, five parts: 649 passed, 4 xfailed.
- Extra: the tl-core and tl-web test files that name these events, 363 passed.
