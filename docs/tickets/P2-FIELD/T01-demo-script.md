# P2-FIELD-T01: `dev/demos/P2-FIELD.sh`, the red driver stub and their text test

Status: ready (r2 2026-12-19)
Tier: haiku
Kind: ticket
Review: lite (a shell script and a stub driver with a text test, no access path; precedent P2-RT1-T5b)
Labels: dev, demo
Depends on: none (no S1 dependency; the script is read by its test, never run)
Branch: `p2/field-t01-demo-script`
Worktree: `/home/user/wt/field-t01`

## Haiku-ability check (`01-tiers.md` section 6), run r2
1 files to read: 4 (model script, its test, the README demo, the driver naming below): yes. 2 the model script and test are in the tree: yes. 3 the test is specified below and written with the script: yes. 4 about 230 lines of shell, 60 of Python, 90 of test, 3 files: yes. 5 no Sonnet-table row: yes. 6 no schema, dependency or interface change: yes. 7 reviewer verifies from the diff and `bash -n`: yes. Docs-only style: the gate names explicit, non-empty test paths (`just gate` with no path would run the whole suite).

## Goal
The P2-FIELD demo exists first and runs red (process v3 3e). `dev/demos/P2-FIELD.sh` (mode 0755) is a copy of `dev/demos/P2-RT1.sh` re-pointed at the ten clauses below; `dev/demos/p2_field_demo.py` is the driver dispatcher: it knows the ten clause names and imports the module that holds each clause's code, which does not exist yet, so every clause fails with a fixed `RED` line until T12, T13 and T14 write those modules.

## Brief references (pasted; README "Demo")
Ten clauses, each `PASS clause N: <RESULT>` printed only after its driver call passed, on both backends, each on the fake SMS and the fake chat unless it says otherwise:
```
1 bind     2 notice   3 stop     4 halt     5 thread
6 relay    7 hidden   8 quiet    9 caps    10 feed
```
Titles for the header comment: 1 bind by code (wrong codes, agent and sim refused, admin cannot bind, no address in events); 2 a punch notice by the preferred kind, the same notice in the web feed; 3 STOP, LEAVE, ARRET and the "Stop notices" press: one confirmation, then silence, START reverses; 4 HALT: notices to `lchen` and `mokafor`, echo to `rgarcia`, `Y` or "Suspend" suspends, repeats and stale confirms change nothing; 5 an addressed text lands in the record thread with `via` and the binding id, `YES`, `HALT`, `Y`, `STOP` are not posted; 6 relay option B (off by default, project enables, opt-in, at most two segments plus a link); 7 hidden equals missing; 8 quiet hours at 22:00 and 02:00 Toronto time, DST, per-record window, daily cap; 9 caps, the 80 percent alert and the kill switch; 10 feed fallback for a failed send, a rate limit that waits on the injected clock, and a block.
People: `rgarcia` (SMS), `pnair` (chat), `lchen` (both kinds; holds `permits.suspend`), `mokafor` (`issued_by` of the demo permits; chat), `hsato` (admin of the channel, as the plan says). The seed section `channel` (T6) creates `rgarcia` and `lchen` and the grants; `pnair`, `mokafor` and `hsato` are roster people.

## Interfaces (fixed here)
Driver CLI: `uv run python dev/demos/p2_field_demo.py <name>` where `<name>` is one of the ten words above. Each prints `ok ...` lines and a last line `RESULT <line>`; a miss exits 1. `--list` prints the ten names in order, one per line, exit 0. An unknown name prints `unknown clause` to stderr, exit 2. Clause code lives in three modules next to the dispatcher, written by later tickets: `p2_field_demo_a` (bind, notice, stop: T12), `p2_field_demo_b` (halt, thread, relay: T13), `p2_field_demo_c` (hidden, quiet, caps, feed: T14). Each exposes `CLAUSES: dict[str, Callable[[], str]]`; a callable prints its `ok` lines and returns the RESULT text, raising `AssertionError` on a miss.
```python
CLAUSE_MODULES: dict[str, str]  # name -> module name, the mapping above
def run(name: str, import_module: Callable[[str], Any] = importlib.import_module) -> int:
    """0 on pass; 1 with `RED <name>: driver module <module> is not written yet` on stderr when the
    module is missing (ModuleNotFoundError whose .name is that module), or on AssertionError."""
def main(argv: list[str]) -> int: ...
```

## Steps
1. Copy `dev/demos/P2-RT1.sh`; rename `P2_RT1_*` to `P2_FIELD_*`, project code and `PROJECT` variable as in the model, header comment as above (clause list, driver, `CLAUSES`, `TL_DEMO_BACKENDS`, people), `CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"` and the validation case for 1 to 10.
2. Put the seed list in one variable near the top: `SECTIONS="core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route,channel"` (T6 will trim it; `channel` does not exist yet, so the generator step fails: expected, the demo is red). Sign in `rgarcia pnair lchen mokafor hsato`.
3. `export TL_CHANNEL_FAKES=1` beside the other exports (the dev flag, D1). Keep the server start, process groups, throw-away Postgres, `quiet`, `driver` and `want` helpers unchanged.
4. One `if want N; then step ...; driver N p2_field_demo.py <name>; clause N "$RESULT"; fi` block per clause, in order. The closing line reads `P2-FIELD demo: all clauses passed on ...`.
5. `dev/demos/p2_field_demo.py` per Interfaces: standard library only, no import from `tl_*`.

## Context (read these, nothing else)
`dev/demos/P2-RT1.sh` (whole), `tests/tools/test_demo_p2_rt1_script.py` (whole), `docs/templates/haiku-report.md`, this ticket. `justfile` `demo` recipe: `bash dev/demos/{{id}}.sh` finds the script by name (confirmed r2).

## Allowed paths
`dev/demos/P2-FIELD.sh` (create, mode 0755), `dev/demos/p2_field_demo.py` (create), `tests/tools/test_demo_p2_field_script.py` (create), `docs/reports/P2-FIELD/T01.md` (create). Nothing else.

## Tests to add (`tests/tools/test_demo_p2_field_script.py`, as the RT1 test)
- The script exists, is executable with mode 755, starts with `#!/usr/bin/env bash`, and has `set -euo pipefail` as its first code line after the header comment.
- `DRIVER_CALLS` holds the ten strings `p2_field_demo.py bind` ... `p2_field_demo.py feed`; each is in the script text.
- `CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"` and `for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}` are in the text; `export TL_CHANNEL_FAKES=1` is in the text; `bash -n` passes.
- Driver: `--list` prints exactly the ten names in order (subprocess, exit 0); an unknown name exits 2 with `unknown clause` on stderr; load the file with `importlib.util.spec_from_file_location` and call `run("bind", import_module=raiser)` where `raiser` raises `ModuleNotFoundError(name="p2_field_demo_a")`: it returns 1 and stderr holds `RED bind`; a module whose `CLAUSES` has the name and returns `"x"` makes `run` return 0 and print `RESULT x` (a fake module object injected by the same argument). No test pins that a real clause is red (T12 to T14 turn them green).

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_field_script.py tests/tools/test_demo_p2_rt1_script.py | tee .gate/summary.txt
```
Expected: `gate: PASS`; `just check` clean. The script is not run. Commits `P2-FIELD-T01: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report at `docs/reports/P2-FIELD/T01.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the dispatcher also accepts `--list` only as the first argument, default yes. D? the `RED` line goes to stderr, default yes.

## Escalation triggers
Stop and report *Blocked* if: the model script has no place for the dev flag; `just demo P2-FIELD` would not find the script; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
