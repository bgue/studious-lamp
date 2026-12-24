# T02b import maps and sample files for the piping register   kind: ticket   review: lite   base: p2/register

`tl techreg import` (S6b) reads a list with a column map. This ticket writes the maps and samples a new user starts from. Data and tests only: no production code.
Read: `docs/reports/P2-REGISTER/S6b.md` (map format, problems), `dev/seed/templates/tag-list-instrument-index.yaml` (style of a map), `dev/seed/demo_project/data/co.acme.techreg.piping@1.0.0.yaml`
(types, sets, numbering), `tl_mod_techreg/imports/`, `packages/tl-modules/techreg/tests/{test_import_plan,test_import_apply}.py`.

## Files
| File | Content |
|---|---|
| `dev/seed/templates/register-piping-lines.yaml` | map of a line list: number, class, size, service, fluid, revision; one ignored column at least |
| `dev/seed/templates/register-piping-isos.yaml` | map of an isometric list: number, its line, revision |
| `dev/seed/templates/register-piping-welds.yaml` | map of a weld list: isometric, weld number, size, schedule, type (the file's own words turned into the pack's codes, if the map format has `values`; else the codes), shop or field, heat treatment, revision |
| `dev/seed/legacy/p200-line-list.csv` | 6 lines |
| `dev/seed/legacy/p200-iso-list.csv` | 15 isometrics of those lines |
| `dev/seed/legacy/p200-weld-list-rev-c.csv` | 60 welds of those isometrics |
| `dev/seed/legacy/p200-weld-list-rev-d.csv` | rev C with: 3 welds changed (one size, one schedule, one heat treatment; their revision D), 2 new, 1 gone, 1 row the import refuses (a weld type the pack does not have) |

Headers as an engineering tool exports them (`LINE NO`, `ISO DWG`, `WELD NO`), not our field names. Invented data only: no real company, project or person. The keys must not be keys of the demo
section (`PL-2010-...`): both can be loaded in P200. Do not rename or edit files that exist. If the map format cannot say something a line above needs, say so in the report; do not change the reader.

## Tests: `packages/tl-modules/techreg/tests/test_sample_lists.py`
1. Lines, isos and welds rev C planned and applied in that order in a fresh project with the pack adopted: new = 6, 15, 60; nothing invalid; a second plan changes nothing.
2. Rev D after rev C: exactly the 3 changes by key and field, 2 new, 1 removed (only reported), 1 invalid with its text; with `skip_invalid` it applies; the next plan has only the removed and the invalid.
3. Every header of a sample is mapped or ignored by its map, and every mapped column is in the sample.
Existing tests that list the files of `dev/seed/templates` or `legacy` (grep both) stay green.
Docs: the import section of the register's module page under `docs/modules/` if it exists: the four commands to run, in order; else say so in the report.
Gate: `just check`; `just gate packages/tl-modules/techreg/tests/test_sample_lists.py dev/tests` and the tests your grep found.
Report: `docs/reports/P2-REGISTER/T02b.md`, <= 40 lines.
