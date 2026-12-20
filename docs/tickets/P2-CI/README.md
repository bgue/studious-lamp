# P2-CI: a gate that finishes in the time of its longest part (CI as the DONE lane, faster parts, free slots)

Status: planned 2026-12-20 (design only; plan check pending; owner decisions D1 to D8 below carry defaults). Design and all
measurements: `docs/build-spec/ci-sharding-plan.md` (cite it, do not copy it). Process: `docs/build-spec/process-v3.md`
(demo first, units, one review per unit). Branch `p2/ci`, cut from the head of the then-current integration branch; unit
branches `p2/ci-<id>-<slug>`. Board: `STATE.md` (created at the first round).

## Objective
After this increment a whole-suite DONE gate is the CI run of the pushed integration branch and takes about 25 minutes (47
today on stale shards, 4.3 to 4.6 hours as the local gate); no local heavy slot is held by it, so a ticket gate never waits
behind it (a wait of 1 h 40 min was seen); the slow parts are cheaper (the local suite about 190 minutes, from 247), and the
CI shard weights come from measured seconds, refreshed by each run.

## Demo (`dev/demos/P2-CI.sh`; T10 creates the skeleton first, every unit appends one clause; prints wall time)
Measured, never promised: each clause prints before and after side by side from files the units commit.
1. T1: `yaml.safe_load` of `ci.yml`; the push branch list equals `dev/integration-branches.txt` plus the default branch; the
   nightly job uses the `plan`/`suite` shards, not `just test`; `gate-green` needs every part of `--list-parts`.
2. T3: `dev/ci-shards.sh` over the committed `docs/reports/P2-CI/ci-durations.txt` prints shards whose largest estimate is within
   10 percent of the file's own largest part; with the file missing it falls back to the old weights (proof test).
3. T1/T3 (needs the push): one hosted run on the integration branch; the report records its wall time and the per-shard minutes
   from check-runs (`gh api .../check-runs`), against 47 min / 480 job-minutes (run 48298690606, 9 Dec).
4. S2 + T7: `tests/tools` before and after (32.8 min in the 15 Dec gate; part lines from two gate runs, same tree).
5. T5 and T6: `tl-schema` and `tl-mcp` part times before and after (11.2 and 16.5 min).
6. S1: the xdist table lists each part's workers; `--stop-on-red` ends a fixture gate at the first red part; the lane name
   appears in the live summary line.
7. T8: the three walk files under `--dist load`: three consecutive runs, same pass counts, same assertions (diff of the test
   files shows only parametrization and fixture scope).
8. T4: part list after the split; `test_gate_coverage` still proves every test file is in exactly one part; the hosted run's
   longest shard minutes printed.
9. Whole: the final table, rows = DONE gate wall (CI), local suite minutes, ticket-gate always-set minutes, local slot hours
   held by a DONE gate (4.3 before, 0 after).

## Units
Tier B = builder piece (full review), C = cheapest tier ticket (lite review unless a Sec row says full). Spec files go in `v3/`.

| Step | Unit | What | Tier | Review | Sec rows |
|---|---|---|---|---|---|
| 0 | T1 ci | `ci.yml`: push branches from `dev/integration-branches.txt` (+ test), nightly runs the shards instead of `just test`, aggregator job `gate-green`, durations uploaded; paths: `.github/workflows/ci.yml`, `dev/tests/test_ci_shards.py` | C | full (CI file) | no secrets, permissions stay `contents: read` |
| 0 | T2 audit | read the failing `just audit-deps` step of the nightly; fix by a lock change or report `Blocked` with the advisory (no ignore list without an owner line) | C | lite | no dependency named in the ticket is added |
| 0 | T3 weights | `dev/ci-shards.sh` reads measured hosted seconds from `docs/reports/P2-CI/ci-durations.txt` (no scale factor); one refresh from the first run; `dev/tests/test_ci_shards.py` cases | C | lite | - |
| 0 | T9 text | skill rule 3, `04-gates.md` section 1 and 3, process text: DONE gate = CI push, orchestrator reads check-runs, local gate is the fallback (after owner D1) | C | full (rule text) | APPROVALS line first |
| 1 | S1 engine | `dev/gate.sh`/`dev/lib/heavy.sh`: per-part xdist table (data file, also read by ci-shards), `--stop-on-red`, fast parts first, `--lane NAME` in the summary and live file; no third lock | B | full | one-session rule, memory cap unchanged |
| 1 | S2 world | shared test infra: demo-project world cache (key = generator and schema source hash; copy by the backup API; exclusive build lock, atomic rename), tl-schema generate-once helper; root conftest seam | B | full + security | isolation: no test sees another's rows; a cache hit equals a fresh build (proof test) |
| 1 | T5 schema | `tl-schema` `test_generate.py`, `test_offline_classes.py`: one generated tree per session, mutating cases copy | C | lite | - |
| 1 | T6 mcp | `tl-mcp` `test_dev_gen.py`, `test_dev_seed.py`: one generated copy per module; add tl-mcp to the xdist table | C | lite | - |
| 1 | T7 tools | the 18 `tests/tools/test_demo_project_*.py` files use the S2 cache (mechanical) | C | lite | the determinism tests still build twice |
| 1 | T8 walks | `test_twin_walk`, `test_plain_walk`, api `test_confidentiality_walk`: per-viewer parametrization safe for `--dist load`; named in the table | C | full + security | no assertion changed or dropped; reviewer diffs the assertions |
| 2 | T4 split | `gate.sh` chunk counts and `alone:` files for mod-documents, tl-mcp, twin, from the first hosted durations; coverage test | C | lite | every file in exactly one part |
| 2 | T10 demo | `dev/demos/P2-CI.sh` skeleton at the start (step 0), the final table at the end | C | lite | - |

10 tickets, 2 builder pieces; at most 3 live at a time (`01-tiers.md`, skill rule 6).

## Order of work and merge order
Step 0 is the whole payoff for the waiting problem and touches no test: T1, T2, T3 in parallel (T1 and T3 both touch
`dev/tests/test_ci_shards.py`: T3 rebases onto T1), then one hosted run; T9 after owner D1. Step 1: S1 and S2 first and
alone (S1 owns `dev/gate.sh`, S2 owns the conftest seam; no other unit edits either), then T5, T6, T7, T8 on S2 (T6 on S1's
table). Step 2: T4 after S1 and the first durations, it renames parts (all ok-keys go stale once: expected). Whole suite at DONE
is the first user of the new lane: the CI run of the integration branch.

## Seams
- S1 and T4 both touch `dev/gate.sh`: S1 first; T4 edits only `chunk_count`, `alone_files` and their test.
- T1, T3 and T4 share `dev/tests/test_ci_shards.py` and `dev/ci-shards.sh`: one at a time in the order T1, T3, T4.
- S2 changes the root `conftest.py`: it merges alone, with a whole-suite CI run before the next unit.
- T8 and T7 share no file; T5, T6, T7 share nothing with S1 beyond the xdist table (T6 adds one line there).
- `dev/integration-branches.txt` is OWNER-classed (approval-class.sh): T1 reads it, never edits it.

## Owner decisions (defaults in force until answered; details in the plan, section 8)
D1 DONE gate = CI run of the pushed integration branch, local fallback kept: yes. D2 push runs on the integration list plus the
default branch: yes. D3 nightly runs the shards: yes. D4 the always-set stays on every ticket gate: unchanged. D5 no third local
lock: no. D6 repository stays public, no minutes cap: accept. D7 required check `gate-green`: not set. D8 `--dist load` for
the three named walk files after 3 clean runs: yes.

## Risks (named, with the unit that holds the answer)
Flaky ordering under `--dist load` (T8: three runs, named files only). Cache sharing the ledger file (S2: copies only, proof
test, security review). Env leaks into a cache or a shard (S2 key includes every `TL_*`; T1 keeps the CI env block and no
`NO_COLOR`). Hosted speed drift (T3: durations are a hint, timeouts stay). A red DONE gate costs a full CI rerun, not a
4 h local one. Splitting parts stales ok-keys once (T4).

## Security review
One review at DONE, scoped to the Sec rows (S2 isolation, T8 walk assertions, T1 permissions and secrets), commit range
`<base>..p2/ci` head.

## Process
Builders push `p2/ci-*` after each green step. Each unit's report states the part time before and after from its own
`.gate/durations` files. No unit runs the whole suite locally: the CI run is the proof.
