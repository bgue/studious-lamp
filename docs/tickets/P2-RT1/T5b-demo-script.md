# P2-RT1-T5b — `dev/demos/P2-RT1.sh`: the demo script and its text test

Status: staged (r5 2026-12-19; split from T5; written before the driver as P2-MOD3 T7a was; dispatch after T5a merges; the section 6 check is re-run by the round that dispatches it)
Tier: haiku
Kind: ticket
Review: lite (a shell script with a provided text test, no access path)
Labels: dev, demo
Depends on: T5a merged (the seeded section). The driver (T5c) is not needed: the test reads the script, it does not run it.
Branch: `p2/rt1-t5b-demo-script`
Worktree: `/home/user/wt/rt1-t5b`

## Haiku-ability check (`01-tiers.md` section 6), r5 pre-check
1 three files to read: yes. 2 the model script and its test are in the tree: yes. 3 `tests/tools/test_demo_p2_rt1_script.py` is the test, written with the script: yes. 4 about 200 lines of shell (the model is 223) and 60 of test in 2 files: yes. 5 no Sonnet-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/P2-RT1.sh` (mode 0755), the eight clauses of the README "Demo" as `PASS clause N: ...` lines, built on `dev/demos/P2-MOD3.sh` (copy its server start, process groups, `TL_DEMO_BACKENDS` default `"sqlite postgres"`, throw-away Postgres database dropped afterwards, `CLAUSES` default `"1 2 3 4 5 6 7 8"`, `DEMO FAILED` on any miss, nothing left behind). It seeds the demo project with the sections up to and including `route` (T5a), starts `tl serve` on a free loopback port, reads the password of the demo people from `P2_RT1_PASSWORD` (a file, never a command line), and runs one driver call per clause. The driver is `dev/demos/p2_rt1_demo.py` (T5c); each call prints `ok ...` lines and a last line `RESULT <line>`, a miss exits 1:
```
1 publish   2 create   3 offer   4 record   5 hold   6 confirm   7 credit   8 hidden
```
(`python dev/demos/p2_rt1_demo.py <name>`), clause text as in the README: 1 publish and the refused routes; 2 a traveler on a concrete item; 3 offer, accept, my work today; 4 record by the web form and by the QR card; 5 hold inspection verified, pour ready, recorded; 6 doer and assignee refused, one word refused, both words confirm; 7 the IWP percent moves by confirmed weights only; 8 hidden equals missing on every surface. People: `mokafor` (admin), `lhartmann` (user), `pnair` (assignee), `hsato` (inspector), `gwhitfield` (read-only client); no agent account is needed (reads are closed to agents, Sec-3).

## Test to add (`tests/tools/test_demo_p2_rt1_script.py`, as `test_demo_p2_mod3_script.py`)
The script exists, is executable, mode 755, starts with `#!/usr/bin/env bash` and `set -euo pipefail` after its header comment, names the eight driver calls `p2_rt1_demo.py publish` ... `p2_rt1_demo.py hidden` (a tuple `DRIVER_CALLS`), defaults `CLAUSES` to all eight, defaults `TL_DEMO_BACKENDS` to `sqlite postgres`, and passes `bash -n`.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`dev/demos/P2-MOD3.sh` (whole), `tests/tools/test_demo_p2_mod3_script.py`, `docs/tickets/P2-RT1/README.md` ("Demo"), `justfile` (the `demo` recipe, to confirm `just demo P2-RT1` finds the script by name).

## Allowed paths
`dev/demos/P2-RT1.sh` (create), `tests/tools/test_demo_p2_rt1_script.py` (create), `docs/reports/P2-RT1/T5b.md`.

## Acceptance
```
just check
just gate tests/tools/test_demo_p2_rt1_script.py tests/tools/test_demo_p2_mod3_script.py
```
Expected: all pass; `just check` clean. The script is not run in this ticket (the driver is T5c). Commits `P2-RT1-T5b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T5b.md` (deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: `just demo` does not find the script by its name; the model script does not fit eight clauses; a file outside Allowed paths must change; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D35 (STATE.md).
