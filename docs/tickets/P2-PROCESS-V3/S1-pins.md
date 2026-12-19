# P2-PROCESS-V3-S1 — derived pins: `just pins` and `just pins-update`

Status: ready (2026-12-19)
kind: piece
tier: builder
review: owner reads the permission delta format afterwards
Labels: dev tooling (no product code, no schema)
Depends on: none (cut from `p2/rt1`)
Branch: `p2/pv3-s1-pins`
Worktree: `/home/user/wt/pv3-s1`
Approver: the repository owner approved the experiment on 2026-12-19; permission changes it prints are reviewed afterwards.

## Goal
In RT-1 the piece gates missed the pinned tests that new modules, commands, events and words move (the agent-command count,
the CI shard timing rows, the tui module roles snapshot, the webhook scenario rows, the hidden-SQL byte size); only the
whole-suite gate found them (S8, S9). Give a person or the orchestrator two commands: one that runs only those tests, and
one that regenerates what can be derived and prints what it changed as a permission delta.

## Built facts
- `dev/check-pins.sh` only refuses an added `len(<registry>) == N` line outside `tests/pins/`; `tests/pins/manifest.json`
  is written by `dev/tools/gen_pin_manifest.py` (`just gen`). `dev/gate.sh PATHS` runs paths as one pytest session in a heavy slot.
- Derivable by existing generators: `python -m tl_schema.generate` (46 generated files), `gen_pin_manifest.py`,
  `python -m tl_schema.compat --update` (refuses a non-additive change), `python -m tl_api.openapi` (openapi.json).
- Not derivable: the hidden-SQL cap `STATEMENT_CAP` (a size guard on confidentiality SQL), `tests/tools/proposable_exclusions.toml`
  (a reason text per command is a permission decision), the webhook scenario rows (an event order per stream is a judgement).

## Build
1. `just pins`: `dev/pins.sh` reads `dev/pins.list` (one test path or node id per line, `#` comments) and runs it with
   `dev/gate.sh` (one session). Then prints `hidden-sql headroom: <n> bytes` (cap minus the largest statement over the four
   viewer cases of `test_hidden_sql_size.py`) and `WARN headroom <n> < 2500` below 2500. Cap and confidentiality code untouched.
2. `just pins-update [base]`: `dev/tools/pins_update.py`. Steps: generators above; duration rows for gate parts missing from
   `docs/reports/P2-TOOLS/durations-baseline.txt` (measured seconds from `.gate/summary-live.txt` or `--measured FILE`, else a row
   marked PLACEHOLDER); the agent-command count term in `test_api_proposals.py`; the tui roles snapshot. Refuses, with the reason,
   the cap, the exclusions file and the scenario rows (it names what is missing). Never runs under `CI` or inside a gate
   (`TL_GATE_LOCKED`); no gate script calls it. Last it prints `PERMISSION DELTA` against `base` (default: merge base with
   `origin/main`, else `main`): commands added or removed with delegation class, access words added, removed or changed, events
   added or removed, modules added or removed; per command word and class changes (`~ Name: word a -> b`, `~ Name: class a -> b`) and
   removed commands with their base class (read from `dev/permissions.snapshot.json` at the base, written by `pins-update`; without one the
   section says so), exclusion rows, delegation marks and proposable rows added, removed or changed. A new event type with no scenario literal
   makes the run exit 1, like a command with no exclusion row.
3. Replay (success test): throwaway worktree off `p2/rt1`, the 54 registration and pin files of RT-1 reverted to `bc022cf37`,
   `just pins-update`, count files identical to `p2/rt1`, time `just pins`; report the numbers.

## Allowed paths
`justfile`, `dev/pins.sh`, `dev/pins.list`, `dev/tools/pins_update.py`, `dev/tools/hidden_sql_headroom.py`, `dev/permissions.snapshot.json`, `dev/tests/test_pins_update.py`, `dev/tests/test_pins_run.py`,
this spec, `docs/reports/P2-PROCESS-V3/S1.md`. Not allowed: `schema/**`, `packages/**` product code, confidentiality code, the cap, any dependency.

## Tests (dev/tests)
Delta parsers (words, commands, events, modules) on fixtures; the durations rule (measured, placeholder, never overwrite, accepted
by `dev/ci-shards.sh`); the count-term rewrite; refusals; the `CI` and gate guard; `pins.list` paths exist; no gate script or
recipe calls `pins-update`; headroom line and WARN threshold.

## Piece-gate guidance
`just pins` omits the slow per-command tests (the 326 cases of `packages/tl-api/tests/test_commands.py`, 7 minutes). A piece that adds
commands covers them by adding `packages/tl-api/tests/test_commands.py -k "<new module's command names>"` to its piece gate.

## Gate
`just check`; `just gate dev/tests` and the pin list itself once (`just pins`). No whole-suite gate.

## Report
At most 60 lines: the 54 files (listed), identical count, timing, delta numbers, what could not be derived.

## Blocked
(none)
