# P2-UX2-AH1 · action offers know who is asking (UX1 wave review F5)
kind: piece · review: full (security in the wave review) · branch `p2/ux2-ah1` · base `p2/ux2`. Core interface change:
APPROVALS line at merge.

## Today
`tl_core/actions.py:59 ActionsHook = Callable[[Connection, str, Holds], list[ActionOffer]]`: the hook sees the
record and the viewer's role levels, never the viewer. So permits offer Approve/Reject to the requester,
Revalidate/Hand back to a non-holder, inspections offer Verify to the recorder; the command then refuses with a fixed
text (DEFERRED row "Action offers on permits and inspections ignore who asks").
## Build
1. The hook also receives the viewer's actor id (keyword or a small context object; keep old hooks working, or move
   every registered hook in the same unit; list them). `allowed_actions` passes `actor`.
2. Permits and inspections hooks drop the actions their command would refuse for that party (self-approve,
   holder-only revalidate/hand back, verify-not-recorder), using the SAME predicate the command uses (one function,
   no copy), so offer and command cannot drift.
3. Commands keep their refusals unchanged (defence in depth). Agents still get no offers.
## Tests
Per action: requester/holder/recorder vs another permitted person: offered exactly when the command would accept;
a test that walks every offered action for each reader and runs it (offered ⇒ accepted; refused ⇒ not offered).
Hidden record: same not-found as today.
## Gate
`just check`; tl-core actions tests, permits and inspections module tests, touched tui/api files. Mutation: sentinel
+ 2 (hook ignores actor; offer predicate differs from command's). Report `docs/reports/P2-UX2/AH1.md` ≤15 lines.
Prefix `P2-UX2-AH1:`.
