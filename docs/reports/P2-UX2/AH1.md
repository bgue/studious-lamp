# P2-UX2-AH1 report: action offers know who is asking
Deviations: none to scope. Tests outside the named list were updated where offers legitimately change
(`tl-api/tests/test_api_permits.py`: uma is no longer offered Revalidate or Hand back on a permit rob
requested; rob added as a token holder). `tests/golden/actions` and tui `fakes_actions.py` needed no change.
No schema, event or API contract change.

- Core: `tl_core.actions.ViewerAware` (opt-in wrapper) and `ViewerActionsHook` (keyword `actor`).
  `allowed_actions` calls a wrapped hook with the actor it already had; the 14 other 3-argument hooks
  and `ModuleSpec.actions` typing (`ActionsHook | ViewerAware`) are otherwise untouched. Agents still get `[]`.
- Pure predicates, one per rule, imported by both the handler and the hook: `tl_mod_permits.parties`
  (`may_decide` for Approve, Reject, Issue; `is_party` for Revalidate, Hand back) and
  `tl_mod_quality.parties` (`may_verify` for VerifyInspection and VerifyPunchItem). Refusal texts unchanged.
  The hook reads `requested_by`, `recorded_by` or `cleared_by` from the module's own row.
- Moved to the viewer-aware type: `permit_actions`, `inspection_actions`, `punch_actions` (`actor` is required,
  keyword-only; checklist `offers_for` passes none).
- Tests: `permits/tests/test_permit_party_offers.py`, `quality/tests/test_party_offers.py` run each of the
  seven commands as the party, another permitted person, a controller, a controller who is also the
  requester or doer, and a viewer: offered if and only if the command accepts. Core test for the wrapper.
- Gate: `just check` clean; `just gate` core actions, permits, quality, tests/golden: 627 passed;
  tui and api actions, permits, insp, punch, web actions: 147 passed, 1 fixed above (re-run 14 passed);
  client and rules tests: 53 passed. SQLite only.
- Mutation: sentinel (may_decide inverted) killed; 4 targeted, 4/4 killed (hook ignores actor, hook
  is_party without controller, verify hook ignores actor, punch handler guard removed). No survivors.
  One of my own mutant restores overreached and was repaired before the final gate.
- Learning candidate: a sed restore must match one line, not a pattern that appears in two predicates.
