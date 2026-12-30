# P2-COMPLETIONS-T2 — demo script and driver, clauses 1 to 4

Status: ready
Tier: implementer | kind: ticket | review: full
Labels: tests
Depends on: S3 merged (`7ad10cb9b` or later). Independent of S4a, S4b and S5.
Branch: `p2/register-comp-t2`

## Goal
`just demo P2-COMPLETIONS` runs clauses 1 to 4 on SQLite and Postgres against a served P200 project. Clauses 5 to 8 come
with a later ticket (they need S4a, S4b and S5); the script refuses their numbers until then. No product code changes.

## Facts (checked at planning; do not re-derive)
- `dev/demos/P2-QUAL.sh` is the script to copy; `p2_qual_demo.World` (sessions, `api(who).ok`, `tl_ok`, `one`, `rows`,
  `scalar`, `put`/`get` between modes) is imported as it is. It reads `P2_QUAL_WORKDIR` and `P2_QUAL_PASSWORD`: the new
  script exports both. Its `PACKAGE` and `ANSWERS` are its own: write yours.
- Seed `--sections core,engineering` (about 9 s). It holds `Pump`, `Motor`, `ManualValve` and `Vessel` tags in area 200, no
  form template and no adopted route package. Numbers ending in a letter are spares: do not use them.
- `PACKAGE_FILE` = `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`: 6 routes, 5 forms; publishing it publishes
  its forms. A pump has the steps `a-install` (`itr-pump-a01`) and `a-align` (`itr-pump-a02`); motors and valves `a-install`.
- Command words: `AssignMembers`, `CreateSystem` a user; `GenerateItrs` a user of completions and route; `ConfirmStep` and
  `RefuseStep` need the route superuser grant. A person's account role `user` holds every user word.
- Texts: `the person who did a step may not confirm it`; `{number} is already in subsystem {key}`;
  `no tag of this subsystem is waiting for ITRs`.
- `SubmitForm(template_id, subject_id, answers)`, `RecordStep(traveler_id, step_key, evidence={"submission_id": ...})`,
  `ConfirmStep(traveler_id, step_key, attempt, seen_fact_event_ids)`, `RefuseStep(traveler_id, step_key, attempt, reason)`. The
  fact event ids come from `GET /records/{id}/history`, events `Step.Recorded` (`p2_register_demo.py:420-431`).

## Context (read these, nothing else)
- `dev/demos/P2-QUAL.sh`
- `dev/demos/p2_qual_demo.py` lines 1 to 260 and 1103 to 1127
- `dev/demos/p2_rt1_world.py` lines 48 to 185
- `dev/demos/p2_register_demo.py` lines 415 to 485
- `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`
may explore: (none)

## Allowed paths
- `dev/demos/P2-COMPLETIONS.sh` (create, executable)
- `dev/demos/p2_completions_demo.py` (create)
- `docs/reports/P2-COMPLETIONS/T2.md` (create)

Do not touch any package, the model or drawing viewers, or `packages/tl-web/tests/test_web_imports.py`.

## Steps
1. Script: people `mokafor lhartmann hsato cbrooks pnair` sign in; grants (project P200, role superuser) `lhartmann:route
   hsato:route cbrooks:route pnair:route pnair:completions`; no agent yet. Modes in order: `publish systems generate itr`.
   `CLAUSES` takes 1 to 4. Keep the backends, the trap, the password files and the `PASS clause N: ...` lines of the original.
2. Driver modes, each ending in one `RESULT` line; every check through `check(...)`:
   - `publish` (1): `lhartmann` drafts, analyses and submits; `mokafor` approves, publishes and adopts for P200. Check the 6 route
     ids and the 5 published form codes by name.
   - `systems` (2): `cbrooks` creates system `200` and subsystem `200-01` with `tl completions create`, and `200-02` by the API. Check
     one live `subsystem-turnover` traveler for each subsystem and none for `200`. Pick with one SQL read, lowest numbers first, in
     area 200, not ended: 5 pumps, 4 motors, 4 manual valves, 1 vessel. The fifth pump joins `200-02`. `tl completions
     assign-members 200-01 --tags ...` with the other 13; check 13 links with source `module`. Then the 13 plus nothing new: assigning
     the pump of `200-02` to `200-01` is refused with the text, and no event is written.
   - `generate` (3): `lhartmann` runs `tl completions generate-itrs 200-01`: 12 travelers, by route `itr-pump` 4, `itr-motor` 4,
     `itr-valve-manual` 4, and 16 included steps in all; the vessel has none and is named in the `ok` line as "no ITR route". A second run
     exits non-zero with the text and writes no event.
   - `itr` (4), on the first pump: `hsato` submits `itr-pump-a01` (all answers `yes`) and records `a-install`; `cbrooks` submits
     `itr-pump-a02` and `hsato` records `a-align` with it. `hsato` may not confirm `a-install`; `cbrooks`, the author of the sheet, may
     not confirm `a-align` (both 403 with the text, no event). `lhartmann` refuses `a-install` with a reason and confirms `a-align`.
     Check the states: `a-align` `confirmed`; `a-install` attempt 2, `ready`.
3. `world.put` the ids and numbers the later clauses need: the system, both subsystems, the 13 numbers, the vessel, the first pump's
   traveler id and key.

## Acceptance
```
just check
just demo P2-COMPLETIONS
CLAUSES="1 2" TL_DEMO_BACKENDS=sqlite just demo P2-COMPLETIONS
```
Expected: 4 `PASS clause` lines for each of the two databases and the closing line; the short run passes 1 and 2; `just check`
clean. Nothing is left in the work directory, no server or database survives.

## Tests to add
None: the demo is the test.

## Report requirements
`docs/templates/haiku-report.md`, with the `PASS` lines and the run time of each database.

## Escalation triggers
- Stop and report *Blocked* if a command refuses where this ticket says it succeeds, or the reverse: quote the command and the
  text. Do not change a grant, a route or a form to make it pass.
- Stop past 420 lines of the two files together.

## Blocked

## Decision
2026-12-30, orchestrator: "named in the `ok` line" means the driver's own `check`/`RESULT` text, not the output of
`tl completions generate-itrs`, which prints the subsystem and its version only. Check in the ledger that the vessel has no
traveler, and write its number with the words "no ITR route" in the driver's line. No product change.

2026-12-30, orchestrator: the two files may have 593 lines. The 420 was an estimate, and the driver of `P2-QUAL` alone has
more than 1100. Nothing is split or cut. Reviewed by the orchestrator from the diff: pass.
