# P2-SITEFORMS-S7b: the one-use link, the form due notice, the hard stop line (unit U4b2, part 2)

Status: written 2026-12-21 by the S7 builder at the part boundary (part 1 alone passed ~2,100 lines; the S7 split rule). DISPATCH AFTER S7 PART 1 IS MERGED.
kind: piece
tier: builder
review: full (security code: a one-use link, a notice job, spend)
Labels: security (Sec-9, 13, 16, 17), core (`tl_core/channels`), web (one query on one page), jobs (a due-time run on an injected clock)
Depends on: S7 part 1 merged (`formfill.review`, `bind_confirm`, `limits`, `Built`, keyed open), S4 (`my_forms`), S6.
Branch: `p2/siteforms-s7b`
Worktree: `/home/user/wt/sf-s7b`
Approver: the repository owner (G4b, APPROVALS id P2-SITEFORMS-U4B, shared with S6 and S7): the link (Sec-16), the "form due" template, message spend.

## Goal
Items 6, 7 and 8 of `S7-fill-bindings-review.md` (read them there; they stand as written), on the part 1 tree. In short: a long review gives a one-use link to the signed-in fill page with the answers preloaded; a message distribution sends one fixed "form due" text at its due time; a fill held at the hard stop gets one line with the web link, once; the demo clauses 3 (message leg) and 10.

## What part 1 built that this part uses (read, do not re-derive)
- `formfill/review.py`: `review(uow, ctx, fill, view, built)` makes the plan and sends the line; the long form is `lines.review_long(code, count, link_url="")` and its row `form.review_long` already ends in `{link}` (a leading space and the URL, or nothing): pass the link here. `driver.held(sent)` is "unsent and not blocked"; `driver._closed` rolls a step back when its line was held (S6 hand-over rule 3).
- `formfill/limits.py` reads `forms.message.*` per message; `driver.off` answers `help` when the switch is off.
- Prompt class (`lines.PROMPT_IDS`): `form.question`, `form.bad`, `form.ready`, `form.review`, `form.review_long`, `form.sent`; the essential set is still six ids. `form.capped` is essential (it is the one line a held fill gets); the S7 spec names it.
- `notice.form_due` and `form.capped` are new rows of the closed set (G4b reads the wording): `form.capped` `{url}`, `notice.form_due` `{code}` (form code), `{time}` (HH:MM), `{link}`; add the `KIND_WORDS` row the notice needs. `render` has a closed branch per filling; follow `_review`.

## Design (as S7 items 6 to 8, with these corrections)
1. **Link** (S7 item 6): `ch_form_link(link_hash PK, binding_id, fill_id, expires_at, used)` in `schema/modules/channel/ops.yaml`, `names.OPERATIONAL_TABLES`, the three pin tests (`test_ddl`, `test_generate`, `test_tables`); `formfill/link.py`: `issue(conn, binding, fill, now)` (80 random bits, store `sha256(token)`, life 10 minutes), `redeem(conn, token, account, now)` (the signed-in account must be the binding's account, unused, unexpired, for a live fill; marks used in the same unit as the read). The page is `pages/forms.py` `_fill_page` with ONE optional query `fill=<token>` on the existing route; any other case is the one 404 page of a missing form (same bytes). `review` passes the link into `review_long` only when `api.public_base_url` is set; with none, the long review has no link (as part 1). No answer in a URL, a log or a header; no inline script or style. Tests: another account, a second use, an expired link, a link of a dropped fill, the same bytes; `repr` of the issued link hides the token.
2. **Due notice** (S7 item 7): `tl_mod_forms/due_notice.py` `run_due(open_uow, env, now)` as written there, reusing `my_forms` for the period rule; `NoticeRequest(record_id=<distribution id>, record_key=<FDS key>, kind_word="record", scope, klass="blocking", template_id="notice.form_due", event_id=f"due:{distribution id}:{period}")`; at most 200 recipients a run. No scheduler is built (the world calls it after the clock moves, as `NoticeWorker.run_once`; the orchestrator owns a DEFERRED row). Driver: `p2_siteforms_c03_distribute.py` `leg_msg` (06:30: `rgarcia` gets the one text; `pnair` none; a second run none; `cbrooks`, who submitted, none), on both adapters.
3. **Hard stop** (S7 item 8): when a prompt, the review or a refusal of an in-fill step comes back `Sent.sent == False` with reason `day_cap` or `budget`, one essential `form.capped` line with the web path goes out, once per fill (a flag in `state_json`); the fill waits for its idle purge. Part 1 already rolls the step back when the line is held; this part adds the one line and the flag. Tests with the caps lowered: every prompt metered, the hard stop sends one line and a second answer sends nothing more, `ch_meter` units match the replies. Driver `p2_siteforms_c10_cost.py` (create).

## Allowed paths
`packages/tl-core/src/tl_core/channels/formfill/{link.py (create),driver.py,review.py,lines.py,limits.py}`, `.../notify/templates.py` (the two rows and their renderers), `packages/tl-modules/forms/src/tl_mod_forms/due_notice.py` (create) and `.../forms/tests/**` (new files), `packages/tl-modules/channel/src/tl_mod_channel/names.py`, `packages/tl-modules/channel/tests/test_tables.py`, `schema/modules/channel/ops.yaml` and its generated output, `packages/tl-web/src/tl_web/pages/forms.py` (the `fill` query only) and its tests, `packages/tl-testkit/src/tl_testkit/channels/**`, `packages/tl-core/tests/test_channels_formfill_*.py`, `test_channels_notify_content.py`, `packages/tl-schema/tests/test_ddl.py`, `test_generate.py`, `dev/demos/p2_siteforms_c03_distribute.py` (`leg_msg`), `p2_siteforms_c10_cost.py` (create), `docs/reports/P2-SITEFORMS/S7b.md`. Not allowed: `runner.py`, `types.py`, `act.py`, `formplan/**`, `stopwork/**`, `tl_core/forms/**`, any new command or event, the baselines.

## Mutation cap
Sentinel (the link marked used after the read, not in the same unit: a second use works) plus at most 4: (1) the link usable by another account; (2) the due job sends to a person who already submitted; (3) the hard stop sends the link line on every answer; (4) `form.capped` sent while the fill is not held.

## Gate
`just check` (red ONLY at `tl_schema.compat --check`, owner-held), then once `just gate` on the formfill, notify content, forms, channel, web forms, ddl and generate tests, the walk and `dev/tests`; `just gate-pg` on the link, due-notice and formfill tests; `CLAUSES="3 10" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS` once; `just pins`. Report at most 65 lines; builder return at most 15.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
