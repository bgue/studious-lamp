# P2-COMPLETIONS W4: wave security review brief

Range: `git diff c5587acaf..<p2/register head after T4>` (c5587acaf is the base before S1). Skip generated output.
Pieces S1 to S5 together. Budget 450 k tokens. Findings `F<n> <HI|MD|LO> file:line`; fix nothing. Run your own proofs.
Contract: ADR-0090; plan rows S1 to S3, S6, S7 of `docs/build-spec/module-designs/completions.md` 6.4 (S4 attestation and
S5 export are not built). Each piece had one review; ask what a single review could not see.
Do not decide a permission or confidentiality question: report it with a default.

1. Proposals and later-hidden tags (known LO): `propose_members` stores tag numbers as text; the proposal reader filter
   works on record ids. A tag restricted after filing: who reads its number (review queue, feed, events, MCP, webhooks,
   activity, search)? Is it reachable by any door today?
2. Holds, offers and page agree: for every row of `test_holds.py`'s table, `holds.blockers` is empty exactly when no row
   of the page says `blocked`, and no offered or web/terminal act passes a held step. Check `module.py` actions (none on a
   `system`), `kit/offers.py` (no other module's offers changed), waive, `ConfirmAssignment` lines, step correction and
   refuse-then-record, a second walkdown, a sheet voided or returned after recording.
3. Reader with a restricted subsystem (stand in a `ConfidentialSource` for `completions.System`): every list, count, page,
   export, traveler list, `my work`, feed and agent read. `holds.blockers` raises `ModuleHookError` for a subsystem the
   lowest reader does not read: which lists fail for which reader, and does the failure tell anybody what exists?
4. Restricted member tag or punch item on a readable subsystem: `n/a` everywhere, no number, key or count on API, web,
   `tl`, MCP, export, the refusal text, or through statement or ordering differences (five kinds of reader).
5. Delegation: `CreateSystem` and `AssignMembers` are `eligible` (ADR says `excluded:reserved`). Show that no delegation
   policy, rule, automation, inbound endpoint or `tl` path accepts a proposal without a person; no other completions or
   route sign command is proposable. Agent token on every new route and command is refused.
6. Generic routes and acts on `completions.System` and member tags: a company route with `sign`, `waive`, `AddStep`, hold or
   release; `CreateTraveler`/`VoidTraveler`/reconfigure; `assign` lines; admin link flag and retract, `AddLink`,
   comments, files, merge. Can any remove a hold, add a member, or sign without the sign word and a second person?
7. S1 doer rule across doors: recorder, sheet author, assignee, on ITR and turnover steps, with `ConfirmStep`,
   `ConfirmAssignment`, waive and the quality issue acts.
8. S5 changed core: `completions` in `IN_TREE_SURFACES` (`tl_core/modules.py`) lets the module name API and CLI hooks too.

Out of scope: quality's own `_blockers` reading with no viewer (owner question Q24); model and drawing viewers.
