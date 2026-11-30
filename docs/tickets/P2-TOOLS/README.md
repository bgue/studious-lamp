# P2-TOOLS: a short tooling wave (speed of the gate, CI, tests, layout lint, restart-proof agents)

Status: planned 2026-11-29 (round 2; plan check answered in `## Plan check`). Process: `docs/build-spec/process-v3.md`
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
Script `dev/demos/P2-TOOLS.sh` (T1 creates the skeleton, every other unit only appends its clause; prints wall time; `PASS clause N` after a real check).
1 T1: `just gate` on a fixture of 3 tiny test dirs; kill it after part 2; rerun: parts 1-2 print `skip (ok)`, part 3 runs.
2 T1: add one UNTRACKED file, then change one tracked file; every `ok` key goes stale and the parts rerun (whole-tree key incl. untracked files, mode and env; see T1).
3 T3: durations before and after on three named slow directories, printed side by side.
4 T4: `gate-changed --dry-run` for a one-file diff lists file-level tests and every confidentiality walk file (package walks by glob).
5 T5: add a hard-coded count pin in a scratch test; `just check` refuses it.
6 T6: `layout.lint` over every page builder passes; a scratch builder with a bare `None` fails with the rule name.
7 T7: `dev/merge-train.sh --dry-run` over two fixture branches prints the merge order; a conflicting one stops the train.
8 T2: `act`-free check: a `yaml.safe_load` parse via `uv run python -c`, plus a script that lists the shards and proves every part is in exactly one and each shard has the postgres service.

## Units
Tier B = builder piece, C = cheapest tier. Spec files in `v3/`. Review per `process-v3.md` rule 4: security only where a Sec row says so.

| Step | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 1 (done) | T1 gate | resumable memory-safe whole-suite gate, parts, ok-keys, shared heavy slots, demo skeleton | B | full | - |
| 1 (done) | T7 restart | process text, `dev/merge-train.sh` | C | full (it merges) | - |
| 1 (done) | T6 lint | `tl_tui.layout.lint(page)` and the sweep test | B | full | - |
| 1 (done) | T4 select | file-level selection in `dev/gate-changed.sh` | B | full + security | walk set (glob) and speed budget always added |
| 2 | T3 speed | one-seam schema template, timeout (signal + outer `timeout`), xdist with `TL_GATE_XDIST` | B | full + security | isolation: no state shared between tests, race-free template |
| 2 | T5 pins | committed pin manifest, `just check` guard on added lines | B | full | - |
| 3 | T2 ci | sharded GitHub Actions workflow with postgres per shard (building now) | C | full | - |

Between waves 1 and 2 the ORCHESTRATOR runs `just gate --fresh` once on `p2/tools` after the T1 merge: it is the durations baseline
(committed as `docs/reports/P2-TOOLS/durations-baseline.txt`, read by T3) and T1's real proof (the fixture proves skip logic, not a 2 h run).

## Order of work and merge order
Joint steps with P2-UX1 (round 3; see its README): step 1 T3 and T5 build with UX1's H1 in the third slot (T1, T7, T6, T4 are merged; the durations baseline step D3 is owner-approved, and xdist/timeout D4). T3 merges ALONE (its `conftest.py` change affects every test; T5 rebases after it, and T1's ok-keys all go stale: expected), then T5. Step 2: T2 (needs T1's part list and T3's `-n` option) with U2 and U1a; U6 takes the first free slot. Steps 3-5 are P2-UX1 only. Whole suite at DONE with the new gate.

## Seams
- T1 and T4 both touch gate scripts: T1 owns `dev/gate.sh` and `dev/lib/heavy.sh`; T4 edits only `dev/gate-changed.sh` and calls `gate.sh` through its documented interface (`--list-parts`, `--part`, PATHS). T4 never merges before T1.
- T1 and T4 share the heavy slots (`tl-heavy.lock`, `tl-heavy.2.lock`) through `dev/lib/heavy.sh`; no third lock.
- T2 consumes T1's `dev/gate.sh --list-parts` for the shard matrix; no second hand-kept list. `dev/gate.sh` keeps only the last `--part`, so a shard loops over its parts.
- T3 changes root `conftest.py`, wraps one function (`tl_adapters.sqlite.uow.create_schema`) and test timeouts: gate-red risk everywhere; it merges alone, whole suite once before merge.
- T4 and T3 share no file (T4 reads `conftest.py` only as a fallback trigger); T4 does not wait for T3.
- T5 touches 10 test files that T3 does not; T5 and T6 share no file. T6 only adds under `packages/tl-tui/`.
- `dev/demos/P2-TOOLS.sh`: T1 creates it; later units append one clause function each (no unit creates it).
- A dependency change (T3) and the process text change (T7) each need an owner APPROVALS line before their merge.

## Security review
One fresh security review for the wave, scoped to the Sec rows, commit range `9e5473c3..p2/tools` head, at DONE. T4 (selection may drop tests): a test proves the walk set (globs `packages/*/tests/*walk*`, `*confidential*`, `test_hidden_sql_size.py`, `tests/confidentiality/test_*walk*.py`, the twin-channel users, `test_hidden_sql_equal_old.py`, `test_paths_equal_old.py`) and `tests/perf` are in every plan, for every diff including a docs-only one, and a root `conftest.py`/`pyproject.toml`/`uv.lock` change selects the whole suite. T3: the template DB is copied (backup API), never shared, built under lock with atomic rename, and no test sees another's rows; the timeout method cannot kill the part. No unit touches access words, routes or confidentiality code.

## Process
T7 text (owner APPROVALS line first, Q6) applies from the wave's second round: builders push `p2/*` after each green step; reviewers write the verdict file incrementally.

## Plan check
Planner-tier check of round 1 (`4 PLANCHK`), answered in round 2. F1-F17 cover both plans; P2-UX1's answers are in its README.

- F1 HI T1 ok-key ignored untracked files, `--postgres`/`TL_PG_URL`/`TL_TEST_ADAPTERS`/`TL_PERF` and pytest args. fixed: key is the sha256 of a temp-index `add -A` write-tree (untracked in, ignored out), mode, the part's full argument list and an env allowlist (PG URL hashed); stored in `.gate/ok/<mode>/<part>`; T1 build 2 and tests 6.
- F2 HI T1 own lock beside gate-changed's two slots allowed 3 heavy runs; `ulimit -v` per process. fixed: T1 reuses `tl-heavy.lock` and `tl-heavy.2.lock` through a shared `dev/lib/heavy.sh`, no third lock; memory cap is a systemd cgroup only (covers xdist workers), `ulimit -v` dropped, exit 137 or `MemoryError` reported as `ge`; T1 build 3-4.
- F3 HI T4 always-set missed 31 package walks; depth cap; root files. fixed: always-set is globbed (`packages/*/tests/*walk*`, `*confidential*`, `test_hidden_sql_size.py`, ...), no depth cap (full closure), root `conftest.py`/`pyproject.toml`/`uv.lock` select the whole suite; T4 build 1-3 and test 5.
- F4 HI T5 pin regex hit 1,111 lines in 325 files. fixed: find step and guard narrowed to `len(<registry-ish>) == N` (N at least 10), guard runs on ADDED lines only, `*walk*` files and `status_code` excluded; T5 build 1 and 4.
- F5 MD T5 `pin()` from the live registry was a tautology. fixed: `pin()` reads the committed manifest only; `just gen` drift in the commit diff is the one place a count change shows; `test_manifest.py` checks names and ints only; T5 build 2-3.
- F6 MD T3 template race, WAL copy, registry mismatch. fixed: build before the first test under `flock` with atomic `os.replace`, copy via the sqlite backup API, per-test registry hash must equal the key else fresh build; T3 build 1.
- F7 MD T3 thread timeout kills the part; `generate.main` cache hides file writes; twice-green proves little. fixed: `timeout_method = signal`; `main` is not cached (only a pure inner step, or the item is dropped); proof is a serial vs `-n 2` pass-set diff; T3 build 2-4.
- F8 MD no durations baseline. fixed: orchestrator runs `just gate --fresh` after the T1 merge and commits `docs/reports/P2-TOOLS/durations-baseline.txt`; it is also T1's real proof; Units section and T3 goal.
- F9 MD T2 shards lacked postgres and `TL_REQUIRE_POSTGRES`; `python -m yaml` invalid. fixed: postgres service and `TL_REQUIRE_POSTGRES=1` per shard (test checks it); clause 8 and the T2 test use `uv run python -c 'import yaml; yaml.safe_load(...)'`.
- F10 MD T4 waited on T3 for no shared file. fixed: W1 T1/T7/T6, W2 T3/T4/T5 (T3 merges alone), W3 T2 plus P2-UX1 wave 1 (U2, U6, U1 after its Q1) in the free slots; Order of work.
- F11 HI U1 people read. see P2-UX1 README (owner question, security review added).
- F12 MD T6 rule 7 duplicated `display.find_technical`; demo scripts made by parallel units. fixed: T6 calls the existing function; T1 creates `dev/demos/P2-TOOLS.sh` and others append (U1 does the same for P2-UX1.sh).
- F13 HI, F14 MD: P2-UX1 only (U3 split into U3a/U3b; U2 one command per screen). see its README.
- F15 MD `lint_known.txt` entries for rules 3-6 unowned. fixed: T6 assigns an owner unit to every entry and reports unowned ones; P2-UX1 adds conditional U7.
- F16 MD no wave security range; T3 Sec row without review; T7 process text without APPROVALS. fixed: Security review states `9e5473c3..p2/tools` head; T3 is `full + security`; T7 needs an owner APPROVALS line before merge (Q6).
- F17 LO T6 tier. fixed: no change, T6 stays a builder piece.

## Round 3 (2026-11-30)
Guidance defects 7 (T2 loops over `--part`, gate.sh unchanged) and 8 (T3 wraps `uow.create_schema`, covering the 260 direct calls) fixed in `v3/T2-ci.md` and `v3/T3-speed.md`; T3 and T2 also carry the speed and CI tips as Notes. T2 is being built: its spec records the corrections the builder already has.
