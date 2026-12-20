# CI and gate sharding plan (P2-CI)

Status: design, 2026-12-20, docs only; nothing here was run (the box was busy), every number is read from logs and
timing files. Increment plan and ticket table: `docs/tickets/P2-CI/README.md`. Rules touched: skill
`subagent-throughput-process` rules 3 and 6, `04-gates.md` section 1.

## 1. What already exists (the brief assumed less)

- `dev/gate.sh`: parts, per-part ok-keys (resume after a kill), xdist `-n 2 --dist loadfile` on tl-api, tl-cli, tl-tui only,
  a 6 GB cgroup cap per part, a SQLite schema template (`conftest.py`), `dev/gate-changed.sh` (file-level selection by import
  graph, `dev/tools/test_map.py`). Heavy runs take one of TWO slots (`dev/lib/heavy.sh`: `tl-heavy.lock`, `tl-heavy.2.lock`).
- `.github/workflows/ci.yml` is real and has run at least 100 times: `plan` (dev/ci-shards.sh, 40 shards) then `suite` (one
  `dev/gate.sh --postgres --part P` per part, Postgres 16 service) on push to a listed branch.
- The repository is public (`private: false`), so hosted standard runners are free; no secret is used anywhere (`TL_ENV=dev`,
  Postgres password `postgres`, the job token only for the pin-guard fetch).

Four things are broken or stale, and they matter more than any new machinery:
1. Push runs stop at 9 Dec. `on.push.branches` lists `main p2/v3-forms p2/tools p2/ux1 p2/ux2`; the live branches
   (`p2/rt1`, `p2/process-v3`, `p2/field`, the default branch) are not in it, so nothing since 9 Dec has been sharded on CI.
2. The nightly run (`schedule`) runs on the default branch and failed every day from 13 to 20 Dec: `check-and-test` runs `just test`
   (the whole suite, serial) under a 30 min timeout and is cancelled; `security` fails at the `just audit-deps` step (cause not read).
3. Shard weights come from the 30 Nov local baseline times 3.4. Against run 48298690606 (9 Dec, green) the estimate is off by
   0.35x to 1.3x per part: tl-mcp predicted 49 min, took 27; the twin walk predicted 86, took 27; mod-awp+tests-settings
   predicted 25, took 31. Wall time 47 min (12:09 to 12:56), 480 job minutes, longest shards 36 (mod-documents), 32, 31, 27, 27.
4. Agents do not use it: rule 3 still says the DONE gate is a local `just gate`; nobody reads check-runs.

## 2. Where the time goes (measured)

Whole local gate, sqlite, one part at a time (summary-live.txt of two runs):
- 15 Dec DONE gate (`/home/user/wt/done-gate`): 76 parts, 247 min of pytest, 4 h 18 min wall (02:58 to 07:16).
- 20 Dec `p2/field` gate (`/home/user/wt/p2-field`): started 08:51, at 12:22 (3 h 31 min) 46 of 79 parts were done = 175 min and
  tl-web was 25 min into its run; by the 15 Dec timings the 32 parts still to come add about 99 min, so about 4.6 h.
  Not 2.5 h. The box was loaded (load1 median 2.3, max 8.8 on 4 cores in the tl-mcp samples), so some parts ran slow.

| # | Part | 15 Dec min | 20 Dec min | What the time is |
|---|---|---|---|---|
| 1 | tl-web | 26.2 (1 red) | 25+ and running | 1,182 tests, Chromium screenshot tests, walks of 19-20 s per viewer; 1.8 GB rss |
| 2 | tl-mcp | 16.5 | 17.7 | 762 tests, serial, no xdist; `test_dev_gen.py` 7 tests = 229 s, `test_dev_seed.py` 53 s; the other ~640 s is a tail of ~0.9 s tests with 4-7 s `[sqlite]` setups |
| 3 | tests-tools-3 | 12.7 | not yet | `setup` of 100-177 s per file: each `test_demo_project_*.py` builds the demo world 3-4 times |
| 4 | tl-tui-3 | 11.8 | 12.1 | `test_plain_walk.py` 3 tests = 517 s (one is 312 s); rest is small |
| 5 | tests-confidentiality-twin | 11.3 | not yet | `test_twin_walk.py`, 4 cases of 150-184 s (450-640 s each on Postgres) |
| 6 | tl-schema | 11.2 | 11.3 | `test_generate.py` 336 s (one test 144 s) and `test_offline_classes.py` 199 s: codegen re-run per test |
| 7 | tests-tools-2 | 10.2 | not yet | same demo-world setups (97-144 s per file) |
| 8 | tl-api-6 | 7.8 | 10.4 | `test_confidentiality_walk.py` 5 viewer cases of 19-29 s in one worker |
| 9 | mod-documents | 7.8 | 8.9 | `test_documents_current.py` 73 s; 598 tests, one core |
| 10 | tl-cli-2 | 6.4 | 6.6 | CLI process tests of 9-11 s each |

Shape: tests-tools 32.8 min (13 percent; 18 files that each rebuild the demo world), tl-cli 32.4, mod-* 28.7 (19 parts, one
core), tl-web 26.2, tl-api 25.7, tl-tui 18.9, tl-mcp 16.5, twin 11.3, tl-schema 11.2. 27 parts take under a minute (10 min in all).
Half the pytest time is in ten dependencies on repeated world building, not in the number of tests.

Why a ticket gate waits (the 1 h 40 min wait): the DONE gate holds a heavy slot for 4 h; the other slot serves every ticket and
piece. A ticket gate itself is 25-35 min: `gate <paths + touched packages>` runs whole package directories (tl-api 25.7, tl-cli
32.4), and `gate-changed` adds an always-set that by `ALWAYS_GLOBS` is every `tests/confidentiality/test_*.py` (19.7 min
sqlite: twin 11.3, paths 2.9, three chunks 5.5) plus any file named `*walk*` (plain_walk 8.6, api walk 3.5 or more, web, mcp
walks). I did not run `test_map.py`; this is read from the globs and the part timings.

A red whole gate is found late and costs a full rerun: the ok-key hashes every non-test product file, so a fix commit
re-runs all parts (P2-UX2-G1, "no import-graph keying", kept). The 20 Dec run found reds in dev-tests, tl-api-8, tl-schema,
tl-tui-4 at minutes 5 to 3 h.

## 3. Options

| Opt | What | Time saved (est.) | Cost | Risk |
|---|---|---|---|---|
| a | Balanced shards from measured per-part seconds; split the three long poles (mod-documents, tl-mcp, twin by case) | CI wall 47 to about 25 min; local none | small: a durations file replaces baseline x 3.4 (`ci-shards.sh`), chunk counts in `gate.sh` | stale weights again unless refreshed each run; a split needs `test_gate_coverage` proof |
| b | Affected-set for tickets (`gate-changed`), whole suite only at DONE | none today (the always-set is ~30 min of every gate); about 10 min once the walks are faster | exists; needs a rule edit | the always-set is a security-reviewed rule (T4 Sec row): shrinking it is an owner decision, not a speed fix |
| c | Two lanes: ticket lane (the two slots) and DONE lane | removes the 1 h 40 min waits | a third lock file, or CI as the DONE lane | memory: section 5; `heavy.sh` says "no third lock" on purpose |
| d | Make slow tests cheap: world caches, generate once, xdist where safe | local 247 to about 190 min (-55 to -60) | 2 pieces + 5 tickets | cache sharing across tests = the ledger-file risk; xdist and module fixtures |
| e | CI as the DONE gate (exists; fix and use it) | DONE gate 4.3 h local to 47 min CI now, about 25 min after a and d; local slots free | 3 small tickets; owner: nothing but a decision | hosted speed varies 3-4x; Postgres mode is a superset of the local sqlite gate |
| f | Determinism and the one-session rule | none (a guard) | in every option | section 6 |

(d) candidates by name, with the measured ground:
- `tests/tools/test_demo_project_*.py` (18 files, ~33 min): build the demo world once per generator-source hash into
  `.gate/world-cache/`, copy per test with the SQLite backup API exactly as the schema template does; the determinism tests
  still build twice on purpose. About -20 min. Needs a conftest seam: a builder piece.
- `tl-schema` `test_generate.py` and `test_offline_classes.py` (~535 s): one session-scoped generate into a temp tree, the
  tests inspect or copy it; the mutating cases (`..._repair`, 144 s) copy. About -7 min.
- `tl-mcp`: add to the xdist list (loadfile; about -8 min); `test_dev_gen.py` and `test_dev_seed.py` (7 + 2 tests at 25-51 s)
  share one generated copy per module (-2 to -3 min).
- xdist 2 workers on the parts over 4 min that are not in the list: mod-documents, mod-models, mod-awp, mod-correspondence,
  mod-route, tl-core, tl-lake, tl-sim, tl-schema. About -15 min of 40; memory about 1 GB a worker, inside the 6 GB cap.
  tl-web stays serial (Chromium, 1.8 GB rss).
- The three walks as parameters: `test_twin_walk` (4 cases), `test_plain_walk` (3 tests), the api confidentiality walk (5
  viewers) are independent per viewer; run them `--dist load` (named files only; every other file stays `loadfile`). About
  -10 min. Confidentiality tests: no assertion changes, full review plus the security pass.
- sqlite in-memory is NOT proposed: the tests exercise the file ledger, backup and WAL paths; the template already removed
  schema creation from the profile (P2-TOOLS-T3).
- A db template for Postgres: not needed, one throw-away database per session already, schemas are cheap.

(e) on GitHub Actions: nothing new to build. Needs from the owner: a decision (D1), the push branch list kept in step with
`dev/integration-branches.txt` (a test asserts it), the default branch's nightly fixed or switched off, and an eye on
minutes only if the repository ever goes private (a full run is about 480 job minutes; the Free plan's 2,000 minutes a month
is four runs). Secrets: none; the workflow must keep holding none. Branch protection and a required check (`gate-green`
aggregator job) are an owner repository setting; without them the orchestrator reads `gh api repos/bgue/studious-lamp/commits/<sha>/check-runs`.

## 4. Recommended sequence and expected effect

| Wave | What | DONE gate | Ticket-gate wait |
|---|---|---|---|
| 0 (first, cheap) | T1 fix `ci.yml` (branch list from the integration file, nightly uses the shards, aggregator `gate-green`), T2 the audit-deps advisory, T3 durations from CI and `ci-shards` reading them, then one real run on `p2/field` | 4.3 h local to about 47 min on CI, no local slot held | the 1 h 40 min wait is gone: both slots are for tickets |
| 1 | S1 gate engine (xdist table per part, `--stop-on-red` and fast parts first, lane flag), S2 world cache; then T5 tl-schema, T6 tl-mcp, T7 demo-project files, T8 walks | local 247 to about 190 min; CI about 35 min | ticket gate: always-set 30 to about 20 min |
| 2 | T4 split mod-documents, tl-mcp, twin from the wave-0 durations; T9 process text; T10 demo | CI about 25 min (floor: the largest part plus 3 min set-up) | unchanged |
| 3 (optional, owner) | PR job that runs only the affected shards plus the always-set shards (`test_map.py --paths` to part names) | n/a | ticket gate local about 5-10 min, always-set on CI |

All figures are estimates from the timings in section 2; the demo (`dev/demos/P2-CI.sh`) replaces them with a measured
before/after table at each wave. Local cores bound the local gate: four cores, two slots, so even after wave 1 a local whole
suite is about 3 h. That is why CI, not local sharding, is the DONE lane.

## 5. Lanes and the 16 GB budget

Measured on this box: 16,087 MB total, 1.5 GB used idle, 6.2 GB with a gate part running;
tl-web 1.8 GB rss; part cap 6 GB (`TL_GATE_MEM`); load1 up to 8.8 with other agents on 4 cores.
- Ticket lane (default, unchanged): two slots, cap 5 GB each, 2 workers alone or 1 each when both are taken.
- DONE lane: CI. Local fallback only if CI is down: the second slot, `TL_GATE_XDIST=1`, `nice -n 10`, `TL_GATE_MEM=3G`, run in
  `/home/user/wt/done-gate` (own `.gate`, so own ok-keys, logs, schema template, `payload-violations.txt` and basetemp
  `pt-gate-<pid>-<part>`). Worst case 5 + 5 + 3 GB caps = 13 GB plus about 2 GB of agents and Postgres: tight; hence no third
  lock by default (D5). If the owner wants one: `tl-heavy.done.lock`, `nice 10`, cap 3 GB, ticket slots lowered to 4 GB.
- Separate locks only separate waiting; separate worktrees separate state. Both are already true; the lane flag adds the
  name to the summary line and the live file so a log says which lane produced it.

## 6. Determinism and the one-session rule

- A CI shard is `dev/gate.sh --postgres --part NAME`: the same command, one pytest session at a time per runner, same pinned
  `--dist loadfile`, same part list (`--list-parts`; `test_gate_coverage` proves every test file is in exactly one part).
- New: the `gate-green` job fails unless every part in `--list-parts` has a green shard result, so a lost or skipped shard
  cannot read as green; it prints the per-part seconds as the durations artifact (wave 0, T3).
- A per-part xdist table (S1) is data in one file read by `gate.sh` and by `ci-shards.sh`; worker count is not in the ok-key
  (same tests, only faster, as today) but `--dist` mode is (the key includes the part's pytest arguments).
- The one-session rule holds per runner and per slot. xdist workers inside a part are the existing, pinned exception.
- Ordering: sorted file order, `loadfile`; no `-p randomly`. A new `--dist load` file must pass 3 consecutive local runs (T8).
- Mode: CI runs Postgres mode, local runs sqlite mode; a green CI shard writes no local ok-key and local keys are not read in
  CI. At DONE, rule 3 becomes: CI whole suite green (every shard `--postgres`, so a separate `gate-pg` is redundant).

## 7. Risks

- Flaky ordering after xdist: module-scoped fixtures shared by tests of one file are safe only under `loadfile`; list each
  file moved to `--dist load` by name, with the fixture scope checked.
- Tests sharing the ledger file: a world cache must hand out copies (backup API), never the cached file; the cache is built
  under an exclusive lock and renamed atomically, key = hash of the generator and schema sources. The existing shared writes
  are `.gate/payload-violations.txt` (flock) and `.gate/schema-template`; two lanes in one worktree would collide, so lanes are
  worktrees. Postgres: one throw-away database per pytest session, so more sessions mean more databases, not shared rows.
- Env leaks: the ok-key hashes every `TL_*` variable; CI sets `TL_ENV`, `TL_PG_URL`, `TL_REQUIRE_POSTGRES`,
  `_TYPER_FORCE_DISABLE_TERMINAL` and must never set `NO_COLOR`; `GITHUB_ACTIONS` changes terminal colour. Pin `UV_PYTHON`
  (newer interpreters ship SQLite 3.54.1, which fails the confidential list queries; T2c report). A cache must key on these.
- Hosted speed drifts 3-4x run to run; a durations file is a hint, so shards keep a 50 min job / 42 min step timeout and the
  durations step prints on failure.
- Moving DONE to CI changes who can read a red gate: logs are in the run, the failing part tail is printed by
  `dev/gate-red-tail.sh`; the orchestrator must read check-runs, not a local `.gate`.
- Splitting parts changes part names; `ok` keys of renamed parts go stale once (expected, one full rerun).
- Shrinking the always-set (option b) trades a reviewed safety rule for speed: not done without D4.

## 8. Owner decisions (defaults written; a "no" reply keeps today's behaviour)

| # | Decision | Default |
|---|---|---|
| D1 | The DONE gate is the CI run of the pushed integration branch (every part, Postgres); local `just gate` stays as fallback | yes |
| D2 | Push runs on the branches in `dev/integration-branches.txt` plus the default branch, checked by a test | yes |
| D3 | The nightly run runs the sharded suite on the default branch (or is switched off, owner's pick if the advisory cannot be fixed) | sharded |
| D4 | The always-set (confidentiality walks) stays on every ticket gate; revisit after wave 1 | unchanged |
| D5 | No third local lock file; the local DONE lane is the second slot at 1 worker | no third lock |
| D6 | Hosted minutes: repository stays public, no budget cap | accept |
| D7 | Required status check `gate-green` on the integration branches (repository setting, owner only) | not set; orchestrator reads check-runs |
| D8 | `--dist load` allowed for the three named walk files only | yes, after 3 clean runs |
