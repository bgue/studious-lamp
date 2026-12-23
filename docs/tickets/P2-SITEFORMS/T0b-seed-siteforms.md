# P2-SITEFORMS-T0b: seed section `siteforms` (the author `jdoe` and the controller grant of `lhartmann`)

Status: ready (r2 2026-12-21; wave W2, beside S2)
Tier: haiku
Kind: ticket
Review: lite (demo seed data copied from the `channel` section; calls existing services, no new auth code, no product path)
Labels: dev, demo
Depends on: trunk `p2/siteforms` at `d5485ffc0` (T0 and S1 merged)
Branch: `p2/siteforms-t0b`
Worktree: `/home/user/wt/sf-t0b`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 files to read: `dev/seed/demo_project/channel.py` (model), `registry.py`, `__init__.py`, `core.py` (names only), `tests/tools/test_demo_project_channel.py` (model), this ticket: yes (6). 2 every call exists in the tree (`accounts.create_account`, `grant_module_role`, `register`): yes. 3 the test is specified below: yes. 4 about 80 lines of seed, 70 of test, 3 files plus pins: yes. 5 no builder-table row (the account and grant services are called, not written): yes. 6 no schema, dependency or interface change: yes. 7 verifiable from the diff and the gate: yes.

## Goal
`just demo-project` knows a section `siteforms`, last in `ORDER`. It creates the account `jdoe` (the form author of the SITEFORMS demo, role `user`, same demo password as the roster) and grants `lhartmann` the module role `superuser` on `forms` (the role that holds `forms.template.publish`, and later `forms.distribute`). It writes no record and no event beyond those two account facts. The other people of the demo (`rgarcia`, `cbrooks`, `pnair`, `lchen`, `mokafor`) already exist.

## Facts (checked on the base; do not re-derive)
- `registry.ORDER` (tuple of 19 names) ends `"forms", "models", "channel"`. Add `"siteforms"` last. `register(name, build, needs=())` raises on a name not in `ORDER`.
- `dev/seed/demo_project/__init__.py` imports every section module in one parenthesised list (alphabetical, `# noqa: F401`); add `siteforms` there (after `schedule`, before `weekly`).
- `channel.py` is the model: `_people` creates accounts with `accounts.create_account(uow, username=..., display_name=..., kind="person", roles=["user"], password=prepare_password(PASSWORD, username=username), by="svc:demo-project")` inside `with world.on(TODAY)` and `with open_uow(world.target) as uow`; `_grants` calls `grant_module_role(uow, GrantModuleRole(actor=f"user:{ADMIN}", source=SOURCE, account_id=<scalar of cur_account.account_id for the username>, project=PROJECT, module=..., role=..., reason=...))`, skipping a module that is not installed (`{spec.name for spec in load_modules()}`). Copy both shapes; do not import from `channel.py`.
- Constants come from `dev.seed.demo_project.core` (`ADMIN`, `PASSWORD`) and `dev.seed.demo_project.world` (`PROJECT`, `SOURCE`, `TODAY`, `World`). `core.PEOPLE` already holds `lhartmann` ("Lena Hartmann", `("awp","superuser"), ("quality","superuser"), ("permits","superuser")`).
- Roles: `schema/settings/module-roles.yaml`: `superuser` holds `read, user, controller`; every `user` account derives `user` on every module, so `jdoe` needs no grant to hold `forms.template.edit` (a `user` word).
- `tests/tools/test_demo_project.py` line ~115 pins `people == 11` (nine roster people plus `rgarcia` and `lchen`): it becomes 12 with `jdoe`; update that line and its comment (rule 12, a consequential pin).
- `jdoe`: display name `Jordan Doe`, job `Forms author` (the job text is not stored by `create_account`; it is a comment and the test's expectation of nothing). New people appear in the person listing by username; no record is created.

## Steps
1. Create `dev/seed/demo_project/siteforms.py`: module docstring (what it makes and why, as `channel.py`'s), constants `PEOPLE_NEW = (("jdoe", "Jordan Doe", "Forms author"),)`, `CONTROLLER = "lhartmann"`, `FORMS_MODULE = "forms"`, `CONTROLLER_ROLE = "superuser"`; `_people(world)`, `_grants(world)`, `build(world, rng)` printing `siteforms 1 person 1 grant`; `register("siteforms", build, needs=("forms.Template",))`. No random draws. Every write inside `world.on(TODAY)`.
2. Add `"siteforms"` to `ORDER` and to the import list in `__init__.py`.
3. Create `tests/tools/test_demo_project_siteforms.py`, modelled on `tests/tools/test_demo_project_channel.py` (open it; reuse its generator fixture and call style, run only the sections it runs plus `siteforms`):
   - `ORDER` ends with `"siteforms"` and `SECTIONS` holds it with `needs == ("forms.Template",)`.
   - after the generator, `jdoe` exists with role `user`, kind `person`; `lhartmann` holds `forms` `superuser`; `jdoe` holds no explicit `forms` grant.
   - the section writes no `forms.Template`, no submission and no permit (counts before and after a run of the section alone are equal for those record types).
   - running the section twice with the same seed raises nothing new (the second run is refused or idempotent exactly as `channel`'s test shows; copy its expectation).
4. Move the pins your diff moves: `tests/tools/test_demo_project.py` people count; run `rg -n "== 11|people == |len\(ORDER\)|\"channel\"\)?,?$" tests dev/tests packages/tl-schema/tests` once, open only the hits that count people or list the sections, and move those (list each in the report).

## Context (read these, nothing else)
`dev/seed/demo_project/channel.py` (lines 1 to 60 and 90 to 130), `dev/seed/demo_project/registry.py` (lines 10 to 55), `dev/seed/demo_project/__init__.py`, `tests/tools/test_demo_project_channel.py`, `docs/templates/haiku-report.md`, this ticket.

## Allowed paths
`dev/seed/demo_project/siteforms.py` (create), `dev/seed/demo_project/registry.py` (the `ORDER` line only), `dev/seed/demo_project/__init__.py` (the import only), `tests/tools/test_demo_project_siteforms.py` (create), `tests/tools/test_demo_project.py` (the count line), any other test line that counts the people or lists the sections (rule 12; list each in the report), `docs/reports/P2-SITEFORMS/T0b.md` (create). Nothing else. Not allowed: `core.py` (the roster stays), `channel.py`, `forms.py`, `schema/**`, any allow-list, `dev/demos/**`.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_project_siteforms.py tests/tools/test_demo_project.py tests/tools/test_demo_project_channel.py tests/tools/test_demo_project_forms.py tests/tools/test_demo_p2_siteforms_script.py dev/tests | tee .gate/summary.txt
```
Expected: `gate: PASS`. The gate includes `dev/tests` because the ticket adds a file under `dev/` (a guard test such as `test_no_code_or_test_reads_an_excluded_doc` reads every `docs/...` literal; a docstring that names a `docs/` path must name one that exists and is not excluded). If the gate queues behind another run, run the same paths directly with `-n 4` and say so in the report. The demo script is not run. `just pins` is not needed (no module, command, event, word or setting changes).

## Tests to add
In `tests/tools/test_demo_project_siteforms.py` as in Steps 3.

## Report
`docs/reports/P2-SITEFORMS/T0b.md`, at most 15 lines, deviations first; list each pin line moved.

## Decision envelope
D? the display name of `jdoe`, default `Jordan Doe`, options any plain name. D? the `needs` of the section, default `("forms.Template",)`. D? a missing `forms` module is skipped silently as `channel._grants` does, default yes.

## Escalation triggers
Stop and write *Blocked* if: more than three test files count the people or list the sections; the generator test needs a change to `core.py`; a grant needs an access word or role that does not exist; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)

## Decision (orchestrator, 2026-12-21, after review F1)
`tests/tools/test_demo_p2_siteforms_script.py` (T0) may be edited by T0b: its load helpers broke the sys.path guard (`dev/tests/test_no_cross_dir_sys_path.py`) and only the load mechanism changed (`monkeypatch.syspath_prepend`, a literal-path spec load); no assertion was removed or loosened. The ticket's gate also names `tests/tools/test_demo_project_channel.py` and `tests/tools/test_demo_project_forms.py`.
