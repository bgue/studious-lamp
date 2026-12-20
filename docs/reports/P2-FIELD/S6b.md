# P2-FIELD-S6b: HALT plan, the safety fan-out call, Y or one press confirms (tiers A, B, C)

Branch `p2/field-s6b-halt` (from `p2/field` at `c7d6eb5e0`). Status: review round 1 answered (F1 to F6), owner-class review pending (G6b: notified parties and HALT area, the confirm session, the echo wording). About 2,300 lines added with the fixes (source about 620, tests about 1,550, walk rows 110); over the 2,000 line, not splittable (one seam), accepted whole as S2b to S4.

## Deviations (first)
1. **Outside Allowed paths:** `test_channels_notify_content.py` (12 lines: pins the closed template set; widened for the nine `halt.*` rows). **S4 seam, authorised by message 13 (F2):** `inbound/handlers.py` (`InboundContext.text`, default `None`, `repr=False`) and `inbound/receive.py` (4 lines: `replace(ctx, text=item.text)` for a `halt` only). No behaviour change for any other word; confirm and decline get `None`.
2. **Order: parties first, then the echo** (the spec's order), against "fanout.safety last": the echo follows the fan-out by one send. `reply()` never raises; an echo not sent voids the plan. A rollback after the fan-out would still repeat the parties' sends (the S4/G8 "send after commit" DEFERRED row).
3. **Reads need `permits.view`; a permit enters the plan only if the sender also holds `permits.suspend` in its project (F1).** Both are asked in `resolve_target`. A view-only sender gets `halt.none`, no `ch_session` row, no safety notice and no feed line, with the same line and counts as a missing key (key path and area path; the one reply row is the same as for a missing key). The confirm keeps its own check: a sender who lost the word between echo and `Y` gets `halt.refused` from the command. Names copied from the module (type, table, state, event, both words) are pinned by a test.
4. **Area match is NFKC, case-fold and collapsed spaces only (F2, README D13).** The target is the words typed after `HALT` (`typed_target`, cleaned by `clean_body`), not the parse's folded target: an accent or an edge mark is part of the area (`Yard 2.` and `Yard 2` are two areas). Only leading separators after the verb (` ,:;.-`) are cut.
5. **New rows beyond the spec's list:** `halt.toomany`, `halt.partial`, `halt.cancelled`. `ch_session.nonce` is the plan version (never sent); a confirm claims by it. A confirm dedupes by message id (a `Permit.Suspended` of this binding with correlation `channel:<id>`). A text `Y` also confirms on chat; a press must be on the recorded echo ref.

## What was built
`tl_core/channels/stopwork/`: `plan.py`, `halt.py` (`handle_halt`, `typed_target`), `confirm.py`, `store.py`, `lines.py`, `answer.py`; nine rows and the key-list filler in `templates.py`. Wiring: `ReceiveEnv(halt=handle_halt, confirm=handle_confirm, decline=handle_decline, runner=<table runner>)`. Tests: 6 files (about 120 cases, both databases); walk rows `::halt` (hidden permit; view-only sender), collected, not run.

## Review round (message 13)
F1 above. F2 above (tests: two areas differing by an accent or an edge mark are not both matched; the typed target through `receive`; surrogate and format characters). F3 kept: cap 50 permits per plan, echo lists five keys then `+n more` (owner questions below). F4: a redelivered `HALT` whose replay row is gone makes a fresh nonce and a new echo; the first echo's press is dead (test); the parties are not told twice. F5: each `HALT` reads and folds every Active permit of the company (a few hundred rows; no SQL prefilter, since the projects a sender may read are known only through the word table per permit); noted, not changed. F6: covered by the F1 mutant.

## Gates
`just check` green. `just gate` (all `test_channels_*.py`, reserved prefixes, no-sqlite-imports, gate coverage): 1014 passed, 1 failed: `test_channels_inbound_fence.py::test_no_route_of_the_api_or_a_module_is_named_channels`, from `packages/tl-web/src/tl_web/pages/channels.py` (`/web/me/channels`, T07a, in the base `c7d6eb5e0`): S4's route-name fence against T07a's page, not this piece; untouched, orchestrator to decide. `just gate-pg` stopwork tests: PASS, 199 passed. `just pins`: 18 of 19; the red one is S5's `test_module_cli_groups::test_top_level_group_names_are_unchanged`, untouched. No baseline, openapi, schema or `event-schemas.json` change.

## Mutation
Sentinel (a `Y` with no live plan is not refused) killed. Round 1: 5/5 killed (used mark; binding compare; expiry; opt-out; hidden included), +t 1 (store tests). Round 2, 4/4 killed: no `permits.suspend` check; raw text ignored (parse target used); accent-dropping fold; nonce kept on replace.

## Open questions (G6b owner)
4 Wording of the nine `halt.*` lines; `halt.nothing` is one text for no plan, expired, used, other binding and wrong press.
4 Cap: 50 permits per plan (over it: `halt.toomany`, no plan); echo lists five keys then `+n more`; one notice per permit per party (five permits is fifteen texts).
4 The sender needs `permits.view` and `permits.suspend` to plan at all; a viewer gets the line of a missing key.
4 A cancelled plan then a new HALT tells the parties again (a new request).

## Candidate learnings
Two guards that both refuse hide each other from a mutant: check which one a test reaches. A fixture builder used by an unrun walk row should be one function shared with the tested fixture. A handler test must not open a second unit inside the handler (sqlite locks).
