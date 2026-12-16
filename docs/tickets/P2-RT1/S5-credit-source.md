# P2-RT1-S5 — credit: a progress-source interface in `awp`, and the traveler as a source

Status: staged (r1 2026-12-15; dispatch in wave W3 after S3 merges, beside S4; the dispatching round pastes the as-built S3 signatures and removes this line)
kind: piece
tier: builder
review: full
Labels: core (awp interface), parity
Depends on: S2 and S3 merged (S4 not needed: this piece reads rows, not views)
Branch: `p2/rt1-s5-credit-source`
Worktree: `/home/user/wt/rt1-s5`
Approver: the repository owner, one APPROVALS line for the new progress-source interface in `awp` (a cross-module core interface); human PR approval.

## Goal
A confirmed step moves the earned percent of its IWP. `tl_mod_awp.progress` gets a small registry of progress sources (a source answers, per scope item, an exact earned fraction or "not mine"); the engine asks the sources first and falls back to the manual rules of credit for any item no source claims; the `route` module registers the traveler as a source (confirmed steps only, by the route's `credit` weights); and a confirm in S3's unit of work recomputes the IWP's stored figure. Rules of credit stay untouched as the fallback. Both adapters give the same numbers.

## Brief references (pasted, abridged; ADR-0040 d20; plan check F10)
Credit follows confirmation and feeds progress and earned value. Earned = step weight x (quantity confirmed / quantity planned, or 1). It feeds `awp.IwpProgress` as a new source (the route version stands where the edition stands) for scope items with a traveler; manual rules of credit stay for scope without one. The AWP progress engine has no cross-module source and no recompute trigger today: RT-1 builds a progress-source interface in `awp` (a source registers, and a confirmed step fact triggers the IWP recompute) as its own builder piece, with parity on both adapters.

## Built facts (tree `bc022cf37`; read, do not re-derive)
- `tl_mod_awp/progress/engine.py`: `compute_figure(conn, iwp_id, rules, manual)` loops `scope_items(conn, iwp_id)` and calls `_earned_steps(conn, rules, item, held, known)` per item, returning `(percent Fraction, step names, missing_type)`; `Figure`, `ItemEarned` (`item_id`, `key`, `commodity`, `pct`, `steps`, `hours`), `figure_of`, `earned_fraction`; rounding is half-up once, at the output (`round_half_up`); sums are exact (`Fraction`); the figure is computed unfiltered (rule 1).
- `tl_mod_awp/handlers/progress.py`: `record_progress(uow, ...)` writes `IWP.ProgressRecorded` (the event holds the whole figure) and `_owner_iwp(uow, item_id)` finds the IWP of a scope item; scope-item state moves (`handle_install_scope_item`, `handle_verify_scope_item`) already call it, so a recompute inside another command's unit has a precedent. The projector `projectors/progress.py` replaces the row of its IWP from the event and never calls the engine.
- `tl_testkit/awp/progress_world.py` is the test world of the progress engine; `packages/tl-modules/awp/tests` holds its tests.
- S3: `tl_mod_route.readiness.read_effective(conn, traveler_id, viewer)` and `effective_states` give the effective step states (a gate step is `confirmed` by its inspection's verify); the confirm handlers (`ConfirmStep`, `ConfirmAssignment`) end in one place per command (`handlers/confirm.py` or as built).

## Design fixed by the supervisor (change only by *Blocked*)
- **Interface** (`tl_mod_awp/progress/sources.py`, new): `ProgressSource` Protocol with `name: str` and `def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None` where `SourceFigure` is a frozen dataclass {`fraction: Fraction` (0 to 1), `steps: tuple[str, ...]` (names earned), `source: str`}; `None` means "no figure from me for this item". `register_source(source) -> None` (a second source of the same name replaces the first; a process-wide registry, cleared by `clear_sources()` for tests), `sources() -> tuple[ProgressSource, ...]` in registration order. First source with a non-`None` answer wins; none registered or none claiming leaves the manual rules exactly as today (a golden test: the existing progress tests pass byte-identical with no source registered).
- **Engine hook**: in `compute_figure` each item asks `sources()` first; a claimed item uses `fraction x 100` as its percent and its step names, bypassing `_earned_steps`; `missing_type` is unaffected by a claimed item; the edition text of the figure stays the rules edition (the route version is recorded on the traveler, not on the figure). Manual credit for a claimed item is ignored and `RecordManualProgress` on a claimed item is refused with a fixed text (`item_has_traveler`), so two credit paths never disagree; a test pins both.
- **Traveler source** (`tl_mod_route/credit_source.py`, new; registered when the module spec loads, by one call in `module.py`, and `tl-mod-route` depends on `tl-mod-awp`): for a scope item with one non-void traveler: resolve the pinned route (S3's resolver) and the traveler's `steps_json`; included steps only; earned steps = steps whose effective state is `confirmed`; fraction = sum of earned weights (by quantity: weight x min(1, confirmed quantity / planned quantity); a `by_quantity` step with no planned quantity counts weight 1) divided by the sum of weights of all included steps with a `credit` key; a traveler whose included steps carry no credit weight answers `None`. A step that is only `done` earns nothing. A gate step earns when its inspection is `Verified` with a passing result. Exact `Fraction`, no rounding in the source.
- **Recompute trigger**: S3's confirm unit calls `awp.handlers.progress.record_progress` for the IWP of the traveler's scope item (`_owner_iwp`) after the `Step.Confirmed` events and before the unit ends; no IWP, no call; the figure the event stores is `figure_of` with the traveler source in force. The actor and access of that write are as the scope-item moves use them (derived data, no new word). The calls are added to S3's confirm handlers in at most 20 lines (the one S3 file you may edit); a hook an S3 refactor would need is *Blocked*. A hold or a refusal changes no earned figure and triggers nothing.
- **Parity**: the same world on SQLite and Postgres gives equal `Figure` (percent text, item percents, step names).

## Context (at most 10)
`packages/tl-modules/awp/src/tl_mod_awp/progress/engine.py` (lines 1 to 120, 237 to 415); `handlers/progress.py` (70 to 135); `projectors/progress.py`; `packages/tl-testkit/src/tl_testkit/awp/progress_world.py`; `packages/tl-modules/route/src/tl_mod_route/{readiness.py,module.py}` and the confirm handler; `docs/reports/P2-RT1/S3.md`; `docs/adr/0040-route-step-traveler-assignment.md` d20 (pasted above).

## Allowed paths
`packages/tl-modules/awp/src/tl_mod_awp/progress/{sources.py,engine.py,__init__.py}`; `packages/tl-modules/awp/src/tl_mod_awp/handlers/progress.py` (the `item_has_traveler` refusal only) and `errors.py` of awp if a fixed text needs an error class; `packages/tl-modules/route/src/tl_mod_route/{credit_source.py,module.py}`, the confirm handler file (at most 20 lines, the recompute call), `packages/tl-modules/route/pyproject.toml` (dependency line `tl-mod-awp`) and `uv.lock`; tests (create): `packages/tl-modules/awp/tests/test_progress_sources.py`, `packages/tl-modules/route/tests/test_credit_source.py`; pinned lists that fail only because an error row exists (rule 12; list each); `docs/reports/P2-RT1/S5.md`. Not allowed: `schema/**`, the S3 handlers beyond the call above, `tl_core/**`, web, CLI, MCP, TUI, other modules, any dependency but the one named.

## Tests to add
- Interface: no source registered, the existing progress tests unchanged; a fake source claims one item and not the other (claimed uses the fraction, the other the rules); first claiming source wins; registering the same name replaces; `clear_sources` empties; `None` falls back.
- Traveler source (a world with the concrete scope item, a traveler on `concrete-pour`, S3's commands): nothing confirmed gives 0; formwork confirmed gives 15.0 of the item; a recorded but unconfirmed step gives 0; the gate earns on verify and not on result alone; the pour by quantity (planned 20 m3, confirmed 10: 40 x 0.5 = 20); a quantity above plan counts 1; a `when`-excluded step leaves the denominator (cold-weather step has no credit, so no change; a second fixture route with a credited excluded step proves it); an item with no traveler uses the rules; `RecordManualProgress` on a claimed item is refused.
- Trigger: `ConfirmStep` then the IWP's stored figure (`earned_fraction`) moved in the same unit; `ConfirmAssignment` over three steps recomputes once, to the final figure; a refusal, a hold and a refuse-confirm leave the stored figure and the ledger length unchanged; a scope item in a CWP with no IWP triggers no write.
- Exactness: three items with different hours (weights) and one claimed: the IWP percent equals the hand-computed `Fraction`, rounded once.
- Parity: the trigger and exactness cases on SQLite and Postgres.

## Mutation cap
Sentinel (the source counts `done` steps as earned: the unconfirmed test fails) plus at most 5, 3 lines: (1) the engine ignores `sources()`; (2) denominator uses all steps, not the included ones; (3) quantity ratio not capped at 1; (4) the recompute is skipped on `ConfirmAssignment`; (5) `RecordManualProgress` allowed on a claimed item.

## Gate
`just check`, then once: `just gate packages/tl-modules/awp/tests packages/tl-modules/route/tests packages/tl-testkit` and `just gate-pg packages/tl-modules/awp/tests/test_progress_sources.py packages/tl-modules/route/tests/test_credit_source.py` (both files are created by this piece, names pinned; ls them before the gate). If the awp tests are many, gate them per package (L-P2-I1-2). Run what is named, once. Run the pin-list tests your diff moves in this gate and name them in the report (reviews of S1 and S2 found only gate gaps).

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-RT1/S5.md`; first line deviations or none. Name the interface as built, the refusal text, where the recompute call sits, the pins moved, three mutation lines, gate lines, candidate learnings. Commits `P2-RT1-S5: <summary>`, ending with the attribution trailer your harness requires; no model names in committed files. Do not merge; do not push.

## Escalation triggers
Blocked if: the recompute needs a ledger or event change; a source cannot be registered without a `ModuleSpec` field; the engine's rule 1 (unfiltered) would have to change; the S3 confirm handler cannot take the call in 20 lines; the existing progress tests need a change to stay green; two failed gates.

## Blocked
(builder writes here)

## Decision
D10 (r1): the denominator is the included steps that carry credit (a `when`-excluded step does not lower the percent). D11 (r1): a claimed item refuses manual credit, so there is one credit path per item.
