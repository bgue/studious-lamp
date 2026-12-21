# P2-SITEFORMS-T0d: the P2-FORMS demo runs again, and the permit driver (clause 5) runs once

Status: ready (r4 2026-12-21; workflow W4; demo-only: no product code, no seed, no auth)
Tier: haiku
Kind: ticket
Review: lite (a one-line driver rename, a text test, two demo runs that are the proof)
Labels: dev, demo
Depends on: `p2/siteforms` head (T0c merged; S3 merged)
Branch: `p2/siteforms-t0d`
Worktree: `/home/user/wt/sf-t0d`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files: `p2_forms_demo.py` (lines 85 to 170, 396 to 410), `P2-FORMS.sh` (lines 262 to 290), `p2_siteforms_c05_permit.py`, the seed `forms.py` (lines 80 to 90), `tests/tools/test_demo_p2_siteforms_script.py` (as a model): yes (5). 2 every call exists: yes. 3 a text test and three demo runs decide it: yes. 4 about 30 lines, 3 files: yes. 5 no builder-table row: yes. 6 no schema, migration, dependency or interface change: yes. 7 verifiable from the diff plus the printed demo results: yes.

## Goal
Three runs end green on a fresh seed, no manual step: `TL_DEMO_BACKENDS=sqlite just demo P2-FORMS` (all clauses, 1 to 11), and `CLAUSES="5" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS`. Found by the T0c run and the S3 reviewer (APPROVALS lines for T0c and S3):
1. P2-FORMS clause 1 publishes `fixture_body()` of `p2_forms_demo.py` (the file `schema/fixtures/forms/templates/toolbox-talk.yaml` re-titled "Site induction check"). Its `form_code` is `toolbox-talk`, which the seed (`dev/seed/demo_project/forms.py`, `CODES["toolbox"]`, the package template) has published already, so the publish refuses the clash. Decision (supervisor, no seed schema change): rename in the driver. `fixture_body()` also sets `body["form_code"] = "site-induction"`. Nothing else in the driver or the script holds the old code (`rg -n "toolbox" dev/demos/p2_forms_demo.py dev/demos/P2-FORMS.sh dev/demos/p2_forms_web_demo.py` first; the docstring line 11 is text only: say "site induction" there).
2. P2-FORMS clause 7 (`P2-FORMS.sh` lines ~265 to 285, driver mode `privileged-key`, key `P200-FRM-0001`) was changed by S4's review fix and has never run. Run it as part of the whole demo.
3. The permit driver `dev/demos/p2_siteforms_c05_permit.py` (clause 5, S3) was text-tested only. The S3 report names two unverified runtime points: the 404 same-bytes leg for a restricted document's permit, and the `GET /permits/{key}` `signons` shape.

## Steps
1. Edit `fixture_body()` as above; keep `TITLE`. Add `tests/tools/test_demo_p2_forms_driver.py` (create): `test_the_fixture_form_code_is_not_a_seeded_code`: import `CODES` from `dev.seed.demo_project.forms` (as `tests/tools/test_demo_project_forms.py` imports from the seed), load `p2_forms_demo.py` by `importlib.util.spec_from_file_location` after `monkeypatch.syspath_prepend` of `dev/demos`, call `fixture_body()` and assert its `form_code` is not in `CODES.values()` and is not `toolbox-talk`; and a text test that `P2-FORMS.sh` still names the `privileged-key` mode once.
2. Run the P2-FORMS demo (Acceptance). A red clause that sits in `p2_forms_demo.py` or `P2-FORMS.sh` and needs under 20 lines: fix, rerun that run once. A red that is product code (a refusal text, a missing route, a seed fact): *Blocked* with the clause, the line and the first 5 lines of the error. Never paste a whole log.
3. Run the clause 5 demo. Same rule for `p2_siteforms_c05_permit.py` (a wrong assumption of the driver about a response shape or a status code is a driver fix; a handler that answers differently from the S3 report is *Blocked*). Say in the report which of the two unverified points (item 3) held.
4. Report: first line deviations or none; the last 3 lines of each run; the result of both text tests.

## Context (read these, nothing else)
`dev/demos/p2_forms_demo.py` (lines 85 to 170, 396 to 410); `dev/demos/P2-FORMS.sh` (lines 262 to 290); `dev/demos/p2_siteforms_c05_permit.py`; `dev/seed/demo_project/forms.py` (lines 80 to 90); `tests/tools/test_demo_project_forms.py` (imports only); `docs/templates/haiku-report.md`.

## Allowed paths
`dev/demos/p2_forms_demo.py`; `dev/demos/P2-FORMS.sh`; `dev/demos/p2_siteforms_c05_permit.py`; `tests/tools/test_demo_p2_forms_driver.py` (create); `docs/reports/P2-SITEFORMS/T0d.md` (create). Not allowed: `dev/seed/**`, `packages/**`, `schema/**`, `dev/demos/p2_field_world.py`, `dev/demos/p2_siteforms_world.py`, any other driver.

## Acceptance
```
cd /home/user/wt/sf-t0d
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_forms_driver.py tests/tools/test_demo_p2_siteforms_script.py tests/tools/test_demo_project_forms.py dev/tests | tee .gate/summary.txt
TL_DEMO_BACKENDS=sqlite just demo P2-FORMS
CLAUSES="5" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
```
Expected: `just check` exit 0 except the one owner-held red line `tl_schema.compat --check` (S2's `Permit.Requested` break; the owner runs `just compat-update`): name it in the report, do not touch it; `gate: PASS`; each demo ends with its `all clauses passed` line. A demo generates the seed (3 to 4 minutes): foreground with a 10-minute timeout, or in the background with the harness re-invoking on exit; never a `sleep` loop. `dev/tests` is in the gate because the diff edits files under `dev/`.

## Tests to add
The two tests of step 1.

## Report
`docs/reports/P2-SITEFORMS/T0d.md`, at most 20 lines.

## Escalation triggers
Stop and write *Blocked* if: a clause is red for product code; `site-induction` also clashes (then name the clash: the driver may pick any other free code, say which); the demo cannot start here (say what failed, 5 lines); a file outside Allowed paths needs an edit.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
