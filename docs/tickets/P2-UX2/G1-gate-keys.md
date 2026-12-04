# P2-UX2-G1 · gate parts keyed by their own inputs; live results; scratch cleanup; fast gate fixed
kind: piece · review: full · branch `p2/ux2-g1` · base `p2/ux2`. Process: `docs/build-spec/process-v3.md` section 2.

## Why
`dev/gate.sh` keys `.gate/ok/<mode>/<part>` by the whole working-tree hash (lines ~172-232), so a one-line test or doc
commit re-runs every part (three 5-6 h re-runs last release). A 2 h kill leaves no summary; dead runs leave 5-8 GB
`/tmp/pt-gate-<pid>-<part>` dirs. `dev/gate-changed.sh` defaults its base to the old forms branch (plans the whole
suite on trunk) and runs the speed budget every time (owner: release only).

## Build
1. Per-part key = sha256 of: the tree hash of every tracked+untracked non-ignored file EXCEPT (a) `test_*.py` files
   outside this part's own paths, (b) `docs/**` other than files any code or test reads (check: schema lives where?
   keep anything under a path the code loads), (c) `.github/**`; plus mode, args and the TL_* line as today. So helper
   modules, conftests, fixtures and snapshots anywhere stay in every key, and any product or schema change re-runs
   everything. No import-graph keying. Document the rule in the script header.
2. Print `part <name>: exit N, <summary>` to the terminal AND append it to `.gate/summary-live.txt` as each part
   ends (flushed), so a killed run still shows what passed.
3. At start, remove `/tmp/pt-gate-<pid>-*` dirs whose pid is not alive (exact paths; never `/tmp/pytest-of-root`,
   never a live pid's dir); log each removal.
4. `gate-changed.sh`: default base = merge-base of HEAD and `origin/main` (else `main`); drop the perf step.
## Tests
`dev/tests`: a fixture repo shows (i) changing a `test_*.py` of part B keeps part A's key, (ii) changing a helper,
conftest, product file or schema changes every key, (iii) a docs/reports edit changes no key, (iv) a dead-pid dir is
removed and a live one kept, (v) gate-changed plans no perf step and uses main as base.
## Gate
`just check`; `dev/tests`; one real part twice (`bash dev/gate.sh --part tests-integration` then a docs commit then
again: second run skips). Report `docs/reports/P2-UX2/G1.md` ≤15 lines. Prefix `P2-UX2-G1:`.
