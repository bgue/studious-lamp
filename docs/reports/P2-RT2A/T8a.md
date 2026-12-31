# P2-RT2A T8a: route package 1.1.0, `concrete-pour` version 2

## Deviations
- `packages/tl-schema/src/tl_schema/classify.py` is outside the ticket's allowed paths: the orchestrator changed it here (reason below).
- The package `description` says "second edition" (1.0.0 says "first edition"), as later quality-routes editions reword
  theirs. The classifier flags it for review. Everything else outside `routes` is as in 1.0.0.
- Nothing else outside the spec. No approval recorded; the spec names the owner (G5) as approver of this `schema` piece.

## Built
- `schema/fixtures/packages/co.acme.routes@1.1.0.yaml`: `concrete-pour` version 1 (text of 1.0.0) and version 2
  (`rebar` weight 20 to 15; new `slump`, weight 5, `after: [client-hold]`, listed after `cure`; weights sum to 100).
- `packages/tl-schema/tests/test_route_fixture_v2.py`: 5 tests, red (5 failed) before the YAML existed.
- 1.0.0, the demo schema directory and the loader are unchanged. The format accepts two versions of one route id.

## Impact class 1.0.0 to 1.1.0
- `classify_packages`: **additive**, `auto_adoptable` true, `blocks_submit` false; changes `description_changed` and, since the fix below, `route_added`
  (review flag).
- The builder found that the classifier did not compare `routes`: a package that changed or dropped a published route version was
  graded additive and could be auto-adopted. Closed by the orchestrator in this branch (`classify._routes`): a new version is
  additive for scope items (its version is named) and constraining for every other record (issues, turnover, register items follow
  the highest version unasked; review F2), a changed one constraining, a dropped one a deprecation. `impact.py` still counts no travelers
  for a route change (S8a).
- `route_hash` of version 1: `c1a469a67457...` in both editions; version 2: `1ca1259d6469...`.

## Readers of `schema/fixtures/packages` and of `co.acme.routes`
`git grep` found no count, "latest version" pick, seed, demo or pin that the second file changes. The registry and
`schemareg/testing.py` read only the top level of `schema/fixtures`; seeds, demos and tests name 1.0.0 by file.
`route/tests/test_reconfigure.py` writes its own `co.acme.routes@1.1.0.yaml` into a temporary directory.
Run and passing with the new file present:
- `tl-schema/tests` (includes `test_plain_yaml.py`, which reads every fixture, and `test_route_format.py`) and
  `tl-modules/route/tests`, in the gate below.
- `schemareg/tests/test_route_publish.py` and `tl-core/tests/test_routes.py`: 72 passed.
- `dev/tests` and `just pins`, below.
Not run: the demos, the seed and `tests/confidentiality`, `tests/tools`; they name 1.0.0 only.

## Mutation check (mutants of the YAML, against the new test)
Sentinel (version back to 1.0.0): 5 failed. 5/5 killed: version 1 step text; another step's text in version 2; `slump`
`after`; version 2 `dial`; a second weight in version 2. The spec marks no code guard; no survivor.

## Commands
`just check`: exit 0 (first run failed on one long line in the new test, fixed). It prints "event schemas are additive
over the baseline (baseline stale: `just compat-update`)"; this piece changes no event and no baseline was refreshed.

```
bash dev/gate.sh packages/tl-schema/tests packages/tl-modules/route/tests
part 1: exit 0, 1588 passed in 993.82s (0:16:33)
gate: PASS

just pins
part 1: exit 0, 254 passed in 88.97s (0:01:28)
pins: 19 entries, 95 s, exit 0

bash dev/gate.sh dev/tests
part 1: exit 0, 474 passed in 195.23s (0:03:15)
gate: PASS
```
