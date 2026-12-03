# P2-UX2-C1 · CI: pinned actions, one branch list, shards on main, run named parts by hand
kind: piece · review: middle · branch `p2/ux2-c1` · base `p2/ux2`. Process: `docs/build-spec/process-v3.md`.

## Why
TOOLS wave security F3: third-party actions pinned by tag, checkout keeps persisted credentials. The integration
branch list is repeated three times in `.github/workflows/ci.yml` (lines ~10, 20, 248) and lacks `p2/ux2`. Main skips the
shards and runs a serial whole suite under 30/20-min caps: on release commit ee4cce86, check-and-test, parity and
test-tui were cancelled at those caps. Postgres evidence for a unit branch needs a box slot.
## Build
1. Pin every third-party action to a full commit SHA with the tag in a comment; `persist-credentials: false` on
   checkout wherever the job does not push.
2. Integration branches in one place (`p2/v3-forms`, `p2/tools`, `p2/ux1`, `p2/ux2`; a pattern is fine if unit
   branches `p2/ux2-*` stay out of the auto run): push trigger, never-cancel rule and the security job all read it.
3. Main runs the same sharded suite as the integration branches (replacing the capped serial jobs that it duplicates;
   keep contract, projection-determinism, security). Speed budget stays out of CI (owner: release only).
4. `workflow_dispatch` with inputs `parts` (space-separated gate part names) and `postgres` (bool): one job runs
   `dev/gate.sh [--postgres] --part <p>` for each, prints the red-part tail (`dev/gate-red-tail.sh`).
## Tests
`dev/tests` pins: every `uses:` of a non-`actions/` owner is a 40-hex SHA; one branch list; main has the shards; the
dispatch inputs exist. `actionlint` if available on the box, else a YAML load.
## Gate
`just check`; `dev/tests`. Report `docs/reports/P2-UX2/C1.md` ≤15 lines. Prefix `P2-UX2-C1:`.
