# P2-FIELD-T06: the seed section `channel` (people, grants, two stop-work permits)

Status: ready (r4 2026-12-19; S2a merged: module `channel` is installed)
Tier: haiku
Kind: ticket
Review: lite (seed data through existing commands, a test of the rows, no access path)
Labels: dev, demo
Depends on: S2a merged (module `channel` installed). The `permits` section need not run.
Branch: `p2/field-t06-seed-channel`
Worktree: `/home/user/wt/field-t06`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files to read: `dev/seed/demo_project/{route.py,registry.py,core.py,__init__.py}`, `tests/tools/test_demo_project_scaffold.py`, this ticket (6; `permits.py` is read by grep for the helpers named below only): yes. 2 every interface is in the tree: `register`, `World.run`, `grant_module_role`, `handle_request_permit`, `handle_approve_permit`, `handle_issue_permit`: yes. 3 the test is specified below: yes. 4 about 130 lines of code and 90 of test, 4 files: yes. 5 no builder-table row (no schema, no access path, existing commands only): yes. 6 no schema, dependency or interface change: yes. 7 a reviewer verifies from the diff, the test and the report: yes.

## Goal
`dev/seed/demo_project/channel.py` registers the section `channel`, which ends the demo's roster for P2-FIELD: the two missing people, the grants the demo needs, and two Active permits in the area "crane zone B" issued by `mokafor`. It writes no binding and no channel event (the demo binds in clause 1). Then `just demo P2-FIELD` gets past the generator and runs red at clause 1.

## Brief references (pasted; README "Demo" fixture people)
Fixture people: worker `rgarcia` (SMS), worker `pnair` (chat), supervisor `lchen` (holds `permits.suspend`; both kinds), permit issuer `mokafor` (`issued_by` of the demo permits; chat), admin `hsato`; project zone America/Toronto; two permits with `area` "crane zone B". Existing roster (`core.py` `PEOPLE`): `mokafor` project administrator (role `admin`), `pnair` foreman with `awp user`, `hsato` quality inspector with `quality superuser`; `rgarcia` and `lchen` do not exist yet. Demo password is `PASSWORD` of `core.py`.

## Interfaces (in the tree; read, do not change)
```python
register(name: str, build: Callable[[World, random.Random], None], needs: tuple[str, ...] = ()) -> None  # registry.py
accounts.create_account(uow, username=, display_name=, kind="person", roles=[...], password=prepare_password(PASSWORD, username=u), by="svc:demo-project")  # core.py lines 85 to 97
grant_module_role(uow, GrantModuleRole(actor="user:mokafor", source=SOURCE, account_id=, project=PROJECT, module=, role=, reason=))  # core.py lines 100 to 118
world.run(handler, Model, by=<username>, **fields)  # as route.py `_run` wraps it with a day
```
The permit helpers are `RequestPermit`, `ApprovePermit`, `IssuePermit` (`tl_mod_permits.commands`) with handlers `handle_request_permit`, `handle_approve_permit`, `handle_issue_permit` (`tl_mod_permits.handlers.permit`); `permits.py` lines 297 to 345 (a request) and 397 to 415 (an issue) are the model.

## Steps
1. `channel.py`: constants `PEOPLE_NEW = (("rgarcia", "Rob Garcia", "Labourer, civil"), ("lchen", "Lin Chen", "Area supervisor"))`, created with role `user` as `core.py` does (copy its create loop for these two only; no edit of `core.py`).
2. Grants (module, role), one `grant_module_role` each, skipping a module that is not installed as `core.py` does: every one of the five people gets `("channel", "user")`; `hsato` also `("channel", "controller")` (the word `channel.view` is controller level); `lchen` gets the role that holds the word `permits.suspend` in module `permits` (find it with `grep -n "suspend" -r docs/modules/permits packages/tl-modules/permits/src/tl_mod_permits/names.py`; if two roles qualify take the lowest and say so in the report); `mokafor` already holds every word as admin.
3. Two permits in the area `"crane zone B"` (the exact text, lower case b upper case, as typed: the demo matches it after folding): request as `pnair` (holder `Priya Nair`, any permit type whose issue needs no gas test and no isolation, so `precautions` come from `load_types()[kind].precautions`; if every type needs one, stop, Blocked), approve as `ipetrov` (the controller of `permits.py`), issue as `mokafor` (so `issued_by` is `user:mokafor`). Days as `TODAY`. Both end `Active`.
4. `register("channel", build, needs=("channel.Binding", "permits.Permit"))`. Add `"channel"` to the end of `ORDER` in `registry.py` and `channel` to the import list in `__init__.py` (alphabetical, as the others).
5. Print one line like the other sections: `channel 5 people 2 permits`.
6. A rerun is deterministic: no `rng` use, fixed texts.

## Context (read these, nothing else)
`dev/seed/demo_project/route.py` (whole), `registry.py` (1 to 30), `core.py` (24 to 120), `__init__.py`, `tests/tools/test_demo_project_scaffold.py` (1 to 60), `docs/templates/haiku-report.md`. may explore: `dev/seed/demo_project/permits.py` (the lines named), `docs/modules/permits`.

## Allowed paths
`dev/seed/demo_project/channel.py` (create), `dev/seed/demo_project/registry.py` (the `ORDER` line), `dev/seed/demo_project/__init__.py` (the import), `tests/tools/test_demo_project_channel.py` (create), `tests/tools/test_demo_project.py` (the one line `assert people == 11`, added by owner decision 13), `docs/reports/P2-FIELD/T06.md`. Nothing else.

## Tests to add (`tests/tools/test_demo_project_channel.py`, the scaffold test's `generate` and `rows` helpers copied)
Sections `core,channel` on a fresh SQLite ledger (the section makes its own two permits, so the `permits` section need not run): exit 0 and the stdout holds the `channel 5 people 2 permits` line; `cur_account` has `rgarcia` and `lchen` of kind `person`; the module-role rows give every one of the five the `channel` user role, `hsato` the controller role, `lchen` the permits role of step 2; exactly two permits have `area` = `crane zone B`, both state `Active`, both `issued_by` `user:mokafor`; no `channel.Binding` record and no `Channel.*` event exists; a second run into a new ledger gives the same permit areas and holders; run again with `core,permits,channel`: the area `crane zone B` still has exactly two permits.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_project_channel.py tests/tools/test_demo_project.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T06: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T06.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the permit type, default the first type of `load_types()` whose issue needs no gas test; D? `lchen`'s display name and job text as above.

## Escalation triggers
Stop and report *Blocked* if: no permit type can be issued without a gas test or an isolation; `mokafor` cannot issue (the command refuses); the role that holds `permits.suspend` cannot be found in two reads; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D30 (r4, STATE).
