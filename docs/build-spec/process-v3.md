# Process v3: demo first, stack do not wait, one fast gate

Status: **adopted pending plan check**, 2026-12-19. Owner, 2026-12-19: adopt v3 built from the RT-1 retro changes, mitigate its two
risks (approval matrix; hidden-SQL byte cap), and say whether CI shards can replace the local whole-suite gate (section 6).
History: owner asked 2026-11-17 ("extremely bureaucratic and slow"); piloted on P2-FORMS; the pilot report
`docs/reports/P2-FORMS/V3-PILOT.md` recorded no owner decision. RT-1 ran a v2 and v3 hybrid.

**Which file wins.** This file wins over `.claude/skills/subagent-throughput-process/SKILL.md`, `01-tiers.md`, `02-task-protocol.md`,
`04-gates.md` and `KICKOFF.md` wherever they disagree, for every increment cut after the plan check is answered (the branch
`p2/v3-forms` pilot rule is retired). It does not relax `AGENTS.md` "Never" or the owner gates; for approvals
`docs/build-spec/approval-matrix.md` wins over `KICKOFF.md`. Section 8 lists the edits that remove each disagreement; until they
land, read this file first.

## 1. Evidence

| Source | What it showed |
|---|---|
| P2-IP (permits, inspections, QR) | Paperwork over code (1,881 ticket lines for 5,576 source lines); problems found last (85 s list read, a TypeError, both found by the demo or the tour); every module re-declared on 7+ surfaces; gates over 2 h |
| P2-FORMS pilot | 14 units, 493 spec and 178 report lines, 0 late surprises, demo clauses 1-11 green on both databases, hidden-record statement 106,585 to 11,066 bytes, 28 module reports. Cost: `gate-changed` never ran start to finish in 6 units (stale wheel-count pin, base-red tests, OOM), one cross-module leak found only by the wave review (N1) |
| RT-1 retro (`process-retro.md`, scratch) | 94.4 h wall, 67.6 h (72%) waiting on four owner merge approvals, all six asked items approved; the whole-suite gate found 9 pin failures after the work (S8, S9, 4.9 h); 7 of 17 workflow runs blocked on facts a grep could give; the demo driver last, so gaps (Q8, Q9, photo path) surfaced late; false gate-red from the 10-minute workflow cliff |

Where the pilot and the retro disagree: the retro treats `just gate-changed` as ready to wire; the pilot shows it never completed.
The retro's stale wheel-count pin is already derived (`dev/tests/test_check_wheels.py` reads `pin("workspace_members")`;
not run here). The retro's "no per-part timeout" is half true: `dev/gate.sh` has a 3,600 s part cap and a 300 s test timeout
already; what is missing is a cap per part from measured time (rule 8).

## 2. Rules that survived the pilot (unchanged in intent)

1. **Demo first.** A module's first unit is a thin vertical slice on the full demo project (generator section, one write, one
   list, one record screen, the module's demo script with timings). The demo script is the acceptance test of every later unit.
2. **Units and one-page specs.** A unit is what one builder finishes in one sitting (5 to 8 per module); spec at most one page:
   goal, demo clauses it makes green, allowed area, tests it adds. Cheapest-tier tickets only for mechanical work that passes the
   `01-tiers.md` section 6 checklist. Size by coherence and by the reference lines the ticket cites, not by a flat line cap.
3. **No supervisor round that only merges or fixes a gate path.** The orchestrator writes specs and tickets from the template;
   a planner-tier pass only for plans over 10 items; STATE.md is capped in bytes (6 KB), decisions older than a round are archived to the report.
4. **One review per unit, by risk.** Full for access, SQL, confidentiality, routes, walk files, conftest; middle tier for test-only
   and CI units; lite for docs, fixtures, demos, dev tooling; the orchestrator's diff read for a test-only fix of at most 30
   lines. Security review once per wave at DONE for the plan's `Sec` rows.
5. **Speed budget at release** (`tests/perf/test_budget.py`, each list read under 1 s on the full demo ledger), not per unit.
6. **Every module ships `tl report <module>`.** Hidden records are left out exactly like missing ones.
7. **Less ceremony.** Unit report at most 15 lines; `dev/commit-check.sh` refuses model names outside trailers; the orchestrator
   fixes at most 30 lines itself (never in access, routes, schema, confidentiality); one board; one integration branch per increment.
8. **Restart rules.** Push after every green step; reviewers write the verdict file incrementally; a restarted agent reads its
   report, `git log <base>..<branch>` and STATE.md first.
9. **Kept unchanged:** hidden looks exactly like missing, additive events only, owner gates for schema, access words and core
   interfaces, no paid model calls, trailers, DEFERRED rows, Code 92 between agents, 3 heavy agents and 2 heavy test runs.

## 3. New in v3 (from the RT-1 retro)

**3a. Approval matrix, stack do not wait.** `docs/build-spec/approval-matrix.md` defines AUTO and OWNER, and
`dev/approval-class.sh <integration-branch> <branch> [<logged-sha>]` decides (the base is always the integration branch, the
merge is of the logged sha). Product code of tl-core, tl-api and tl-mcp is OWNER unless a glob names it. OWNER items go in one batched owner question per checkpoint. While a question is
open the orchestrator dispatches dependents onto the unmerged branch (`dev/merge-train.sh` exists), at most two deep, and rebases
on approval. A refusal discards the stack above the refused item; 0 of 6 RT-1 asks were refused. Each AUTO line in
`docs/reports/APPROVALS.md` names its class and the script's verdict; at 8 first-parent commits (every merge is `--no-ff`) or 7 days since the last
`owner-review` sha (`dev/approval-class.sh --tripwire`, exit 1) the orchestrator stops merging AUTO items and sends the owner a digest.

**3b. `just pins`.** Runs only the tests that enumerate registries: a list file `tests/pins/pins.txt` (one test path per line;
seeded from the test files RT-1 S8 and S9 changed and the MOD2 and MOD3 pin-fix commits). The piece gate calls it when the diff
adds or changes a module, a command, an event, a settings key, a role or a subject link in `ModuleSpec.subjects` (path triggers in `dev/gate-changed.sh`).
A failure prints which row to add. A whole-suite red outside the list prints "add to pins.txt: <test>". Runtime is printed
and must stay under 15 minutes. It is not `dev/check-pins.sh` (the `just check` guard that refuses hand-written count pins).
**Headroom rule:** `just pins` also prints each size-capped statement against its cap (today the hidden-record statement,
`test_hidden_sql_size.py`: 20,000 bytes, 347 spare) and warns when headroom is under 2,500 bytes, so the next
subject link is planned as a piece, not discovered by a red gate (a row costs about 1,000 bytes by an unverified measurement and rising; 2,500 is about two rows). Fix path: `docs/adr/0041-hidden-record-statement-headroom.md` (proposed).

**3c. Detached gate.** `just gate-bg [PATHS]` starts `dev/gate.sh` detached, writes `.gate/status.json`
(`id, mode, state=running|pass|fail|env, part, done, total, red[], updated`) and returns in under 2 s; `just gate-wait` prints the
file; the orchestrator watches with a monitor, never a sleep loop. Parts run likely-red first: pins, `dev/tests`, contract,
parity, TUI snapshots, confidentiality, then the rest by baseline seconds, descending. `--fail-fast` stops after the first red
part. Per-part timeout = the larger of 600 s and 4 times the part's seconds in `docs/reports/P2-TOOLS/durations-baseline.txt`,
at most the existing 3,600 s cap. The workflow ends after implement; the orchestrator starts the gate; a second workflow runs the
reviews. `gate-changed` is the piece gate: `just check`, `just gate-changed`, `just pins` when triggered (one heavy slot, lock as built).
Precondition before it is wired into dispatch: one clean `gate-changed` run on the base (the pilot's red items ruled or fixed).

**3d. Decision envelopes and pre-flight.** A ticket lists non-gate questions as `D? question, default X, options A|B`; the
implementer takes the default, records `D<n>` in the report, the reviewer checks it (extends skill rule 12 beyond pins). Stop and
ask stays exactly for schema semantics, permissions, numbering, merge policy and confidentiality (AGENTS.md rule 8). Before
dispatch the orchestrator runs `dev/ticket-lint.sh <ticket>` (every cited path, symbol, test name and command exists on the base;
reference lines counted for a size estimate; the `01-tiers.md` section 6 checklist applied mechanically; at most 30 output lines)
and the ticket carries a **fact block**: ids, columns, classes, existing seeds, command words, redirects, page source, expected size.

**3e. Demo-first driver stub.** At the first checkpoint (C1, schema and spec merged) the demo script and its driver stub exist with
every expected clause written and run red; `tl new module` emits them. Each unit turns clauses green. Run clauses in process where
possible (a `tl` call costs about 6 s of start-up).

**3f. Whole-suite gate at the second checkpoint.** When commands and registrations merge (C2) the orchestrator starts the whole
suite on the integration branch in one heavy slot (local `gate-bg`, or CI shards when section 6 holds), while surface tickets use
the other slot; pin failures are fixed in parallel. DONE then needs: C2 head green, `just check`, `gate-changed` and `just pins`
over everything after C2, and the release proof of section 4. A diff after C2 that touches a conftest, `pyproject.toml`
or `uv.lock` re-runs the whole suite (the gate's ok-keys already do this).

## 4. Release and gate summary

| Step | Command | When |
|---|---|---|
| Piece gate | `just check`, `just gate-changed`, `just pins` (triggered) | every unit, before review |
| Parity | `just gate-pg tests/confidentiality` | diff touches adapters, `confidentiality.py` or a projection |
| Whole suite | `just gate-bg` or CI shards | C2, and again after a conftest or lock change |
| Release proof | CI shards green on the exact commit, plus locally `tests/confidentiality` on both databases, the speed budget, the module demos | before trunk; the full local run is idle-time work and does not block (rule 7a of the pilot, owner 2026-12-03) |

## 5. What we measure next

Wall clock to demo green; owner-wait hours (target under 4 per wait); AUTO and OWNER counts and tripwire resets; blocks per
workflow run (RT-1: 7 of 17; target 10%); gate attempts to green per unit; pins found at the piece gate versus the whole suite;
hidden-SQL headroom per module. Record them in each increment's STATE.md `METRICS` line (the pilot could not compare for lack of it).

## 6. Can CI shards replace the local whole-suite gate?

**Answer: yes in principle, not yet in fact.** The owner said yes on 2026-12-19; the conditions below are what makes it safe.
The workflow and the shard script are `gates-and-rules` files: changing them is the owner's.

What the files show (read, not run):
- `dev/ci-shards.sh` builds the matrix from `dev/gate.sh --list-parts` with no second list. Today it prints **41 shards** (40 in the 2026-12-09 run below; the extra shard is a part added since, unchecked; parts
  grouped first-fit within a 25-minute estimate; hosted-runner estimate = 3.4 x baseline seconds + 60 s per part). The plan's own
  estimates are 69,626 s in total and 5,160 s for the longest shard (`tests-confidentiality-twin`, job timeout 100 min).
- `docs/reports/P2-TOOLS/durations-baseline.txt`: 63 part rows, 19,136 s (5.3 h) summed, local, sqlite, contended, with
  `tl-schema` an estimate. That is the order of the 4.8 h local figure; it is a sum of sequential parts.
- `.github/workflows/ci.yml`: the `suite` job runs `dev/gate.sh --postgres --part NAME` per part with a `postgres:16` service and
  `TL_REQUIRE_POSTGRES=1`, so **Postgres parity is in CI on every part**, wider than the local `gate-pg` on touched
  directories. Matrix `max-parallel` 16. Python is pinned to 3.12.13 (SQLite 3.53.1) because 3.54 refuses the confidential list queries.
  Push runs only on `main, p2/v3-forms, p2/tools, p2/ux1, p2/ux2` (and pull requests, nightly, dispatch).
- `dev/tests/test_ci_shards.py` checks structure only (every part in exactly one shard, estimates within budget, ids unique).
- `docs/reports/P2-TOOLS/T2b.md` says "NOT RUN ON GITHUB" for the box; it cites run 46363967792 as the evidence.

What I could verify from this sandbox, by reading the GitHub API with `gh api` (read only, nothing pushed): CI has run. Of the 100
latest runs, 22 push runs succeeded, 33 failed, 27 were cancelled; all 18 scheduled (nightly) runs failed (cause not examined; the
repository's default branch is not `main`, so the schedule may be running a stale workflow). Run 48298690606 (`main` at
3ea8c31e, 2026-12-09) had **40 suite shard jobs, all green**, longest 2,171 s (36 min), 28,774 s of job time in total, **47 min
wall**, against 4.8 h local. Runs 47225193660 (`p2/ux2`) and 46716487054 (`p2/tools`) also show 40 green suite shards. The newest
`main` run (570ad3aa, 2026-12-09) failed on one shard, `tl-tui-2`; I did not read its log. **Unverified:** that CI ran on any RT-1
code (`p2/rt1` is not in the push list and has no runs); that a green shard set equals the local suite's test count; CI behaviour
for the RT-1 additions (the larger confidentiality twin, the new walks); and I cannot run Actions or push from here.

Before the local whole-suite gate can be dropped (all must hold; each is checkable):
1. The integration branch is in `on.push.branches` (or has a pull request) and a run on its exact head is green in every shard
   (`gh api repos/<o>/<r>/commits/<sha>/check-runs`), counted against `dev/gate.sh --list-parts`. Owner: workflow edit.
2. `main` is green again, or the `tl-tui-2` failure is explained as base-red, and the nightly failure is explained or retired.
3. One RT-1 run is compared with the local result on the same commit, shard for shard (counts and failures equal).
4. The release proof still runs locally for what CI does not run: `tests/perf` budget, module demos, `tests/confidentiality` on
   both databases (CI has the last; keep it local until step 3 passes).
5. Shard time stays inside the 100-minute timeout with the RT-1 parts; if not, re-chunk (a `dev/gate.sh` change).
Until then: keep the local whole-suite run at C2 (rule 3f) and treat CI as a second witness.

## 7. Plan check

Pilot plan check, 2026-11-17: 12 findings, all answered (see the file's history). Adoption plan check, 2026-12-19: verdict go after
fixes; findings F1 to F12 are in `docs/tickets/P2-PROCESS-V3/README.md` and answered in `docs/reports/P2-PROCESS-V3/S2.md`.

## 8. Edits other files need (nothing outside `docs/` is edited by the author of this file)

| File | Section | Edit |
|---|---|---|
| `.claude/skills/subagent-throughput-process/SKILL.md` | rule 3 | Piece gate is `just check`, `just gate-changed`, `just pins` (triggered); whole suite moves from DONE to C2 and runs through `gate-bg`; the gate-runner starts it and returns the status path |
| same | rule 7 | Orchestrator merges only AUTO items per `approval-matrix.md`; stack do not wait; tripwire at 8 |
| same | rules 5, 10, 12 | Lite review for dev tooling and demos; STATE.md at most 6 KB; decision envelopes; size by estimate |
| same | rule 9 and Appendix | Add `pins`, `gate-bg`, `gate-wait`, `gate-changed`, `merge-train`, `ticket-lint`, `approval-class`; mark A1 to A3 present |
| same | STATE format | Add `METRICS` line; checkpoints note C1 stub and C2 whole suite |
| `AGENTS.md` | Commands | Add `just gate-changed`, `just pins`, `just gate-bg`, `just gate-wait`; ground rule 8: envelope exception; Never: no merge outside the matrix |
| `.claude/agents/gate-runner.md` | body | Run `just check` and `just gate-changed`; start long gates with `just gate-bg`, return the status path, never wait past 8 minutes |
| `.claude/agents/orchestrator.md` | body | Matrix, batched owner question template, stacking rule, tripwire, ticket lint before dispatch |
| `.claude/agents/builder.md`, `implementer.md` | body | Envelope defaults; run `just pins` when the diff adds a registry row; fact block is read, not searched |
| `.claude/workflows/ticket-batch-v2.js` | gate step | End the workflow after implement; lint step first; no in-workflow gate over 8 minutes |
| `docs/build-spec/04-gates.md` | section 1 and 2 | Whole-suite row moves to C2; human gates table points to the matrix |
| `docs/build-spec/KICKOFF.md` | delegated approvals | Replace the open delegation with the matrix; schema merges are OWNER |
| ticket template in `docs/templates/`, `docs/runbooks/new-module.md` | template | Fact block, envelope section, demo stub, `just pins` |
| `.github/workflows/ci.yml` | `on.push.branches` | Add the integration branch (owner; section 6 step 1) |

## 9. Confidentiality test runs deferred (owner, 2026-12-19)

Owner words: "Accept all. The confidentiality tests can all be deferred - it's enough to be designed in. We're not live for
months." Reading by the orchestrator: gates no longer run the heavy confidentiality tests unless the piece changes
confidentiality code. The pre-live rows are in `DEFERRED.md` ("Before the first deployment (pre-live checklist)").

- Piece gate paths and the DONE gate no longer include `tests/confidentiality` or the per-module hidden-equals-missing walk
  suites. The section 4 "Parity" row (`just gate-pg tests/confidentiality`) and the confidentiality part of the "Release proof"
  row wait for the checklist.
- A piece that changes confidentiality code (`tl_core/confidentiality.py`, a subject link, the hidden-SQL statement, ADR-0016
  or ADR-0041 work) still runs the existing confidentiality tests once on sqlite. The hidden-SQL size pin stays in `just pins`.
  The whole-suite gate runs whatever the normal suite already includes.
- Designed in, not deferred: every plan keeps its hop-rule table, hidden-equals-missing wording, depth lint and security review
  rows; plan checks and the one security review per wave stay; walk tests are still written with the piece.
- No approval class changes; see `approval-matrix.md` section 6.
