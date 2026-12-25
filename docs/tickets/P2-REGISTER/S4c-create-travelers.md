# S4c `CreateTravelers`, many travelers in one act   kind: piece   review: full (in SR1, SR4)   base: p2/register
Branch `p2/register-s4c-create-travelers`, worktree `/home/user/wt/register-s4c`. Depends: **S3 and S4a merged**. Beside S4b: S4b owns `views.py`, `reconfig.py`, `hooks.py` and the `VoidItem` entry of `kit.yaml`; this
piece owns `handlers/travelers.py` and its own entry. The second to merge regenerates (`just gen`).
Contract: `S4a-travelers.md` section 3 with the changes below; ADR-0051 d1, d2; D38, D40; the "Blocked" part of `docs/reports/P2-REGISTER/S4a.md`.

## Decided (D40)
1. **Two permissions.** The command is a techreg command with the existing word `techreg.item.create` (no new word). Its handler first calls `require_command_access` on a `CreateTraveler` of the same actor and scope, before it reads any item
   and before any refusal that depends on one. A person needs both; neither alone is enough. No change to `tl_core` or to the route module.
2. **No target.** `under` is a record input with `in: [Active]`, not a `target`: the act appends nothing to `under`. No new event, no exemption in `tl_testkit`.

## The act
- `under` and every Active item below it, level by level on `cur_techreg_item.parent_id`; **`confidentiality.not_hidden_for` in the SQL of each level, before anything is counted**. Take those whose type has a `route` and that have no live
  traveler: `tl_mod_route.subject_reads.live_step_states` (always filtered).
- A child the actor may not read is not walked, made, counted or named. The act does not say that something was left out.
- More than the cap of 100: refused, `"{count} travelers would be made; one act makes at most 100; choose a smaller item"` (visible items only). None to make: `NoChangesError`. Measure 100 on Postgres; over 5 s, lower the cap and say so.
- Each through `handle_create_traveler(uow, CreateTraveler(...))`, same actor, scope and correlation id; `route_package` = the version in force of the item's pack, `route_id` = the type's `route`, `route_version` = the highest of that id there.
  All or nothing: the first refusal undoes the act, and its text names the item's key (the actor may read it).
- `tl-mod-route` goes into the dependencies of `tl-mod-techreg` (`uv sync --all-packages`, `uv.lock`).
- `delegation: excluded:reserved`: closed to agents, as every register command.

## Must hold (tests `techreg/tests/test_create_travelers.py`)
1. An iso with welds under it and under a spool: all made, the IWP from the scope item; run again: none to make.
2. `test_both_permissions_are_needed`: register right without the route's, and the route's without the register's: refused, nothing written, same text for a hidden, an absent and a real `under`.
3. A restricted iso under `under`: internal reader makes the others; count, text and answer equal the world without it. A restricted `under` answers as an absent id.
4. 101 refused with the count and nothing written; a refusal at the last item (a required value missing) leaves no traveler of the act.
5. A superseded or void child is left out; a pack that is gone refuses.
6. Statements for the walk do not grow with the number of items of a level.
A `KitCase` for the command (`testing.py`); the conformance suite is green on both databases.

## Owner-class (report; no baseline refresh)
The permissions snapshot (the orchestrator adds the entry, D34), the `proposable_exclusions` row, the agent-command count (print the signed diff).
## Allowed paths
`packages/tl-modules/techreg/**` except the S4b files above, `schema/modules/techreg/kit.yaml` (one entry), the exclusion and recorded-count files a new command moves, `uv.lock`, generated files, `docs/reports/P2-REGISTER/S4c.md`.
Not `tl_core/`, not route, not the viewer paths.
## Gates
`just check` (the permissions snapshot is the one red allowed: name it); `just gate packages/tl-modules/techreg/tests`; `just gate packages/tl-modules/route/tests tests/confidentiality/test_rt1_walk.py`; `just gate tests/kit`;
`just gate-pg packages/tl-modules/techreg/tests/test_create_travelers.py`; `just pins`.
## Mutants (sentinel plus 5)
route permission check removed; level filter removed; Active filter removed; cap removed; live-traveler check removed.
## Report
`docs/reports/P2-REGISTER/S4c.md`, <= 50 lines.
