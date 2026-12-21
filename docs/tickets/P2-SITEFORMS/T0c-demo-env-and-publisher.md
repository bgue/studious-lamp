# P2-SITEFORMS-T0c: the demo's environment names and who publishes a company template

Status: ready (r3 2026-12-21; wave W3, beside Trp; demo-only: no product code, no seed, no auth)
Tier: haiku
Kind: ticket
Review: lite (a script export, a swap of the acting person in two drivers, text tests; the demo runs below are the proof)
Labels: dev, demo
Depends on: `p2/siteforms` head (T0, T0b, S1, S2, S4 merged)
Branch: `p2/siteforms-t0c`
Worktree: `/home/user/wt/sf-t0c`

## Haiku-ability check (`01-tiers.md` section 6), run r3
1 files: the script, `p2_siteforms_c01_define.py`, `p2_siteforms_c09_webonly.py`, the script test, and a read of `p2_field_world.py` lines 125 to 150: yes (5). 2 every call exists: yes. 3 the text tests and two demo runs decide it: yes. 4 about 60 lines, 4 files: yes. 5 no builder-table row: yes. 6 no schema, migration, dependency or interface change: yes. 7 verifiable from the diff plus the two printed demo results: yes.

## Goal
`CLAUSES="3 4 8" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS` and `CLAUSES="1 2 9" ...` both pass on a fresh seed, each with no manual step. Today they cannot, for two reasons found by the S2 and S4 builders (reports `docs/reports/P2-SITEFORMS/S2.md` item 8 and `S4.md` item 9):
1. `P2-SITEFORMS.sh` exports `P2_SITEFORMS_WORKDIR` and `P2_SITEFORMS_PASSWORD`, but the P2-FIELD world every driver builds (`p2_field_world.World.__init__`, lines 132 and 146) reads `P2_FIELD_WORKDIR` and `P2_FIELD_PASSWORD`: the first `World()` raises `KeyError`.
2. `PublishFormTemplate` has scope `company`. The seed grants `lhartmann` the `forms` module role `superuser` on project P200 only (T0b), and `forms` declares no company-level roles (`grant_module_role` refuses a company grant: `NoCompanyRolesError`), so the controller cannot publish a company template; the administrator `mokafor` can (the seed's `forms.py` publishes as `mokafor` for the same reason). Clause 1 and clause 9 publish as `lhartmann` and fail. Clauses 3, 4 and 8 reach `daily-prestart` through `ensure_prestart` (in `p2_siteforms_c03_distribute.py`), which calls clause 1's `define()`, so they fail alone for the same reason.
No seed or grant change is wanted: `lhartmann` keeps `forms.distribute` on P200 (clause 3 uses it). Whether the controller should be able to publish company templates is an owner question (STATE Q7), not this ticket.

## Steps
1. `dev/demos/P2-SITEFORMS.sh`: after the line `export P2_SITEFORMS_PASSWORD=p200-demo-pass` add `export P2_FIELD_WORKDIR="$P2_SITEFORMS_WORKDIR"` and `export P2_FIELD_PASSWORD="$P2_SITEFORMS_PASSWORD"` with a one-line comment above them: "the P2-FIELD world every driver builds reads these two names". Header comment: the people paragraph (line ~37 to 40) says `lhartmann (controller: forms.template.publish and forms.distribute)`: change to `lhartmann (controller: forms.distribute on P200)` and add `mokafor (administrator: publishes company templates)` to the list if it is not there. Clause 1 step text (the `step` line) and the header's clause 1 line: "a controller publishes it" becomes "the administrator publishes it". Do not change the clause count, the order, or any other line.
2. `dev/demos/p2_siteforms_c01_define.py`: the three `controller.ok("PublishFormTemplate", ...)` and `controller.command("PublishFormTemplate", ...)` calls (lines ~107, ~120, ~135) are made by `world.api(PEOPLE["authority"])` (rename the local `controller` to `publisher`); the check text `"lhartmann publishes it"` becomes `"mokafor publishes it (a company template: the administrator)"`; the module docstring (line 6) says `mokafor` publishes it. Nothing else.
3. `dev/demos/p2_siteforms_c09_webonly.py`: the two `controller.command` and `controller.ok("PublishFormTemplate", ...)` calls (lines ~49 and ~63) become `publisher = world.api(PEOPLE["authority"])`; no other change. Run `rg -n "PublishFormTemplate" dev/demos` once: any other driver call made by the controller is changed the same way (clauses 3, 4, 8 do not publish; clause 2 publishes a package as `authority` already).
4. `dev/demos/p2_siteforms_c03_distribute.py`: the docstring of `ensure_prestart` says "(clause 1 makes it; run alone, the clause is run first)": change to "(clause 1 makes it, published by the administrator; run alone, `define()` is called here)". No code change in that function.
5. `tests/tools/test_demo_p2_siteforms_script.py` (T0's test; you may edit it, rule 12): add `test_the_script_exports_every_name_the_world_reads`: read `dev/demos/p2_field_world.py`, collect every `os.environ["P2_FIELD_<NAME>"]` with a regex, and assert the script text holds `export P2_FIELD_<NAME>=` for each (the check is "every one", not the two known names); and `test_no_driver_publishes_a_company_template_as_the_controller`: for every `dev/demos/p2_siteforms_c*.py`, assert the text holds no `controller.ok("PublishFormTemplate"` and no `controller.command("PublishFormTemplate"`, and that `p2_siteforms_c01_define.py` and `p2_siteforms_c09_webonly.py` each hold `PEOPLE["authority"]`. If an existing test pins the exact text of a line you changed, move only that expectation and list it.
6. Run the two demos named under Acceptance, once each, and paste the result lines. If a clause is red for a reason inside Allowed paths and under 20 lines to fix, fix it and rerun that run once; otherwise write *Blocked* with the clause, the driver line and the first 5 lines of its error (never a whole log).
7. P2-FORMS clause 7 (follow-up (c) of S4): run once `TL_DEMO_BACKENDS=sqlite just demo P2-FORMS` and paste its last 6 lines. S4's review fix changed clause 7's key (`P200-FRM-0001`, the driver verb `privileged-key`, `p2_forms_demo.py`, `dev/demos/P2-FORMS.sh`) and it was never run. A red that sits in those two files and needs under 20 lines to fix: fix it, rerun once. Anything else: *Blocked* with the 5-line error. (The orchestrator may run this itself instead and strike the step; say so in the report if it was not run and why.)

## Context (read these, nothing else)
`dev/demos/P2-SITEFORMS.sh` (lines 30 to 85 and the `step` lines of clauses 1 and 9); `dev/demos/p2_siteforms_c01_define.py` (lines 1 to 12, 76 to 140); `dev/demos/p2_siteforms_c09_webonly.py` (lines 18 to 70); `dev/demos/p2_field_world.py` (lines 125 to 150); `tests/tools/test_demo_p2_siteforms_script.py` (lines 88 to 135); `docs/templates/haiku-report.md`.

## Allowed paths
`dev/demos/P2-SITEFORMS.sh`; `dev/demos/p2_siteforms_c01_define.py`; `dev/demos/p2_siteforms_c03_distribute.py` (the docstring only); `dev/demos/p2_siteforms_c09_webonly.py`; `tests/tools/test_demo_p2_siteforms_script.py`; for step 7 only `dev/demos/P2-FORMS.sh` and `dev/demos/p2_forms_demo.py`; `docs/reports/P2-SITEFORMS/T0c.md` (create). Not allowed: `dev/seed/**`, `packages/**`, `schema/**`, `dev/demos/p2_field_world.py` (P2-FIELD's file), `dev/demos/p2_siteforms_world.py`, any other driver.

## Acceptance
```
cd /home/user/wt/sf-t0c
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_siteforms_script.py tests/tools/test_demo_p2_field_world.py dev/tests | tee .gate/summary.txt
CLAUSES="3 4 8" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
CLAUSES="1 2 9" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
TL_DEMO_BACKENDS=sqlite just demo P2-FORMS
```
Expected: `just check` exit 0; `gate: PASS`; each demo ends with its `all clauses passed` line (`PASS clause 3`, `4`, `8`; then `1`, `2`, `9`). `dev/tests` is in the gate because the diff edits files under `dev/` (the docs-literal and sys.path guards read them). Each demo generates the seed (about 3 to 4 minutes) and runs in the foreground with a 10-minute timeout, or in the background with the harness re-invoking on exit: never a `sleep` loop. Two demo runs are the cost of proving both orders (clause 3 alone reaches `ensure_prestart`; clause 1 first publishes it). Postgres is not run here (the orchestrator runs `just demo P2-SITEFORMS` on both backends at the tranche).

## Tests to add
The two tests of step 5.

## Report
`docs/reports/P2-SITEFORMS/T0c.md`, at most 20 lines, deviations first; paste the last 3 lines of each demo run; say whether step 7 ran.

## Escalation triggers
Stop and write *Blocked* if: a clause is red for a reason that is product code (a handler refusal, a missing route, a seed fact), not the demo; `mokafor` cannot publish either (then the cause is access, an orchestrator and owner matter); a driver outside Allowed paths needs an edit; the demo cannot start in this environment (say what failed, 5 lines).

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
