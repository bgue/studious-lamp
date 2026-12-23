# P2-CI: a gate that finishes in the time of its longest part (CI as the DONE lane, faster parts, free slots)

Status: plan check answered 2026-12-20 (round 1); owner decisions D1 to D8 accepted as written 2026-12-20. Design and all
measurements: `docs/build-spec/ci-sharding-plan.md` (cite it, do not copy it). Process: `docs/build-spec/process-v3.md`
(demo first, units, one review per unit). Trunk `p2/field`, pinned base `be8d99e88`. Branch `p2/ci`; unit branches
`p2/ci-<id>-<slug>`; unit specs in `v3/<id>-<slug>.md`. Board: `STATE.md`.

## Objective
After this increment a whole-suite DONE gate is the CI run of the pushed integration branch (47 min on stale shards, 4.3 to
4.6 hours as the local gate); no local heavy slot is held by it, so a ticket gate never waits behind it (a wait of 1 h 40 min was
seen); the CI shard weights come from measured seconds, refreshed by each run. The CI wall after the split (T4a, T4b) is measured, not
promised: the floor is the largest part plus set-up, and the first hosted run of `p2/ci` sets the real figure. Making the slow
parts cheaper (wave 1, local suite 247 min toward 190) is decided after that measurement, not before.

## Demo (`dev/demos/P2-CI.sh`; T10 builds the skeleton; every unit writes `dev/demos/p2_ci/<unit>.sh`)
Clause script contract: `bash dev/demos/p2_ci/<unit>.sh` prints `ROW <label> | <before> | <after>` lines, ends with `PASS <unit>`,
exits non-zero on a failed check; "before" is read from the pinned base `${BASE:-be8d99e88}` or from a committed file, never typed.
The skeleton calls each clause script in file-name order, prints the rows as one table and the wall time, and exits 1 on any FAIL.
1. T1: `yaml.safe_load` of `ci.yml`: the push list equals `dev/integration-branches.txt` plus `main`; the nightly runs `plan`/`suite`
   and never `just test`; `gate-green` needs `plan`, `suite`, `check-and-test` and not `security`; the dispatch with empty `parts`
   is the full suite.
2. T3a: the key test (a `ci-durations.txt` edit changes no ok-key); the seed lists every current part, marked measured or estimate.
3. T3b: `dev/ci-shards.sh` over the committed file: the largest shard estimate is within 10 percent of the file's largest part
   plus overhead; with the file missing the old baseline path runs (proof test).
4. Hosted run 1 (push of `p2/ci`): wall time and per-shard minutes from check-runs against 47 min / 480 job-minutes (run
   48298690606, 9 Dec); the `gate-green` conclusion; the `security` row read separately.
5. T4a, T4b: `max-parallel` 16 to 20, list-scheduled wall at the committed weights before and after; the part list after the split;
   `test_gate_coverage` still proves every test file is in exactly one part; hosted run 2: wall and longest shard minutes.
6. Wave 1 clauses only if wave 1 is decided: S1 (xdist table lists each part's workers), S2 + T7 (`tests/tools` before and
   after), T5 and T6 (`tl-schema`, `tl-mcp` part times), T8 (walk files under `--dist load`, three runs, same counts).
7. Whole: rows = DONE gate wall (CI), shard-minutes, local slot hours held by a DONE gate (4.3 before, 0 after), and, if wave 1
   ran, the local suite minutes and the ticket-gate always-set minutes.

## Units
Kind: `t` = ticket, `p` = builder piece, `o` = orchestrator writes it (rule text). Review: `l` lite, `f` full.

| Step | Unit | What | Kind | Rev | Sec rows |
|---|---|---|---|---|---|
| 0 | T1 ci | `ci.yml`: push list = integration file + main; full-suite `workflow_dispatch`; nightly runs the shards, not `just test`; aggregator `gate-green`; per-shard `summary-live` upload. Paths: `.github/workflows/ci.yml`, two pinned assertions in `test_ci_shards.py`, new `dev/tests/test_ci_workflow.py`, `dev/demos/p2_ci/t1.sh` | t | f | permissions stay `contents: read`, no secrets |
| 0 | T2 audit | DROPPED: `p2/ci` already holds pypdf 6.21.4 (lock and the `tl-extract` floor, R3 and R3b); the nightly runs on the default branch, whose lock is 6.21.0 (Q2). The hosted run's `security` row is the proof | - | - | no allow or ignore entry is added |
| 0 | T3a durations | `dev/ci-durations.sh` (parse part lines from text, job logs or per-shard artifacts into `<part> <sec> <h\|e>`), the seed file `docs/reports/P2-CI/ci-durations.txt`, the ok-key exclusion for that file in `dev/gate.sh` plus its key test | t | f | the exclusion names exactly that one file; no test or product file leaves the key |
| 0 | T3b weights | `dev/ci-shards.sh` reads the P2-CI file (seconds as measured, no scale; gaps filled; missing file keeps the old baseline x 3.4 path); `test_ci_shards.py` cases updated, new `dev/tests/test_ci_weights.py` | t | l | - |
| 0 | T10 demo | skeleton `dev/demos/P2-CI.sh` and the clause contract above | t | l | - |
| 0 | T9 text | skill rule 3, `04-gates.md` section 1 and 3, process text: DONE gate = CI push, orchestrator reads check-runs, local gate is the fallback. Written by the orchestrator after the first green `gate-green` run | o | - | owner review PENDING |
| 1 (after hosted run 1) | T4a plan fit | `ci.yml` `max-parallel: 20` and `ci-shards.sh 20`; shards heaviest first; step timeouts from the estimate (92 for a part with an `e` row); a whole-part row shared over its chunks; per-part cap = time left in the step, so a stuck part dumps and reports; `dev/tests/test_ci_fit.py` | t | f | `ci.yml` permissions and actions unchanged |
| 1 (after hosted run 1) | T4b split | `chunk_count` 2 for mod-documents, tl-mcp, mod-models, tl-core, tl-web; `ci-durations.txt` refreshed from run 50699009122 by the T3a tool (never by hand); `test_ci_split.py`; coverage test | t | f | every test file in exactly one part |
| 2? | S1 xdist | per-part xdist table in a data file read by `dev/gate.sh` (replaces the `case part_dir` block) and by `dev/ci-shards.sh`; no `--lane`, no `--stop-on-red`, no fast-parts-first | t | f | one-session rule, memory cap unchanged |
| 2? | S2 world | demo-world cache in `tests/tools/conftest.py` (key = generator and schema source hash plus every `TL_*`; copy by the backup API; exclusive build lock, atomic rename); no root conftest seam, no serial CI barrier | p | f + sec | no test sees another's rows; a cache hit equals a fresh build (proof test) |
| 2? | T5 schema | `tl-schema` `test_generate.py`, `test_offline_classes.py`: module fixture with its own generate-once tree (not S2); mutating cases copy | t | l | - |
| 2? | T6 mcp | `tl-mcp` `test_dev_gen.py`, `test_dev_seed.py`: one generated copy per module; one line in S1's table if S1 landed | t | l | - |
| 2? | T7 tools | the 18 `tests/tools/test_demo_project_*.py` files use the S2 cache (mechanical) | t | l | determinism tests still build twice |
| 2? | T8 walks | `test_twin_walk`, `test_plain_walk`, api `test_confidentiality_walk`: per-viewer parametrization safe for `--dist load`; may start in step 0 (no dependency) | t | f + sec | no assertion changed or dropped; reviewer diffs the assertions |

`2?` rows are a decision after hosted run 2 (what the measured longest shard says), not scheduled. 11 live units after T2, one
builder piece; at most 2 heavy items per batch while other agents run (`01-tiers.md`, skill rule 6).

## Order of work and merge order
Step 0: orchestrator adds `integration p2/ci` to `dev/integration-branches.txt` first (the base of every unit; units never edit
it). Batch 1 = T1 and T3a (disjoint files). Batch 2 = T3b and T10 (T3b needs T3a's seed and T1 merged because both edit
`test_ci_shards.py`). Merge order T1, T3a, T3b, T10. Orchestrator merges `.github` and rule edits under the standing delegation (Human
gates). Push `p2/ci` once: hosted run 1, read `check-runs`; first green `gate-green` run -> orchestrator writes T9. Then T4a and T4b (batch 3; tl-web is
over 20 minutes hosted, so it is split), merge T4a then T4b, push, hosted run 2. After run 2 the owner and orchestrator decide
wave 1 on the measured table. If wave 1 runs: S1 and S2 first and alone, then T5 to T8 (T5, T6, T8 need neither; T7 needs S2; stack
T7 on S2 only if S2 lands).

## Seams
- `dev/gate.sh`: T3a edits one pathspec line in `tree_hash` and its header comment; T4b edits `chunk_count`/`alone_files`; S1
  (if run) owns the `case part_dir` block. One at a time in that order.
- `dev/ci-shards.sh` and `dev/tests/test_ci_shards.py`: T1 (two pinned assertions), T3b, T4a, S1 (the table read; listed in S1's
  paths). One at a time in that order.
- `ci-durations.txt`: T3a creates it, T4b refreshes it (tool output only).
- `dev/integration-branches.txt`: OWNER file, written by the orchestrator only.
- S2 owns `tests/tools/conftest.py`; no other unit edits it. T8 and T7 share no file.

## Human gates
Owner decisions D1 to D8 (defaults in force; `docs/build-spec/ci-sharding-plan.md` section 8): D1 DONE gate = CI run of the
pushed integration branch, local fallback kept; D2 push runs on the integration list plus the default branch; D3 nightly runs the
shards; D4 always-set stays on ticket gates; D5 no third local lock; D6 repository public, no minutes cap; D7 required check
`gate-green` not set; D8 `--dist load` for the three walk files after 3 clean runs.

| Change | Rule |
|---|---|
| `.github/*`, `.claude/*`, `docs/build-spec/*`, `AGENTS.md`, and every path `dev/approval-class.sh` calls gates-and-rules (`dev/*.sh`, `dev/lib/*`, `dev/tools/*`, `dev/tests/*`, the two list files) or permission-pin (`tests/tools/*` that is not a test file, so S2's conftest) | the unit report and the APPROVALS line say `owner review PENDING`; the orchestrator merges into `p2/ci` only under the standing merge delegation; the merge of `p2/ci` into `p2/field` or the default branch stays the owner's |
| T1, T9 | always `owner review PENDING` (T9's rule text is written by the orchestrator, never a unit) |
| `uv.lock` or a dependency | none planned (T2 dropped); any lock edit in a unit is a stop |

## Rules added by the plan check
- Integration branches are pushed at checkpoints and for DONE only: one hosted push is 40 shards (about 480 job-minutes). Unit
  branches are never pushed to a listed branch.
- The orchestrator reads `gh api repos/{owner}/{repo}/commits/<sha>/check-runs --paginate`: `gate-green` is the verdict of the
  suite; `security` is a separate row it reads (it is not in `gate-green`).
- Step 0 merges stale every local ok-key (`.github` and non-report files are in the key): the orchestrator merges step 0 into
  `p2/ci` only when no whole-suite local gate is running.

## Plan check (2026-12-20; findings F1 to F15 from the planner-tier pass, answered)
| # | Sev | Answer |
|---|---|---|
| F1 | HI | No hosted run on a unit branch. The orchestrator adds `integration p2/ci` to the OWNER file `dev/integration-branches.txt` (units never edit it); T1 adds the full-suite `workflow_dispatch`; the first hosted run is of `p2/ci` (push, or `gh workflow run ci.yml --ref p2/ci`). Units T1 and T3b: demo rows 1 to 3 are file checks, row 4 is the hosted run. |
| F2 | HI | OWNER-class paths (`.github/*`, `.claude/*`, `docs/build-spec/*`, `AGENTS.md`): see Human gates. T1 and T9 log `owner review PENDING`; the orchestrator writes T9. Widened by this round: `dev/approval-class.sh` also classes every `dev/*.sh`, `dev/lib`, `dev/tools`, `dev/tests` as gates-and-rules, so T3a, T3b, T4, S1 carry the same line (Q3 in STATE.md asks the orchestrator to confirm the delegation covers them). |
| F3 | HI | Accepted. Wave 1 does not shorten the CI wall (longest part tl-web about 26 min, mod-documents 36 min hosted). Order: T1, T3a, T3b, hosted run 1, T4, hosted run 2; wave 1 is decided on the measured table; the unsupported 35-minute figure is dropped from this file. |
| F4 | MD | Accepted. S1 = the per-part xdist table in a data file (replaces the `case part_dir` block in `dev/gate.sh`, also read by `ci-shards.sh`). `--lane`, `--stop-on-red`, fast-parts-first are dropped. S1 is a ticket, `review: f`. |
| F5 | MD | Accepted. The world cache lives in `tests/tools/conftest.py`; tl-schema gets its own module fixture in T5; no root conftest seam, no serial CI barrier. |
| F6 | MD | Accepted. Each unit writes `dev/demos/p2_ci/<unit>.sh` under the contract in Demo; T10 owns only the skeleton. |
| F7 | HI | Changed by evidence: the nightly `security` failure (pypdf 6.21.0, seven advisories fixed in 6.21.3/6.21.4) is on the default branch's lock. `git show` of `p2/ci`'s `uv.lock` already has pypdf 6.21.4 and `tl-extract` has the floor `>=6.21.4`. A lock bump on `p2/ci` would be a no-op, so T2 is dropped (no builder spent). The nightly stays red until the default branch gets the lock and the workflow: an owner-held merge (Q2). Proof: the `security` row of hosted run 1. |
| F8 | HI | `gate-green`: `needs: [plan, suite, check-and-test]`, `if: always()` (and the full-suite event condition), fails unless each result is `success`; `check-and-test` therefore also runs on a full-suite dispatch. Each shard uploads `.gate/summary-live.txt` as `summary-live-<shard id>` (pinned upload-artifact, `if: always()`, hidden files on); T3a's `--run` reads them with `gh run download`. New test cases go in new files (`test_ci_workflow.py`, `test_ci_weights.py`, `test_ci_durations.py`), not in `test_ci_shards.py`; T1 and T3b only edit the assertions the change breaks. |
| F9 | MD | `gate-green` does not need `security`; the orchestrator reads `security` as its own row. |
| F10 | HI | T3a adds `:(glob)docs/reports/*/ci-durations.txt` to the key exclusions in `dev/gate.sh` with a test in `test_gate_keys.py` (guard test `excluded()` and its allow lists are not edited: the guard names `.md` files only). Accepted risk: a tests result of `dev-tests` can stale after a durations refresh; T3b's tests therefore use `tmp_path` files for every numeric assertion and only structure on the committed file. The orchestrator merges step 0 only when no whole-suite local gate runs. |
| F11 | MD | T3a seeds the file from run 48298690606's shard job logs (`gh api`), marked `h`, plus the 15 Dec local seconds (`/home/user/wt/done-gate/.gate/summary-live.txt`, lines 42 to 118) times the median hosted/local ratio for current parts the hosted run lacks, marked `e`; a part in neither is absent. T3b: gaps = sibling average, else file count x measured seconds per file; the baseline x 3.4 stays only as the missing-file path. T4 commits the refreshed file with its renames. |
| F12 | MD | Rule added (Rules): integration branches are pushed at checkpoints and DONE only; the orchestrator reads check-runs. |
| F13 | LO | T9 merges after the first green `gate-green` run. `dev/ci-shards.sh` is listed under S1's paths and in Seams. |
| F14 | LO | Base pinned: `be8d99e88` (trunk `p2/field`), in STATE.md and above. DONE security review scope is in Security review. |
| F15 | LO | T8 may start in step 0; T5 to T8 stack on S2 only if S2 lands (only T7 needs it). |

## Plan check follow-up, round 2 (2026-12-21; hosted run 1 of `p2/ci`, id 50699009122, commit dc742a7f2)
Read from the jobs API (`gh api repos/bgue/studious-lamp/actions/runs/50699009122/jobs`) and the shard-11 job log; the summary artifacts could not be downloaded from the supervisor box (blob host refused), so `dev/ci-durations.sh --logs` was used.
| # | Finding | Answer |
|---|---|---|
| R1 | Wall 55.5 min, 619 shard-minutes (22 shards, 16 ran at once, six started 19 to 30 min late). The cap is OUR `max-parallel: 16` in `ci.yml`, not a runner limit: the other jobs ended within 3 min and 18 ran at most. Replaying the measured job minutes: 16 slots in id order 55.2, 16 slots heaviest first 46.4, 20 slots 42.8 | The claim "CI wall 25 min" is withdrawn. Wall = max(longest shard, total shard-minutes / slots) plus the queue tail. At 619 shard-minutes and 20 slots the floor is 31 min; 25 min needs 500 shard-minutes or fewer, or more slots than the hosted Free plan allows (20 concurrent, documented). T4a: 20 slots, 20 shards, heaviest first; T4b: split the five longest parts. The figure is measured by hosted run 2, not promised |
| R2 | Seed weights were stale: tl-core 335 s in the file, 1568 s measured; mod-models 744 (estimate) vs 1606; tl-web 564 vs 1412; tests-tools-3 393 vs 904. Three shards ran 38 to 41 min against the 42-min step: shard-16 (tl-core), shard-1 (mod-documents 2384 s, 39.9 min), shard-10 (mod-models). Hosted/local ratio per part runs 0.9 to 14 (median about 3) | T4b refreshes the file by tool from this run. Timeouts follow the estimate (T4a), so a shard keeps headroom under its step; parts with an `e` row get the long timeout |
| R3 | shard-11 timeout: tl-api-5 took 894 s, then tests-confidentiality-3 ran 27 min without a result line and tests-reports never started. Local sqlite: tl-api-5 227 s, tests-confidentiality-3 182 s (208 tests), tests-reports 243 s. The Postgres log shows steady page writes to the end (checkpoints 3231, 4165, 4568 buffers), so the part was working, not stopped; its chunk gained `test_rt1_walk.py` (25 tests, five readers each) after the 9 Dec seed. Slow or hung is not decidable from the job log: the part log is in artifact `gate-shard-11` (1.6 KB, not readable here) | Decision: no estimate is typed in. T4b gives the part an `e` row (local x median ratio) from the tool, T4a gives its shard the long timeout and a part cap equal to the time left in the step, so a repeat prints the thread dump and the red tail. The orchestrator reads `gate-shard-11` (`gh run download 50699009122 -n gate-shard-11`) and settles hung vs slow before run 2; a real hang is a P2-FIELD or RT1 test defect, not a CI ticket |
| R4 | mod-documents solo: 39.9 min of the 42-min step (hosted 4.4x local) | Split in two (T4b); T4a scales the step with the estimate |
| R5 | The per-shard `summary-live` artifacts exist for all 22 shards; the job log prints `slowest tests` only for finished parts | Unchanged; the part cap (T4a) makes an unfinished part print its own tail |

## Risks (named, with the unit that holds the answer)
Nightly stays red until the default branch is updated (owner merge; the hosted run of `p2/ci` is the proof). Hosted speed drift
(durations are a hint; timeouts stay). Flaky ordering under `--dist load` (T8, if run). Cache sharing the ledger file (S2, if
run: copies only, proof test, security review). A durations refresh does not change local ok-keys (T3a), so a stale-pass risk
of `dev-tests` is held by T3b's fixture-only numeric tests. A red DONE gate costs a full CI rerun, not a 4 h local one. Splitting
parts stales ok-keys once (T4b).

## Security review
One review at DONE, scoped to the Sec rows and the range `be8d99e88..p2/ci` head: `ci.yml` permissions and secrets (T1: `contents:
read` only, no secret, the one token use unchanged, no `NO_COLOR`); the key exclusion names one file (T3a); and, only if wave 1
ran, S2 isolation and cache use across units (T5 to T7 consume it), T8 walk assertions.

## Process
Builders and tickets push only their own `p2/ci-*` branch; the orchestrator pushes `p2/ci` at a checkpoint. Each unit's report
(at most 15 lines) states its demo rows. No unit runs the whole suite locally: the CI run is the proof.
