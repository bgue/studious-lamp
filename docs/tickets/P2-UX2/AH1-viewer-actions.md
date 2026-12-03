# P2-UX2-AH1 · action offers know who is asking (UX1 wave review F5; owner: punch too)
kind: piece · review: full (security in the wave review) · branch `p2/ux2-ah1` · base `p2/ux2`. Core interface addition:
APPROVALS line at merge. Plan check 2026-12-03 F10-F14 applied.

## Build
1. Keep `ActionsHook` (3 args, `tl_core/actions.py:59`) for the 14 existing hooks. Add an opt-in viewer-aware hook
   type that also takes keyword `actor`; `allowed_actions` calls it with the actor it already has (callers pass it:
   routes/actions.py ~46, embedded.py ~602-619). Only `permit_actions`, `inspection_actions` and quality punch
   `offers_for` move to it; other modules and their tests are untouched.
2. Pure predicates, one per rule, used by BOTH the command handler and the hook (no copies): `may_decide(requested_by,
   actor)` for ApprovePermit, RejectPermit, IssuePermit (handlers/permit.py ~301 MSG_SELF_ISSUE); `is_party(
   requested_by_or_holder, actor, controller: bool)` for RevalidatePermit, HandBackPermit (each side supplies its own
   `controller`: handler via `_is_controller`, hook via `holds("controller")`); `may_verify(recorded_by, actor)` for
   VerifyInspection (inspection.py ~371) and VerifyPunchItem (punch.py ~306, verify-not-clearer). The hook reads the
   extra row (`requested_by`, holder, `recorded_by`, cleared_by) it needs.
3. Commands keep their refusals and texts unchanged. Agents get no offers.
## Tests
For the seven party-guarded commands above and each reader (the party, another permitted person, a controller):
offered ⇔ the command accepts (run it). Other offers stay table-tested. Hidden record = today's not-found. Update
`tests/golden/actions/results.json` and tui `fakes_actions.py` only where offers legitimately change.
## Gate
`just check`; tl-core actions tests, permits, inspections and quality module tests, tests/golden actions, touched
tui/api files. Mutation: sentinel + 2 (hook ignores actor; hook predicate differs from handler's). Report
`docs/reports/P2-UX2/AH1.md` ≤15 lines. Prefix `P2-UX2-AH1:`.
