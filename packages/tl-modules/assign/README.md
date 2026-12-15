# tl-mod-assign

Purpose: assignments of work to people (ADR-0040, P2-RT1). One record type, `assign.Assignment` (`P123-ASG-0001`): an offer of
lines (steps of one traveler, or plain work) to one person for a window, accepted, done and confirmed. This piece (S2) holds
the schema, the projector and the module spec; the commands are S3's.

## Files
- Schema: `schema/modules/assign/` (`module.yaml`, `assignment.yaml`, `events.yaml`); workflow
  `schema/fixtures/workflows/assign-assignment.yaml`; numbering block `ASG` in `schema/fixtures/numbering/patterns.yaml`;
  the four `assign.*` words in `schema/settings/access-words.yaml`.
- `tl_mod_assign.module:spec` (entry point `throughline.modules`): `ASSIGN_COMMANDS = ()` (S3 fills it), `projectors()`.
- `projectors/__init__.py`: `AssignmentProjector` (handles `Assignment.*`).
- `names.py`: type, table, event, state and word constants.

## Tables (generated; never hand-write DDL, use `ddl_for`)
- `cur_assign_assignment` (record row): traveler, assignee, window, place, the accept, done and confirm stamps.
- `cur_assign_assignment_line` (projection, not a record): one row per assignment and line number.
