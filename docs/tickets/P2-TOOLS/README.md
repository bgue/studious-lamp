# P2-TOOLS: a short tooling wave (speed of the gate, CI, tests, layout lint, restart-proof agents)

Status: planned 2026-11-29 (round 1; plan check requested, see `## Plan check`). Process: `docs/build-spec/process-v3.md`
(units, demo first, one review per unit). Owner said "Proceed" on: tooling wave first, then the screen fixes
(`docs/tickets/P2-UX1/README.md`). Board: `STATE.md`. Branch `p2/tools` cut from `p2/v3-forms` @9e5473c3; unit
branches `p2/tools-<id>-<slug>`, worktrees `/home/user/wt/tp/<id>`. Prototype to read first: `/home/user/wt/tools/chunk-gate.sh`.

## Objective
After this wave a whole-suite run on the 16 GB box cannot be lost to an OOM or a restart (it resumes at the failed
part), two worktrees queue instead of colliding, a unit's fast gate runs only the tests its diff can affect, the
suite itself is faster, CI shards the suite and finishes inside its timeout, the screens have a text lint that
catches the layout defects the owner found by eye, count pins stop breaking unrelated tickets, and a restarted
agent loses at most one green step.

## Demo (acceptance of the wave; each unit adds clauses, none may break one)
Script `dev/demos/P2-TOOLS.sh` (a unit adds its clause; prints wall time; `PASS clause N` after a real check).
1 T1: `just gate` on a fixture of 3 tiny test dirs; kill it after part 2; rerun: parts 1-2 print `skip (ok)`, part 3 runs.
2 T1: change one tracked file; the dependent parts rerun, the `ok` keys of others stay valid only if the tree hash covers them (see T1).
3 T3: durations before and after on three named slow directories, printed side by side.
4 T4: `gate-changed --dry-run` for a one-file diff lists file-level tests and every confidentiality walk file.
5 T5: add a hard-coded count pin in a scratch test; `just check` refuses it.
6 T6: `layout.lint` over every page builder passes; a scratch builder with a bare `None` fails with the rule name.
7 T7: `dev/merge-train.sh --dry-run` over two fixture branches prints the merge order; a conflicting one stops the train.
8 T2: `act`-free check: `python -m yaml` parse plus a script that lists the shards and proves every test dir is in exactly one.

## Units
Tier B = builder piece, C = cheapest tier. Spec files in `v3/`. Review per `process-v3.md` rule 4: security only where a Sec row says so.

| Wave | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 1 | T1 gate | resumable memory-safe whole-suite gate, parts, ok-keys, lock | B | full | - |
| 1 | T7 restart | process text, `dev/merge-train.sh` | C | full (it merges) | - |
| 1 | T6 lint | `tl_tui.layout.lint(page)` and the sweep test | B | full | - |
| 2 | T3 speed | schema template copy, schema-gen cache, per-test timeout, xdist | B | full | isolation: no state shared between tests |
| 2 | T2 ci | sharded GitHub Actions workflow | C | full | - |
| 2 | T5 pins | pin manifest, snapshot test, `just check` guard | B | full | - |
| 3 | T4 select | file-level selection in `dev/gate-changed.sh` | B | full + security | the confidentiality walk set and speed budget are always added |

## Order of work and merge order
T1, T7, T6 in parallel (3 slots). Merge T1, T7, T6. Wave 2: T3 merges ALONE (its `conftest.py` change affects every test; every other open
branch rebases after it), then T2 (needs T1's part list), then T5. Wave 3: T4 after T1 and T3. Whole suite at DONE with the new gate.

## Seams
- T1 and T4 both edit `dev/gate*.sh`: T1 owns `dev/gate.sh`; T4 edits only `dev/gate-changed.sh` and calls `gate.sh` through its documented interface (`--list-parts`, `--part`, PATHS). T4 never merges before T1.
- T2 consumes T1's `dev/gate.sh --list-parts` for the shard matrix; no second hand-kept list.
- T3 changes root `conftest.py` and test timeouts: gate-red risk everywhere; it runs alone, the whole suite once before merge, and T1's ok-keys all go stale (expected: the tree hash changes).
- T5 touches 10 test files that T3 does not; T5 and T6 share no file. T6 only adds under `packages/tl-tui/`.
- A dependency change (T3) needs an APPROVALS line before the merge.

## Security review
Only T4 (selection may drop tests): a test proves the walk set (`tests/confidentiality/test_*walk*.py`, the twin-channel users, `test_hidden_sql_equal_old.py`, `test_paths_equal_old.py`) and `tests/perf` are in every plan, for every diff including a docs-only one. T3: reviewer checks the template DB is copied, never shared, and no test sees another's rows. No unit touches access words, routes or confidentiality code.

## Process
T7 text applies from the wave's second round: builders push `p2/*` after each green step; reviewers write the verdict file incrementally.

## Plan check
Requested (`4 PLANCHK`): 7 units plus UX1 exceed the ten-ticket line together.
