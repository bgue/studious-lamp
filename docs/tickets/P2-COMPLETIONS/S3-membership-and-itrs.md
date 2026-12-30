# S3 membership and ITR generation: `AssignMembers`, `RemoveMembers`, `GenerateItrs`

kind: piece | review: full (security-relevant) | Branch: `p2/register-comp-s3` | Depends on: S1, S2, T1 merged |
Stop: 250 production lines (YAML declarations and generated files not counted)
Gates: owner class (commands, access words asked, agent proposal tool). Pending; do not record approval.
Plan: `README.md`, "Re-plan r1". Contract: ADR-0090 d4, d9, d10, d11. Line numbers below are at `75731267d`.

## Goal
Tags join and leave a subsystem through completions only, and every member tag with an ITR route gets its traveler.

## Commands (`kit.yaml`, all `custom: System`, `target: system` (a record input), no `event`; handlers by hand)
| Command | Other inputs | Word | Delegation, proposal |
|---|---|---|---|
| `AssignMembers` | `tags` (text, max 4000, required) | `completions.system.edit` | `eligible`, `propose_members` |
| `RemoveMembers` | `tags` (same), `reason` (line, max 300, required) | `completions.system.edit` | `excluded:reserved` |
| `GenerateItrs` | none | `completions.system.edit` AND `route.traveler.create` | `excluded:reserved` |
- `tags` is tag numbers, one per line or comma separated; trimmed, blanks dropped, repeats taken once, order kept.
- `expected_version` of the target, when given, must be the system's version. No command writes to the system stream:
  the answer is `CommandResult(stream_id=system, key=its key, version=its version, events=the link or traveler events)`.
- The word of the row is asked by the dispatcher (`auth/module_roles.py:436` `require_command_access`). The second
  word of `GenerateItrs` is asked in the handler before any member is read, as
  `tl_mod_techreg/handlers/travelers.py:153` does. ADR-0090 d10 lifts the route word for the turnover traveler only.
- `AssignMembers` and `RemoveMembers` ask no engineering word (`links.py:275`, `:478`: `by_module` skips the generic
  command and module role checks). This is ADR-0090 d4; keep it and say it in the module README.
- `eligible` is what the kit needs for a proposal tool (`kit/module.py:105`), as S2 did for `CreateSystem` (Q28). A
  proposal is run by the accepting person, under that person's words and viewer. No command is added for agents.
- Offline: `completions.System` is class `none`, so all three are `online_only` (`offline.py:133`). Nothing to declare.

## Target checks (all three, in this order)
Project scope; the system read as the viewer, exactly as `handlers/create.py` `_require_system` reads a parent
(hidden, missing, voided, other project: the kit's missing-record text); kind `subsystem`, else
`only a subsystem takes tags`.

## The member read (`members.py`; S4 and T2 use it)
- `members(conn, scope, system_id)`: links with `to_id` the subsystem, `relation='belongs_to'`, `source='module'`,
  `status <> 'retracted'`, joined to `cur_engineering_tag` and `cur_core_record`, with
  `confidentiality.not_hidden_for` on `l.from_id` (`confidentiality.py:541`), ordered by number. It returns link id,
  tag id, number, class code, state and voided. It NEVER filters out ended or voided tags: that is the seam for Q25
  (S4 holds on them, a person removes them). A `manual` link is not a member.
- `itr_routes(scope)`: `class_code` to the candidates `(name@version, RouteDef)` of the packages in force whose
  `applies_to` is `engineering.Tag` with that exact subtype, highest version per (package, route id). A route with no
  subtype is not an ITR route.
- `plan_itrs(conn, scope, system_id)`: per member one state. `ended` (state in `engineering.actions.ENDED`, or
  voided); else, with a live traveler (`tl_mod_route.subject_reads.live_step_states`): `itrs` when its route id is the
  class's single ITR route, else `other_route` (also when its route no longer resolves or the class has none); else
  `no_route`, `ambiguous` (two or more candidates) or `due`. S4 must not count `other_route` as done.

## `AssignMembers`
- Refuse none named (`name at least one tag`) or more than 100 (`at most 100 tags in one act`).
- Read every number first: `find_tag` (excludes voided, `registry.py:147`) then `confidentiality.is_hidden`
  (`confidentiality.py:591`). Unknown, hidden, voided or of another project: the kit's missing-record text, the same
  bytes, naming nothing.
- Then per tag in input order:
  | Case | Words |
  |---|---|
  | state in `ENDED` (`engineering/actions.py:24`) | `tag {number} is {state} and cannot join a subsystem` |
  | a `module` `belongs_to` link to any subsystem, not retracted, this one included | `{number} is already in subsystem {key}` |
  | any other live `belongs_to` link on the same two records (D11) | `{number} already has a link to this subsystem; retract it first` |
- Then `handle_add_link(uow, AddLink(from_id=tag, to_id=subsystem, relation="belongs_to", link_source="module"),
  by_module=True)` per tag. One bad tag refuses the whole act: no event, no link. Core does not enforce one subsystem
  per tag; the check above does, and it cannot race: every write transaction is serialised
  (`adapters/postgres/engine.py:231`, SQLite `BEGIN IMMEDIATE`).
- D11 is settled by handling the duplicate, not by `MODULE_COMMAND_TARGETS` (`links.py:312`): that set refuses every
  generic relation onto the type, so documents and correspondence could no longer reference a system; it is a core
  change with its own gate; and it does nothing about a link that already exists. Without the check the person would
  get `DuplicateLinkError` with a link id (`links.py:334`).
- A replaced tag is refused here by state; `traveler_subject.py:42` refuses its traveler. Its successor is assigned
  like any tag.

## `RemoveMembers`
- Match each number among `members(...)` (so an ended or voided member can be removed). No match: the missing-record
  text when `find_tag` finds nothing or the tag is hidden, else `{number} is not in this subsystem`.
- `handle_retract_link(..., by_module=True)` per link with the reason. `by_module` skips the link visibility check
  (`links.py:478`), so the filtered `members` read is the only door to a link id. All or nothing. No traveler is
  touched: ITRs belong to the tag. Removal and assignment after `mc` is signed are allowed (Q7; S4 shows the change).

## `GenerateItrs`
- `plan_itrs`; no member: `this subsystem has no tags`. Any `ambiguous`: `more than one ITR route is in force for class
  {class}`, nothing made. No `due`: `no tag of this subsystem is waiting for ITRs` (so a second run creates nothing).
- Make at most 30 travelers, lowest numbers first (`travelers.py:48`, the write lock); `due` beyond that wait for the
  next run. `no_route`, `ended`, `itrs` and `other_route` are skipped, not refused.
- `handle_create_traveler` per tag, `subject_id` the tag, the route and package from `itr_routes`. A `ServiceError`
  undoes the act and gets `{number}: ` in front, as `travelers.py:179`, EXCEPT `RecordNotFoundError`: that is the
  answer for a live traveler the actor may not read (`route/handlers/create.py:189`) and must name no tag.

## What a caller learns about a member they may not read (ADR-0016)
Nothing: assign and remove answer as for a number that does not exist; `members` leaves it out of generation, of every
refusal and of the plan, with no count. Engineering declares no confidentiality source today, so no tag is hidden yet;
filter anyway. Subsystem keys named in a refusal are safe: a system is the lowest class (ADR-0090 d9). The one
residue, a hidden traveler on a readable tag (not reachable today), answers with the unprefixed missing text.

## Tests, on SQLite and Postgres (the module's `new_db`; tags as `route/tests/test_tag_subject.py` makes them)
- Assign: link written `module`; each refusal above with its words and no event; one bad tag among three writes
  nothing; 101 tags; unknown, other-project and (with `is_hidden` patched) hidden answer identically; a person
  without the word is refused; a manual `belongs_to` is not a member and blocks with D11 words; remove then assign
  elsewhere works; the generic `RetractLink` on the member link is refused.
- Remove: an ended (renamed) member can be removed; a non-member; a hidden member answers as unknown.
- Generate: pumps, motor and valve get travelers, the vessel none; second run refused and no event; a person without
  `route.traveler.create` refused before anything is read; an ended member is skipped and the rest made; 31 due makes
  30, then 1; a pump with a hand-made traveler on another route reads `other_route`; two ITR routes for one class
  refuse all; a filtered member is neither made nor named.
- `testing.py`: `answers` for the three commands; `kit_tests` stays green.
- One sentinel and at most 5 mutants: drop the tag hidden check; drop the one-subsystem check; drop the ended refusal;
  drop `source='module'` from `members`; drop the route word check.

## Command lists the three join
`kit.yaml` (then `just gen`), `testing.py`, `tests/tools/proposable_exclusions.toml` (`RemoveMembers`, `GenerateItrs`,
with reasons), `packages/tl-api/tests/test_api_proposals.py` (commands refused to agents, +3, as S2 counted its one),
`packages/tl-mcp/tests/test_mcp_write_tools.py` (`propose_members`, the row only),
`packages/tl-cli/tests/test_start_subject_check.py` (the verbs), `docs/reference/openapi.json`, pin files `just pins`
names. NOT the controller lists (`test_commands.py`, `test_auth_review.py`, `test_api_document_controller.py`): the
words are `user`. NOT `dev/permissions.snapshot.json` or `openapi.baseline.json`: the orchestrator's and the owner's;
report them as stale. Run `git grep -l RetireInstrument` and `git grep -l CreateSystem` once to check for another.

## Gate paths
`uv lock && uv sync --all-packages` (new dependency `tl-mod-engineering`, a workspace member); `just gen`;
`just check`; `just gate packages/tl-modules/completions/tests packages/tl-modules/route/tests
packages/tl-modules/engineering/tests tests/tools packages/tl-api/tests/test_api_proposals.py
packages/tl-mcp/tests/test_mcp_write_tools.py packages/tl-cli/tests/test_start_subject_check.py`; `just gate-changed`;
`just pins`; `just gate-pg packages/tl-modules/completions/tests`.

## Allowed paths
`packages/tl-modules/completions/**`, `schema/modules/completions/**`, `docs/modules/completions/**`, the command list
files above, generated output, pin files, `uv.lock`, `docs/reports/P2-COMPLETIONS/S3.md`.
Do not edit core, route, engineering or quality source. Do not touch the model or drawing viewers (tl-core viewer
code, `packages/tl-modules/models`, `docs/reference/viewer-contract`, the PDF pane, viewer pages of tl-web).
`packages/tl-web/tests/test_web_imports.py` is never edited.

## Stop
Stop and report past 250 production lines; if the kit cannot express a custom command with no event; if a core, route
or engineering source change is needed; or if a permission or confidentiality question comes up that this spec does
not answer.
