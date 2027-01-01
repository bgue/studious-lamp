# S5: the impact report counts the travelers of a changed or added route

kind: piece | tier: builder | review: full | Branch `p2/ready-s5` | Worktree `/home/user/wt/ready-s5` | from `p2/register`

## Read
`tl_mod_schemareg/impact.py`, `impact_types.py`, where `ImpactFacts` is gathered, `tl_schema/classify.py` (`_routes`),
`handlers/adoption.py` (the digest).

## Do
1. For each route that is changed, removed, or added where work follows the highest version (the codes `_routes` makes),
   one entry: section `records`, target `routes.<id>.v<version>`, count = open travelers in the scope that the change
   reaches, detail one sentence. Zero travelers: no entry.
2. Who counts: the report is stored for every reader, so count as the LOWEST reader, like `gather_facts`
   (`analysis.py`); else the number tells of hidden travelers. "Reaches" is the rule of `due` in
   `tl_mod_route/reconfigure_reads.py`. `impact_report` gets no routes: compare the package documents in `project_impact` and
   pass facts in. Facts come from the route module's current tables when that module is installed. No new package dependency and no new
   `ModuleSpec` hook; if neither is possible without one, stop and say so.
3. The digest covers the entries: a traveler created since the report changes it. The refusal says so. Counts only, no keys or titles.

## Tests to add or extend
| Touched | Test |
|---|---|
| `impact.py`, facts | `packages/tl-modules/schemareg/tests/test_impact.py` (changed, added, unchanged, voided traveler, restricted traveler not counted, route module absent) |
| adoption | the schemareg adoption test: a digest from before a new traveler is refused |

## Allowed paths
`tl_mod_schemareg/{impact.py,impact_types.py}`, `tl_mod_schemareg/analysis.py`, `handlers/adoption.py` (text only), the tests, `docs/reports/P2-READY/S5.md`.

## Gate
`just check`; `just gate packages/tl-modules/schemareg/tests packages/tl-api/tests`; `just gate-pg
packages/tl-modules/schemareg/tests`.
