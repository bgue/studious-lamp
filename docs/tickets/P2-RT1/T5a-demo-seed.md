# P2-RT1-T5a — demo project: the route section (seed)

Status: staged (r5 2026-12-19; split from T5 with T5b and T5c; dispatched after the web batch merges: needs T1a, T1b, T2a to T2c only for the clauses it feeds, not for its code, so it may run beside the web batch if a slot is free; the section 6 check is re-run by the round that dispatches it)
Tier: haiku
Kind: ticket
Review: full
Labels: dev, demo
Depends on: S1 to S5 merged (commands, package, read layer); T0a. No web ticket is imported.
Branch: `p2/rt1-t5a-demo-seed`
Worktree: `/home/user/wt/rt1-t5a`

## Haiku-ability check (`01-tiers.md` section 6), r5 pre-check
1 five files to read: yes (list below). 2 the commands and `RtWorld` are in the tree: yes. 3 a test file following `tests/tools/test_demo_project_scaffold.py`: yes. 4 about 150 lines of generator, 140 of test, 3 lines of registration in 5 files: yes. 5 no Sonnet-table row (it runs real commands through handlers): yes. 6 no schema change; the package fixture is read, not edited: yes. 7 yes. To re-check at dispatch: the count pins named below, and that the credited scope items the progress section uses are not the ones chosen.

## Goal
`dev/seed/demo_project/route.py` registers the section `route` (`register("route", build, needs=("route.Traveler", "assign.Assignment", "awp.ScopeItem"))`), built through the real handlers as `scaffold.py` is (`_run(world, who, day, handler, model, **fields)`, `world.on(day)`, `viewer_for_actor`, no random draws):
1. The administrator `mokafor` publishes `co.acme.routes@1.0.0` (the fixture `schema/fixtures/packages/co.acme.routes@1.0.0.yaml`) through the schema registry's publish command (the call `RtWorld.editions` and the S1 tests use; copy it, do not invent one).
2. For the first two scope items of commodity `concrete` of P200 (key order; none when there are none: the section says so in one line, as `scaffold.py` `NO_REQUESTS_NOTE`), `lhartmann` (user; quality superuser, so the hold inspection can be planned) creates a traveler on the route `concrete-pour` v1 (`CreateTraveler`, the actor needs the quality plan word: the demo people already hold it, check with `world`).
3. On the first traveler: `lhartmann` offers `formwork`, `rebar` and `embeds` to the civil foreman `pnair` (`OfferAssignment`, window the two days from `TODAY`); `pnair` accepts. People and words: the demo people hold no `route` or `assign` module grant and `core.py` is not touched: the account role `user` carries the record, offer and accept words, `hsato` (quality superuser) verifies the hold inspection in T5c, and the administrator `mokafor` holds every word, so he is the confirmer (neither doer nor assignee). Nothing is recorded, nothing confirmed: the demo script (T5b, T5c) does that, so no IWP progress figure moves in the seed.
4. The second traveler is left Open with no assignment (clause 2 and the hidden-equals-missing clause use it).
`dev/seed/demo_project/registry.py`: add `"route"` to `ORDER` after `"progress"` and before `"forms"` (the pin `test_demo_project_models.py` needs `ORDER[-1] == "models"` to stay true). `dev/seed/demo_project/__init__.py`: add `route` to the import list. These two lines and the new file are the only code.

## Interfaces (pasted at dispatch from the tree)
The commands as built: `docs/reports/P2-RT1/S3.md` ("As built"); the S5 figure call: `docs/reports/P2-RT1/S5.md`. Seed pattern: `dev/seed/demo_project/scaffold.py` (whole file, 150 lines), `registry.py` lines 1 to 50. People and words: `dev/seed/demo_project/core.py` (`ADMIN`, the accounts), `world.py` (`World`, `PROJECT`, `TODAY`, `actor_of`).

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`dev/seed/demo_project/scaffold.py`, `registry.py`, `world.py` (abridged), `tests/tools/test_demo_project_scaffold.py` (the model of the test), `packages/tl-modules/assign/src/tl_mod_assign/testing.py` lines 85 to 130 and 196 to 210 (package, editions, `traveler`), `docs/reports/P2-RT1/S3.md`.

## Allowed paths
`dev/seed/demo_project/route.py` (create), `dev/seed/demo_project/registry.py` (one `ORDER` line), `dev/seed/demo_project/__init__.py` (one import), `tests/tools/test_demo_project_route.py` (create), the count pins named below, `docs/reports/P2-RT1/T5a.md`.

## Tests to add
`tests/tools/test_demo_project_route.py`, run as `test_demo_project_scaffold.py` runs (a child process builds a fresh SQLite ledger with `--sections core,engineering,awp,constraints,requisitions,route`): the package is published; two travelers on concrete items in key order, each with the route's step list and a hold inspection linked; one assignment of three step lines Accepted for `pnair`; the second traveler has none; no `Step.Recorded` event exists; the same run twice gives the same ledger hash (deterministic); a run without `awp` concrete items says the one line and builds nothing; `ORDER.index("route")` is after `"progress"`.

## Pins (name them in the report; `ls`-checked)
Run all of `tests/tools/test_demo_project.py`, `test_demo_project_anchors.py`, `test_demo_project_awp.py`, `test_demo_project_constraints.py`, `test_demo_project_forms.py`, `test_demo_project_inspections.py`, `test_demo_project_materials.py`, `test_demo_project_models.py`, `test_demo_project_permits.py`, `test_demo_project_progress.py`, `test_demo_project_quality.py`, `test_demo_project_release.py`, `test_demo_project_requisitions.py`, `test_demo_project_scaffold.py`, `test_demo_project_schedule.py`, `test_demo_project_weekly.py` (all exist): any that counts rows of all sections (records, events, inspections: the hold inspection adds two) moves in this ticket with a one-line comment; `test_demo_project_models.py` must not move.

## Acceptance
```
uv sync --all-packages
just check
just gate tests/tools/test_demo_project_route.py tests/tools/test_demo_project.py tests/tools/test_demo_project_models.py tests/tools/test_demo_project_progress.py tests/tools/test_demo_project_inspections.py tests/tools/test_demo_project_scaffold.py
```
(then the rest of the family above; the gate output lists which ran). Expected: all pass; `just check` clean. Commits `P2-RT1-T5a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T5a.md` (deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: the publish command or a handler differs from the pasted interface; the generator needs a person or word the demo project lacks; a pin outside the family moves; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D37 (orchestrator, 2026-12-19, on the implementer's block): option (b). The route section creates its own two concrete scope items in P200 (commodity `concrete`, unit `m3`) through the existing scope-item command, inside `dev/seed/demo_project/route.py`; it does not touch `scope.py`, `UNIT_OF` or any other section's draws. The section must still pass the pins that count rows of other sections unchanged (it runs after `progress`). The no-item line stays as the fallback and gets one test. Also accepted: the section-local provider with `LedgerRegistrySource`, the package drafted by `ipetrov` and approved by `mokafor`, and handlers run through `World.run` (the words are asserted in the test, not checked in the seed).
D35 (STATE.md): T5 split in three at r5.
