# PV2 the wrong module payloads   kind: piece   review: full   base: p2/qual (after PV1)   branch: p2/tools-pv2

PV1 found 33 module payloads that lack a slot their own catalog entry requires (`tests/tools/payload_known.toml`, `why` starting "payload wrong"). The webhook body and every outside reader get less than the catalog promises. This piece
sends the slots. It changes no schema, no projector and no reader.

## Do
1. **quality** (`handlers/inspection.py`, `punch.py`, `checklist.py`) and **forms** (`handlers/submission.py`, `review.py`, `template.py`, `distribution.py`, `intake.py`): each event the list names carries `record_id`, the id of its own stream.
   - An event on an existing record: put the id in the payload where it is built, once for each shared helper (`punch.py` and `checklist.py` have one), not at each caller.
   - A create: `create_module_record` makes the id, so create first and then `append` the module event with `made.stream_id`, as `_plan` in `handlers/inspection.py` does since t1. Same events, same order, same versions, same unit of work; the
     returned `CommandResult` keeps both lists of events and the last version. Three or more creates in one module: one private helper there. No change to `tl_core`.
   - Where the handler mints the id itself (`submission.py`), use that id.
2. **channel** (`handlers/proof.py`, `record_send`): `Channel.MessageSent` carries `status`. Take the value from what the adapter returned, as the other writer of the event does; `sent` only when that is what happened.
3. Remove each fixed entry from `tests/tools/payload_known.toml`, `Inspection.Planned` (t1) included. An entry that stays because a raw test fixture also writes it: fix the fixture when it is in the module's own tests, else keep it with
   the verdict "test fixture raw".
4. One test for each module: every event type of its `events.yaml` that a command writes names its own stream in `record_id` (walk the ledger after the module's own scenario; a table of commands, not 30 tests).

## Must hold
- An old event without `record_id` still projects: no projector or reader starts to need the slot. Test: rebuild from a ledger that holds one old-form event of each module.
- A create stays one unit of work: a refused module event leaves no record behind (test for one create of each module).
- Hidden records: `record_id` goes into no reply, notice or feed text that did not carry it; quality's and forms' events stay `feed_policy: none`. Say in the report who reads these payloads (webhooks, projectors) and that the class filter in
  front of webhooks is unchanged.
- Recorded values in tests may gain `record_id` and nothing else; list each in the report. Pins, baselines and the viewers' code are not touched. A pinned value that would have to move: stop and report.

## Not here (needs the owner: event schema)
`IntakeCode.Issued` with no context sends null for `context_id` and `context_type`; `Link.*` send `link_id` and `note` that the class does not declare. They stay in the list as "schema wrong".

## Rules
Allowed paths: the handlers named above, the tests of the three modules, `tests/tools/payload_known.toml`, recorded test values, the report. Gate: `just check`, `just pins`; `just gate` quality, forms, channel, route, assign, tests/webhooks,
tests/tools (never `-n 2`), tests/confidentiality; `just gate-pg` quality, forms, channel, one task each. `TL_GATE_PART_CAP=7000`. Mutants: sentinel plus 3 (one shared helper drops the id; one create uses another id; `status` fixed).
Report `docs/reports/P2-TOOLS/PV2.md`, <= 60 lines, deviations first.
