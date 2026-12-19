# P2-PROCESS-V3: build tickets for process v3

Plan: `docs/build-spec/process-v3.md` (rules 3a to 3f, section 8), `approval-matrix.md`, ADR-0041. Built already:
`dev/approval-class.sh` and its test. Every ticket touches `justfile`, a gate script or a rule file, so each merge is an OWNER item
(class `gates-and-rules`): one batched question. "cheap" = passes `01-tiers.md` section 6; "builder" = a piece spec.

| Id | Title | Tier | Review | Depends on |
|---|---|---|---|---|
| PV3-T1 | `just pins` and the headroom warning | builder | full | none |
| PV3-T2 | `just gate-bg` and `gate-wait` | builder | full | none |
| PV3-T3 | `dev/ticket-lint.sh` and the fact block template | cheap | lite | none |
| PV3-T4 | Demo-stub scaffold hook (`tl new module`) | builder | full | none |
| PV3-T5 | Wiring docs: skill, AGENTS.md, agents, gates, templates | cheap | lite | T1 to T3 |
| PV3-T6 | Workflow and gate-runner wiring | builder | full | T1 to T3 |
| PV3-T7 | `just approval-class` recipe and APPROVALS header | cheap | lite | none |

## PV3-T1 `just pins` (builder piece)
Goal: the enumerating-test class fails in the piece gate, not at DONE. Allowed: `justfile`, `dev/pins.sh`, `dev/pins-headroom.py`,
`tests/pins/pins.txt`, `dev/gate-changed.sh` (call `just pins` on registry triggers only), `dev/tests/test_pins_list.py`,
`docs/runbooks/new-module.md`. Acceptance: on `e06332e27` (before S8) it fails on the nine tests the RT-1 whole-suite gate found; on
`p2/rt1` it passes; runtime printed, at most 15 min; a test asserts every path in `pins.txt` exists; a failure names the row to
add; the headroom line prints bytes and cap for the four viewers of `test_hidden_sql_size` and warns under 1,500 bytes (fixture
cap in the test); `dev/check-pins.sh` unchanged. Rule first: the wheel-count pin looks derived on `p2/rt1`; confirm.

## PV3-T2 `just gate-bg` (builder piece)
Goal: long gates need no hand work and never die at the 10-minute workflow cliff. Allowed: `dev/gate-bg.sh`, `justfile`, `dev/gate.sh`
(part order and per-part cap only), `dev/tests/test_gate_bg.py`. Acceptance: `just gate-bg [PATHS]` returns in under 2 s and writes
`.gate/status.json` (`id, mode, state, part, done, total, red[], updated`); `just gate-wait` prints it; parts run likely-red first
(pins, dev tests, contract, parity, TUI snapshots, confidentiality, then by baseline seconds); `--fail-fast`; part cap = max(600 s,
4 x baseline), at most 3,600 s; a killed run leaves `state=env`; a test drives a fake two-part gate; ok-keys unchanged; it takes a
heavy slot like `gate-changed`.

## PV3-T3 `dev/ticket-lint.sh` (cheap tier)
Goal: facts missing at dispatch are found by a script. Allowed: `dev/ticket-lint.sh`, `dev/tests/test_ticket_lint.py`, the ticket
template in `docs/templates/`. Acceptance (Appendix A style: bash, `set -euo pipefail`, no network, lines at most 160): for a
ticket it checks every cited path, `symbol`, test id and `just` command exists on the base; prints an expected size from the cited
reference lines; requires `## Fact block` and `## Decisions` (`D? q, default X, options A|B`); applies the section 6 checklist; at
most 30 lines out; exit 1 on a finding, 2 on usage. Test: a fixture repo with one clean and six broken tickets.

## PV3-T4 Demo-stub scaffold hook (builder piece)
Goal: the demo script and driver stub exist, red, at C1. Allowed: `packages/tl-cli/src/tl_cli/scaffold/`, demo templates under
`dev/demos/`, `docs/runbooks/new-module.md`, the scaffold's tests. Acceptance: `tl new module` also writes `dev/demos/<ID>.sh` and an
in-process driver stub with one numbered clause per README clause, each failing `NOT BUILT`; generated module tests stay green;
no schema or ADR-0029 hook change.

## PV3-T5 Wiring docs (cheap tier) and PV3-T6 workflow wiring (builder piece)
T5 goal: skill, `AGENTS.md`, agent definitions, `04-gates.md`, `KICKOFF.md`, templates say what v3 says. Allowed: the docs and rule
files of the section 8 table only. Acceptance: each row applied and quoted in the report; `grep -rn "gate-changed" AGENTS.md
.claude/skills .claude/agents` finds it; the two gate docs point to the matrix; `dev/commit-check.sh` clean.
T6 goal: the workflow ends after implement; the orchestrator starts the gate. Allowed: `.claude/workflows/ticket-batch-v2.js`,
`.claude/agents/gate-runner.md`. Acceptance: lint step first and blocks on exit 1; a gate step over 8 minutes is replaced by
`gate-bg` and a returned status path; outcome lines unchanged for the skill's example forms.

## PV3-T7 `just approval-class` (cheap tier)
Goal: one command for verdict and tripwire. Allowed: `justfile`, `APPROVALS.md` header, `dev/tests/test_approval_tripwire.py`.
Acceptance: `just approval-class <base> <branch>` runs the script; `just approvals-count` prints the matrix section 4 count (fixture test).

## Plan check
pending
