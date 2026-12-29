# P2-QUAL SR1: fixes of the wave security review   kind: piece   review: full (re-check by the wave reviewer)   tier: builder

Base `p2/register-q3b` at a602bcbe8. Branch `p2/register-qsr`, worktree `/home/user/wt/register-qsr`. Before U4a (both may touch `kit.yaml`).
Start of the tests: the reviewer's probes `scratchpad/qwave/test_w1.py` to `test_w7.py`; show each failing first, then assert the fix. Both databases.
**Not touched:** viewer paths, `packages/tl-modules/models/**`, `test_web_imports.py`, the route packages, event schemas. No baseline, pin manifest or permission snapshot refreshed. No new command, no new input.

1. **F1 HI: an issue is raised against the issue, not beside it.** `handle_raise_issue`: when `about` is the traveler of an issue, or an inspection whose traveler (the gate it is, or the one it reinspects) has an issue as subject, refuse with one text:
   "raise it against the issue itself". Any state of that issue. Asked after `load_record`, so a hidden or foreign id answers as missing first. The proposal of an agent refuses at the same place as every other rule of the raise.
   Take `("quality.Issue", TRAVELER)` out of `ALLOWED` in `tests/confidentiality/test_issue_depth.py`. A traveler or a gate inspection of any other record stays allowed. Tests: raise by API, by proposal, chain of a reinspection; a CAR on the NCR still holds it.
2. **F2 MD: a signature comes after what it signs (D20).** New check in the route module, called by `check_step` (only with `seen`: a refusal stays free) and `check_waive`: a step that names `sign` is confirmed or waived only when every included step before it
   (`after`, followed through steps the traveler left out, gates too) is Confirmed or Waived. Text: "the steps before this one are not signed yet: {steps}" as `name (key)`. Steps without `sign`, and recording, stay as they are.
   Offers, assignment confirm and the issue commands follow because they call the same checks; show it for each. Tests: the reviewer's order; `close` with `disposition` reopened; waiving a whole NCR works in route order and only so;
   the last act on every shipped quality route is the one on `close`; the demo routes `co.acme.routes` are unchanged.
3. **F3 MD: a held gate is not passed.** The accepting verify of an inspection that is the gate of a Held step of a live traveler is refused with `MSG_HELD` (in `pass_gate`/`complete_after_gate`, before anything is written); a rejecting result and its verify stay free.
   After the lift the same verify passes, the traveler completes and the credit is stored. Tests: gate-only issue, qsr, scope item with credit, a reinspection.
4. **F4 MD: an edit never skips a step (D21).** `handle_edit_issue`: when the new values of the fields a `when` may name would include a step that this traveler left out and nobody added, refuse: "this change needs the step {name (key)}: a controller adds it first (Reopen step)".
   Use the route module's own planning function on old and new values, no copy of its rules. An edit that would leave a step out changes nothing in the traveler, as now. A route that no longer loads: as now. The doc text of `EditIssue` in `kit.yaml` says so. Tests: minor to critical refused, step added, then accepted; other fields free.
5. **F5 LO: the evidence is younger than the work.** The "since" of a record is the later of today's mark and the last `Step.Recorded` of the steps directly before it (`after`). Tests: a verification form sent before the correction was recorded is not taken; one sent after is.
6. **F6 LO: who wrote the form.** A form that an agent proposed shows "by <person>, proposed by <agent>" in the signer's line (source of its `Submission.Submitted`). Test through the proposal.

Known limits, logged by the orchestrator, not built: one controller cancels a gate inspection and the issue can then only be voided; reopening a step leaves later signatures standing (Q21).
Mutants: sentinel plus one each for 1 to 5. Gates: `just check`; `just gate` quality + route + assign + tests/confidentiality; `tests/kit`; the issue, route and assignment tests of API, CLI, TUI, web, MCP; `just gate-pg` quality and route; `just pins`; demos P2-RT1, P2-INSP, P2-PUNCH, P2-REGISTER once each at the last code change.
Size: about 150 production lines. Stop past 300, or when a rule here breaks a shipped route or demo: report, do not bend the rule. Report `docs/reports/P2-QUAL/SR1.md`, at most 60 lines.

## Round 2 (re-check of the fixes; F3 to F6 fixed, two variants open)
F7 MD: when `about` is not itself an issue, `MSG_BESIDE` if any record of its subject chain is an issue (the traveler and gate lookups stay).
F8 MD: in `steps_before` a gate counts every earlier step of the route as before it, as R008 does.
F9 LO: the form line names the agent when any `Submission.Submitted` of the form has an `mcp:` source (the latest such one).
Gates: check; quality, route, assign, tests/confidentiality; issue tests of API and MCP; gate-pg quality and route; one mutant per fix; demo P2-RT1.
