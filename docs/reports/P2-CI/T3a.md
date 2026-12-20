# Report — P2-CI-T3a

Branch: `p2/ci-t3a-durations`   Commit(s): one commit, subject `P2-CI-T3a: measured part seconds, durations tool, seed, ok-key exclusion`
Review class: `owner review PENDING` (`dev/*.sh`, `dev/tests/*`: gates-and-rules; merge is the owner's under the standing delegation).

## Deviations
- This report (`docs/reports/P2-CI/T3a.md`) is outside the ticket's Allowed paths. It is written and committed because the caller asked for it at that path.
- `dev/ci-durations.sh --run` passes `-R "$repo"` to `gh run download`. The ticket's literal command omits it; without it the call depends on the working directory being the repository.
- Seed header line 1: the ticket's `# ci-durations: <part> <hosted seconds> <h measured | e estimate>` is read as a format description, so the line is written as `# ci-durations: <part> <seconds> <h measured | e estimate>`.
- Exit 1 ("finding") is defined by me: unreadable input, a failed `gh` call, no part line in a `--text` input, an estimate needed with no part in both files. The ticket names exit 1 without defining it.
- Whole seconds are rounded half up (`int(x + 0.5)`); the ticket says only "whole seconds".
- `dev/gate.sh`: only the two edits of step 3 (header comment (b) gained the phrase "the P2-CI seed docs/reports/*/ci-durations.txt"; one `git rm` pathspec line added). No other line changed.
- First `just check` failed on ruff E501 in my new Python test files (lines over 100 columns). I wrapped or shortened those lines; no test logic changed. The second `just check` passed.

## Changed files
- `dev/ci-durations.sh` — new. Modes `--text`, `--logs`, `--run`, `--seed`; exit 0 ok, 1 finding, 2 usage.
- `dev/tests/test_ci_durations.py` — new, 10 tests; fake `gh` on `PATH` from `tmp_path`, no network.
- `dev/tests/test_gate_keys.py` — `test_ci_durations_edits_change_no_key` added after the reports test. Guard test and its allow lists untouched.
- `dev/gate.sh` — the two edits above.
- `docs/reports/P2-CI/ci-durations.txt` — new seed: 3 header lines, 72 `h` rows, 1 `e` row.
- `dev/demos/p2_ci/t3a.sh` — new demo clause (contract rows, `PASS T3a`).
- `docs/reports/P2-CI/T3a.md` — this report.

## Seed (`docs/reports/P2-CI/ci-durations.txt`)
- Hosted: run 48298690606, 40 `suite (...)` job logs fetched with `gh api` REST (read-only). 72 `exit 0` part lines. Spot checks against the raw logs: `tl-web` 564.42 s and `mod-documents` 2127.35 s match.
- Local: 15 Dec lines 42 to 118 of `/home/user/wt/done-gate/.gate/summary-live.txt`, 71 `exit 0` rows (`tl-web` and `tests-services` were `exit 1` locally and have no local row).
- Overlap of names: 70 parts. Median hosted/local ratio: 2.31.
- Estimate (only part in LOCAL and not HOSTED): `mod-models 744 e` (local 322 s x 2.31).
- Hosted wins where both exist (`h`).
- Current parts with no row: 6 of 79. `mod-assign`, `mod-channel`, `mod-route` have no part line in either source. `tests-bench`, `tests-ext_demo`, `tests-golden` ended `exit 5` (no tests) in both, which the `exit 0` rule excludes. T3b's gap rule must cover these.

## Commands and output
- `just check`: EXIT=0 (first run had ruff E501 in the new test files, wrapped; second run clean).
- `pytest dev/tests/test_ci_durations.py dev/tests/test_gate_keys.py`: 17 passed.
- `bash dev/demos/p2_ci/t3a.sh`: seed rows 0 to 73, measured/estimated 72/1, parts without a row 6, ok-key on a durations edit changes to unchanged; `PASS T3a`.

## Tests added
`dev/tests/test_ci_durations.py` (10 tests: text rules and duplicates, stdin, no part line, `--logs` and `--run` through a fake `gh`, `gh` failure, usage errors, seed rules); `dev/tests/test_gate_keys.py::test_ci_durations_edits_change_no_key`.

## Learnings (proposed)
- `gh auth status` reported "The token in GH_TOKEN is invalid" while `gh api` REST calls succeeded in this session. Judge access by one read-only call, not by `auth status`.
- A part with no tests (`exit 5`) produces no `exit 0` line and so no seed row. Silence in a seed is not evidence the part is fast.

## Open questions / Blocked
- None blocking. Acceptance commands pass.
- For T3b: `mod-assign`, `mod-channel`, `mod-route` (no measurement anywhere) have no seconds; the gap rule must decide their weight (the ticket's "sibling average, else file count x measured seconds per file" applies only where a file count exists).
- Owner review PENDING for `dev/ci-durations.sh`, `dev/gate.sh`, `dev/tests/*`.
