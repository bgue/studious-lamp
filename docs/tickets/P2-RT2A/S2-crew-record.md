# S2 crews: `assign.Crew`, members and foreman by date, on the module kit

kind: piece | review: full | Branch `p2/register-rt2a-s2` off `p2/register` | Worktree `/home/user/wt/rt2a-s2` | Stop: 380 production lines
Gates: owner class (schema, record type, numbering, access word; ADR-0070 d1). Do not record an approval.
Plan: `README.md` "Re-plan r2". Contract: ADR-0070 d1; design section 2.1; defaults 1, 2. Runs beside S1 (no shared file).

## Goal
A controller forms a crew, changes its members and foreman and disbands it. Lists, record page, CLI, API, terminal and
web come from the kit. No assignment names a crew yet (S3).

## Pattern
The quality module mixes a kit record with hand-written code: copy that wiring (`schema/modules/quality/kit.yaml`,
`tl_mod_quality/module.py`, `KIT=` in its `ModuleSpec`). Grammar: `docs/build-spec/module-kit.md`.

## Declare
- LinkML `schema/modules/assign/crew.yaml`: `Crew` (`scope`, `trade` optional 1..40, `last_seq`; table `cur_assign_crew`),
  rows `cur_assign_crew_member` and `cur_assign_crew_foreman` (`crew_id`, `account` actor text, `from_day`, `to_day` empty
  while open). Title is the name (1..80).
- Events (`feed_policy: none`): `Crew.Formed {record_id, name, trade}`, `Crew.MemberAdded {account_id, from_day}`,
  `Crew.MemberEnded {account_id, to_day}`, `Crew.ForemanSet {account_id, from_day}`, `Crew.Disbanded {to_day}` (today, stamped by the hook). Forming appends
  Formed, one MemberAdded per member and ForemanSet in one unit (`Step.more_events`). Custom events for the row updates.
- `kit.yaml`: record `Crew`, slug `crews`, `view_word: assign.view`, `agent_read: false` (S7 turns it on), `export: none`,
  `hidden: {open: "a crew names no subject and is at the lowest class (ADR-0070 d1)"}`, `closed: [Disbanded]`, children
  members and foreman with their dates. `delegation: excluded:reserved`, no `propose_tool`.
- Workflow `schema/fixtures/workflows/assign-crew.yaml`: Active, Disbanded (final). Numbering `CRW`, gap-free, as `ASG`.
- **The kit drops a module's whole CLI group when a verb exists twice** (`kit_group`, only a log line). The hand-written `tl assign show` collides
  with the kit's: rename it `show-assignment` in `assign/cli.py`, its tests and documents. Test: `tl assign list`, `form-crew` (or the verb the kit
  gives) and `show CRW-..` exist, and so do `ls`, `show-assignment`, `today`.
- Word `assign.crew.manage: controller`. Proposal exclusions, `POLICY_EVENT_TYPES`, webhook scenario row, offline `none`.
- Commands: `FormCrew {name, trade?, members, foreman, from_day?}`, `AddCrewMember {crew, member, from_day?}`,
  `EndCrewMember {crew, member, to_day?}`, `SetForeman {crew, member, from_day?}`, `DisbandCrew {crew}`.
  `members` is text, `user:<name>` one per line or comma separated, duplicates once. Days default to today.

## Rules and exact texts (`hooks.py`)
"Today" is `sitetime.site_day(conn, scope, utcnow())`, never a body value or the device.
| Case | Text |
|---|---|
| member or foreman not an active person account written `user:<name>` (agent, sim, unknown, company) | `no such account` |
| a live (Active) crew of the project has the name | `a crew of this project already has that name` |
| `from_day` or `to_day` before today, or not a calendar date | `a crew change cannot be dated before today` |
| foreman not a member on that day | `the foreman must be a member of the crew` |
| adding who is already a member on or after that day | `that person is already in the crew` |
| ending who is not a member, or `to_day` before their `from_day` | `that person is not in the crew on that day` |
| ending the foreman | `set another foreman first` |
| more than 50 current members, or an empty list | `a crew has 1 to 50 members` |
| any act on a disbanded crew | the kit's closed text |
- `to_day` is the last day in the crew. `SetForeman` ends the earlier foreman span the day before `from_day` (a span that
  ends before it starts is empty). At most one foreman on any day.
- `SetForeman` also drops foreman spans that start on or after `from_day`; the new foreman's member span must be open-ended.
  `EndCrewMember` is refused (`set another foreman first`) if the person is foreman on any day after `to_day`.
- `DisbandCrew` ends every open span today, empties the spans that start later and never looks at assignments (refusing would tell of hidden ones).
- No past day ever changes: a test reads the members of a past day before and after every command.

## Tests
Kit suite (`kit_tests`, a `KitCase` in `assign/testing.py` or `crew_testing.py`); `tests/test_crew.py`: each row of the
table; the projection rebuild; a planner (user) refused at all five; an agent account refused; two forms of one name;
generic link, upload, attach, update, pset and transition on a crew refused. Both databases.

## Mutants (sentinel plus 5)
Past day accepted; agent member accepted; disbanded name counted as live (or live ignored); foreman not checked for
membership; `SetForeman` leaves a later foreman span standing.

## Gates (one at a time in this worktree)
`just gen`; `uv run python -m tl_api.openapi` (baseline is the owner's); `just check`; `just gate
packages/tl-modules/assign/tests packages/tl-core/tests/auth tests/services packages/tl-cli/tests/test_module_cli_groups.py`;
`just pins` (use `just pins-update` for derived pins and paste the permission delta); `just gate-pg` on your test files.

## Allowed paths
`schema/modules/assign/**`; the workflow, `patterns.yaml`, `access-words.yaml`; `packages/tl-modules/assign/**` except
`handlers/{offer,life,confirm}.py`, `step_guard.py`, `errors.py` and `pyproject.toml` (S1 has them; new texts go in `crew_errors.py`); generated output; `feed/cards.py` (the event names);
`tl_testkit/webhooks/scenario.py`; `tests/tools/proposable_exclusions.toml`; pins and snapshots `just pins` names;
`docs/reference/openapi.json`; `docs/reports/P2-RT2A/S2.md`. Not: `AGENTS.md`, `DEFERRED.md`, route, techreg, viewers.

## Stop (report Blocked)
The kit cannot express a command without a grammar change (say which; a custom command is allowed); a `SUBJECT_LINKS`
row or a confidential source seems needed; a kit file in `tl_core` would change.
