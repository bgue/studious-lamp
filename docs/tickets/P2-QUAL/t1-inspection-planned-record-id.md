# P2-QUAL t1: `Inspection.Planned` carries `record_id`

- Status: todo. Tier: cheap. review: full. Labels: quality.
- Depends on: nothing. Branch: `p2/qual-t01-planned-record-id` from `p2/qual`. Approver: supervisor.

## Goal
`schema/modules/quality/events.yaml` requires `record_id` in `InspectionPlannedPayload`; `_plan` in
`packages/tl-modules/quality/src/tl_mod_quality/handlers/inspection.py` writes none
(`docs/build-spec/DEFERRED.md`, row "Quality `Inspection.Planned`"). Add it. The midnight punch test named in the
plan is already fixed: do not touch punch files.

## Interfaces
- `create_module_record(uow, cmd, record_type=..., title=..., key=None, extra_events=...)` makes the id itself and
  returns `CommandResult(stream_id, key, version, events)`.
- `append(uow, cmd, stream_id, stream_type, events)` from `handlers/common.py` (already imported) returns a result
  with `new_version` and `events`.

## Context (read these only)
`handlers/inspection.py`, `handlers/common.py`, `packages/tl-modules/quality/tests/test_inspection_commands.py`
(fixture `insp`, `insp.plan`, `insp.rows`), and the DEFERRED row.

## Allowed paths
`handlers/inspection.py`, `tests/test_inspection_commands.py`, `docs/build-spec/DEFERRED.md` (that row only),
`docs/reports/P2-QUAL/t1.md`.

## Steps
1. In `_plan`, call `create_module_record` without `extra_events` and keep the result as `made`.
2. `append` one `Inspection.Planned` on `made.stream_id` with stream type `INSPECTION`: the same silent payload plus
   `"record_id": made.stream_id` first.
3. Return `CommandResult(stream_id=made.stream_id, key=made.key, version=<appended>.new_version,
   events=[*made.events, *<appended>.events])`.
4. Delete the DEFERRED row. Do not edit the webhook scenario.

## Tests to add (supervisor has not run it)
```python
def test_the_planned_event_names_its_record(insp: InspWorld) -> None:
    item = insp.plan()
    row = insp.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Inspection.Planned'", i=item
    )[0]
    payload = row["payload"]
    assert (json.loads(payload) if isinstance(payload, str) else payload)["record_id"] == item
```

## Acceptance
`just gate packages/tl-modules/quality packages/tl-modules/route packages/tl-modules/assign` passes (route creates
inspections through `PlanInspection`); no other test changes. A report per `docs/templates/haiku-report.md`.

## Escalation triggers
Another test pins the event list or the version of a planned inspection and needs a change outside Allowed paths.

## Blocked

## Decision
