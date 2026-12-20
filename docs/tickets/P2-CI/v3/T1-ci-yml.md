# P2-CI-T1 · ci.yml: push list from the integration file, full-suite dispatch, shard nightly, gate-green, summary upload
Status: ready · Tier: haiku · review: full · Labels: ci, tests · Depends on: `integration p2/ci` committed in `dev/integration-branches.txt` (orchestrator)
Branch `p2/ci-t1-ci-yml` · worktree `/home/user/wt/ci-t1` · base `p2/ci` · prefix `P2-CI-T1:`
Process: `docs/build-spec/process-v3.md`. Plan: `docs/tickets/P2-CI/README.md` (Plan check F1, F8, F9, F12). Merge is OWNER class: the
report and the commit body say `owner review PENDING`.

## Goal
`.github/workflows/ci.yml` runs the shards on every listed branch and on the nightly, on demand for the whole suite, and ends in one
job, `gate-green`, whose result says whether the whole suite is green. Nothing else in the workflow changes.

## Facts (read from the base)
- Push list today: `[main, p2/v3-forms, p2/tools, p2/ux1, p2/ux2]` (line 11). It must equal `main` plus every branch named on an
  `integration <b>` or `default <b>` line of `dev/integration-branches.txt` (comments start `#`). YAML cannot read a file: the list
  is literal and a test compares the two. No wildcard, no unit branch.
- `check-and-test` runs `just check` always and `just test` when the event is neither push nor dispatch (this includes the
  nightly): that serial `just test` is what times out nightly.
- `plan` and `suite` run on `push` only. `parts` (named parts by hand) runs on any dispatch and `inputs.parts` is required.
- The upload pin is `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4`; copy it, add no other action.

## Change (exactly this)
1. `on.push.branches`: the list above. `on.workflow_dispatch.inputs.parts`: `required: false`, `default: ""`; description says empty
   means the whole suite. `postgres` input stays.
2. One condition `FULL` = `github.event_name == 'push' || github.event_name == 'schedule' || (github.event_name == 'workflow_dispatch' && inputs.parts == '')`.
   `plan` and `suite` (via `needs: plan`) and `gate-green` use it. `check-and-test` runs when
   `github.event_name != 'workflow_dispatch' || inputs.parts == ''`. Its `just test` step runs only on `github.event_name == 'pull_request'`.
   The `parts` job runs only when `github.event_name == 'workflow_dispatch' && inputs.parts != ''`.
   Leave `parity`, `test-tui`, `projection-determinism`, `contract`, `security` as they are.
3. `suite`: after the step "slowest tests of the shard" add a step with `if: always()` using the pinned upload-artifact:
   `name: summary-live-${{ matrix.shard.id }}`, `path: .gate/summary-live.txt`, `include-hidden-files: true`,
   `if-no-files-found: ignore`, `retention-days: 30`. The existing `failure()` upload stays.
4. New job `gate-green` (last job; no checkout, no permissions block, `runs-on: ubuntu-latest`, `timeout-minutes: 5`):
   `needs: [plan, suite, check-and-test]`, `if: always() && (FULL)`. One step with
   `env: PLAN: ${{ needs.plan.result }}`, `SUITE: ${{ needs.suite.result }}`, `CHECK: ${{ needs.check-and-test.result }}` and a `run:`
   that prints the three, then `[ "$PLAN" = success ] && [ "$SUITE" = success ] && [ "$CHECK" = success ]` with `gate: PASS` / `gate: FAIL`,
   exit 1 otherwise. It never needs `security` (the orchestrator reads that row on its own).
5. Update the header comment of the push list to say the list mirrors `dev/integration-branches.txt` (test-enforced).
Permissions stay `contents: read` at the top; no job gets a permissions key; no secret is added; the token stays only in the pin-guard fetch.

## Context (read these, nothing else)
`.github/workflows/ci.yml`, `dev/integration-branches.txt`, `dev/tests/test_ci_shards.py` (helpers at lines 1-34; the cases at
91-96, 143-148, 188-207), `docs/tickets/P2-CI/README.md` (Demo contract). `may explore: none`.

## Allowed paths
- `.github/workflows/ci.yml`
- `dev/tests/test_ci_workflow.py` (create)
- `dev/tests/test_ci_shards.py` (edit ONLY the assertions this change breaks: `test_workflow_parses_and_triggers` branch list,
  `test_plan_job_uses_the_script_and_main_runs_the_shards_not_the_serial_suite`, `test_serial_duplicates_are_off_on_push...` if it breaks,
  `test_one_branch_list_unit_branches_stay_out...` the `p2/ux2` lines; keep each case's intent; list them in the report)
- `dev/demos/p2_ci/t1.sh` (create)

## Tests to add (`dev/tests/test_ci_workflow.py`; import the helpers by copying the 3-line `_workflow()`; `yaml.safe_load`; no network)
1. push branches == `{main}` plus the file's `integration`/`default` names, as sets, no `*`, and `p2/ci` is in it.
2. `inputs.parts` not required, default `""`; `plan`, `gate-green` conditions contain `inputs.parts == ''` and `schedule`; the `parts` job condition contains `inputs.parts != ''`; the `just test` step condition is exactly `github.event_name == 'pull_request'`.
3. `gate-green`: `set(needs) == {plan, suite, check-and-test}`, `if` starts with `always()`, `security` not in needs, no `actions/checkout` step. Run its `run:` script with `bash -c` and env results: all `success` -> exit 0; any one of `skipped`, `failure`, `cancelled` -> exit 1 (parametrize over each job x each bad value).
4. `suite` has the summary step: `if == always()`, same pinned sha as the other upload, `path == .gate/summary-live.txt`, name contains `summary-live-` and `matrix.shard.id`.
5. security: top-level `permissions == {"contents": "read"}`; no job has `permissions`; the text has no `secrets.`; no `NO_COLOR` env.

## Demo clause (`dev/demos/p2_ci/t1.sh`, contract in the plan README)
`BASE=${BASE:-be8d99e88}`; with `git show $BASE:.github/workflows/ci.yml` and the working file print `ROW push branches | <n> | <n>`,
`ROW nightly runs just test | yes | no`, `ROW gate-green needs | none | plan,suite,check-and-test`, `ROW full-suite dispatch | no | yes`, then `PASS T1`. Compute every value with `uv run python -c` and `yaml.safe_load`; exit 1 if a value is not as stated.

## Acceptance (run all; paste the last lines)
```
just check
uv run pytest dev/tests/test_ci_workflow.py dev/tests/test_ci_shards.py -q
bash dev/demos/p2_ci/t1.sh
```
Expected: all pass; the demo prints four rows and `PASS T1`. Gate: `just gate dev/tests` is the reviewer's summary (the gate-runner runs it).

## Escalation triggers
Stop and report *Blocked* if: `dev/integration-branches.txt` has no `integration p2/ci` line (the orchestrator adds it first); a change would need a
second copy of the branch list; any other job would need an edit; the YAML needs a secret, a write permission or a new action.
