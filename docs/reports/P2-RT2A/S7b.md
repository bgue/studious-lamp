# P2-RT2A-S7b report: agents propose a traveler, a step record, a location and an offer

## Deviations
1. Size: 516 lines added to `src` (472 non-blank), over the 450 stop. Nothing was cut to fit; most is tool signatures.
2. `just pins` is red on one test: `dev/tests/test_pins_update.py::test_the_permissions_snapshot_is_current`.
   `dev/permissions.snapshot.json` needs the four proposable rows (orchestrator's entry, not written). `just check` is green.
3. **Side effect in core, for the owner.** `agent_scope._closed_record_types` counts a module as closed to agents only when
   it has no proposable row. `route.Traveler`, `assign.Assignment` and `assign.Crew` are no longer in it: an agent can now
   file a core proposal that names one (probed: `link_records` core record `references` traveler or crew files, was
   "an agent cannot propose this change"). A link FROM one, psets and transitions are still refused by the record type.
   Keeping them closed needs an edit of `tl_core/services/agent_scope.py`, outside the allowed paths. No test covers this.
4. The tools are in `tl_mod_route/tools.py` and `tl_mod_assign/tools.py`; `identity.py` needed no edit.
5. Edits outside the named lists: route and assign `tests/test_commands_wiring.py` and `tests/test_module_spec.py`
   asserted that nothing is proposable; they now assert the exact rows. `test_api_proposals.py` needed no edit (its
   count is of commands refused on `/commands`, unchanged), so no "+4".
6. Owner edit under `tests/confidentiality`: `test_rt1_walk.py`, one test: "no command is proposed" narrowed to "exactly
   the four are", and renamed `..._command_runs_for_it`. `test_web_imports.py` not edited.
7. `done_at` is a text argument (at most 40 characters), so the tool schema can bound it.
8. The route and assign READMEs still say "none proposable" (outside the allowed paths).

## PERMISSION DELTA (gate G3, owner; no approval recorded)
`pins_update --delta-only --base f7605057c`:
```
commands: +0 -0 ~0
access words: +0 -0 changed 0
exclusions: +0 -4 ~0   (CreateTraveler, OfferAssignment, RecordStep, SetTravelerLocation)
delegation marks: +0 -0 ~0
proposable rows: +4 -0 ~0   (CreateTraveler, OfferAssignment, RecordStep, SetTravelerLocation, all `user`)
events: +0 -0
```
Not seen by that tool: MCP actions +`mcp.propose_traveler`, +`mcp.propose_step_record`, +`mcp.propose_traveler_location`,
+`mcp.propose_assignment_offer`; and deviation 3. An agent needs a granted `user` role on the module to file;
`propose_traveler` of a gated route also needs one on `quality` (the nested inspection plan).

## Gate (verbatim)
```
route, assign, services, rt1 walk: part 1: exit 1, 5 failed, 1521 passed in 647.97s (0:10:47)
  (the 5: deviation 5) -> the four files rerun with pytest: 44 passed in 0.29s
tl-mcp (-n 2): part 1: exit 0, 833 passed, 1 skipped in 518.93s (0:08:38)
tests/tools, tl-core and techreg agent files: part 1: exit 0, 423 passed in 1285.34s (0:21:25)
tl-api, tl-cli, tl-tui, tl-web files (-n 2): part 1: exit 0, 392 passed in 337.13s (0:05:37)
gate-pg, new tests: part 1: exit 0, 39 passed in 178.84s (0:02:58)
just pins: part 1: exit 1, 1 failed, 253 passed in 91.28s (0:01:31)   (deviation 2)
```

## Mutants (new tests, SQLite)
Sentinel (route proposes nothing) killed, 12 failed. 5/5 killed: reconfigure added to proposable (1), `RecordStep` eligible
(1), traveler key resolved without the viewer (1), offer keeps the agent as `actor` at accept (2), no precheck (5).

## Claims without a test
- Accept from the command line passes the module roles (`tl_cli/proposal.py` passes `holder`); tested through the
  service as the API calls it, not through `tl proposal accept`.
- `done_at` left out means the time of acceptance, not of proposal (the handler's own default).
- Offer lines of two travelers, and `reassigned_from`: the first is the handler's refusal, the second is not a parameter.
- A null character in a text argument answers a refusal that differs by argument (schema, "not published", "no such
  step"); only keys answer the one text. Tested: none is a bare error, on both databases.
- `propose_reconfigure` is not built (Q23); `ReconfigureTraveler` keeps its exclusion row.
