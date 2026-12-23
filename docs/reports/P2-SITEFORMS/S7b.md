# P2-SITEFORMS-S7b: the one-use link, the form due notice, metering (branch p2/siteforms-s7b)

Status: PARTIAL, blocked on one item. Security-review fix round (F1 to F5) below. Built and gated: the link (S7 d, S7 item 6), the due notice (item 7), the metering tests and demo clauses 3 (message leg) and 10. NOT built: the `form.capped` line (item 8, DEFERRED (a)); see *Blocked*. `just check` red only at `tl_schema.compat --check` (owner-held; openapi --check, --compat and licences ok by hand).

## Deviations
1. `form.capped` not built (Blocked). The S7b spec calls it essential; the binding rule keeps the essential set at six ids. A budget-held line is the only case it exists for, and only an essential line is sent under a spent budget.
2. `ch_form_link` has one column more than the spec: `digest` (the review's plan digest), so a link binds person (binding), fill and review as the security rule says. Columns: `link_hash, binding_id, fill_id, digest, expires_at, used`.
3. `notice.form_due` names the distribution key, not "<code> due <time>": `send.py` renders a notice from `key`, `kind` and `url` only and is outside Allowed paths. Text: "Throughline: {kind} {key} is due. Reply FORMS to see it.{link}"; `KIND_WORDS` gains `form`. Code and due time need a `send.py` change (S7c candidate).
4. The link is for general forms only (`/web/forms/t/...`): the spec allows one query on `_fill_page` and no new route. A permit form (sign-on, hand-back, raise) gets the count line, no link.
5. Edits outside Allowed paths: `tl_mod_channel/handlers/purge.py` (one line: `link.purge`, used or timed-out links), `schema/settings/platform.yaml` (docs of `forms.message.enabled` and `review_segments`, on request; default stays false), `review.py` logs a swallowed thread-line failure by exception type (DEFERRED (b)).
6. The first c03 leg sorts as `leg_u4_due`, after `leg_u3` (a cbrooks submission settles every distribution of the code); it binds `cbrooks` on the fake chat.

## Built (signatures)
- `formfill/link.py`: `issue(conn, to: Bound, fill, digest, now) -> IssuedLink(token hidden from repr, expires_at)`, `redeem(conn, token, account, now, *, expect=None) -> Fill | None`, `void(conn, binding_id)`, `purge(conn, now)`, `live_count`. Token 80 bits hex, `sha256` stored, life `LINK_LIFE` 10 minutes.
- `lines.review_link_ok`, `review_link_url`; `review.review` voids old links on every review and issues one only for a long review of a general form when `api.public_base_url` is set.
- Web: `GET /web/forms/t/{id}?project=P&fill=<token>`; `_linked_answers` redeems in the unit of work that reads.
- `tl_mod_forms.due_notice`: `run_due(open_uow, env, now) -> DueStats(due, reached, left)`, `period_key`, `MAX_RECIPIENTS = 200`.
- `templates.NOTICE_FORM_DUE = "notice.form_due"`; `names.FORM_LINK_TABLE`, in `OPERATIONAL_TABLES`.

## Link rules (5 lines)
- Bound to one binding, one fill and one review digest; hash only in `ch_form_link`; 10 minutes; one use (one conditional UPDATE claims it, a lost race gets nothing).
- Dies on: use, expiry (boundary expired), a new review (`void`, same answers too), BACK, NO, STOP, idle, a sent form, a binding no longer active and opted in.
- Another account, another form or project, a bad token: `redeem` returns None for every cause; the page answers the one 404 (same bytes as a missing form); a link for another form is not burned.
- No token in a log, an event, a row or a `repr`; no answer in a URL; the page keeps `no-store` and no inline script.
- No base URL or a permit form: no link and no row.

## Due notice rules
`NoticeRequest(record_id=<distribution id>, record_key=<FDS key>, kind_word="form", klass="blocking", template_id="notice.form_due", event_id="due:<id>:<period>")` by `send_notice`, so the day cap, record window, quiet hours, budget, kill switch and opt-out are the notifier's. `my_forms` decides who still owes (period and submissions); a person needs an eligible binding. The period is the day, the shift's first instant or `once`; due moment is the `HH:MM` of the period's first day, never before the period begins. A second run sends nothing (same notice id). Not built: a scheduler (the world calls `run_due` after the clock moves; the DEFERRED row is the orchestrator's); a bare `FILL` after the notice still lists (as part 1).

## Fixed text (G4b reads)
`notice.form_due` above. Review long line is S7's, now with the link: "... NO to drop. https://<base>/web/forms/t/<id>?project=P&fill=<20 hex>".

## Tests and mutation
- New: `test_channels_formfill_link.py` (27), `test_channels_formfill_meter.py` (2), `test_due_notice.py` (14, both adapters), `test_web_forms_link.py` (7); `test_channels_notify_content.py` +1; review +1 (thread trace). Pins moved: `test_tables`, `test_ddl`, `test_generate` (one table), template-set pin +1 id.
- Mutation: sentinel P (claim of the link skipped: second use works) killed (1). 5 targeted: another account allowed (killed), expiry dropped / boundary `>=` (killed), consent check removed (killed), ignore the claim's rowcount (SURVIVED, +t `test_of_two_reads_at_once...` kills it), due job ignores `my_forms` (killed). +t 1. The re-review `void` mutant was not run (cap); its test is `test_a_new_review_voids_the_old_link_even_for_the_same_answers`.

## Gates
- `just check`: ruff, format, pyright 0, generate --check, pin manifest, check-pins green; red only at `tl_schema.compat --check` (`Permit.Requested v1`, S2); openapi --check, --compat, licences ok by hand.
- `just gate` (formfill, formplan, notify content, settings definitions, forms, channel module, web forms, message and sources walks, ddl, generate, demo script test, tests/settings, dev/tests): 1818 passed, 6 skipped (`.gate/summary.txt`). tl-api and tl-mcp untouched, not run.
- `just gate-pg` (link, meter, review, due notice, web link, channel tables, ddl): 219 passed on Postgres.
- `just pins`: 19 entries, 243 passed, exit 0; hidden-SQL headroom 1579 (unchanged standing WARN).
- Demo sqlite `CLAUSES="3 5 6 7 8 9 10"`: clauses 3 (with the message leg), 5, 6, 7, 8, 9 and 10 all PASS (full run 3 5 6 7 8 9 10; 3 and 10 also alone).

## Open decisions for G4b (owner)
Fix round: (1) `form.expired` wording (F5, above), template-set ids unchanged; (2) the dead `{link}` of `notice.form_due` (F2): S7c, or drop `{link}` from the row meanwhile; (3) `DueStats.left` is an upper bound.
Settings keys unchanged (94). New: operational table `ch_form_link` (+3 pin tests), template id `notice.form_due`, kind word `form`, one extra column `digest`, the link line in the long review, the c03/c10 drivers. No baseline or compat file touched.

## Fix round (security review, changes-requested)
- F1 DONE: `run_due` returns `DueStats()` when `forms.message.enabled` is off (read in the first readonly unit): nothing started, no `ch_notice` row. `platform.yaml` due-job doc says "and the switch is on". Test `test_with_the_message_switch_off_nothing_is_sent_or_recorded` (off: no text, no row; on again: the same job sends).
- F2 FINDING (not fixed; needs `send.py`, S7c): `{link}` of a `form_due` notice is `link_of` = `<base>/web/p/<project>/records/<FDS key>`. That page (`record.py`) looks the record up by record ID, not key: probed in a forms world, `/web/p/P123/records/P123-FDS-0001` is the 404 page for audience member, controller and admin alike; with the record id it is the generic record screen of the distribution (heading, type, dates; every reader of the project, not the person's forms page). No leak by the key form; the id form is a normal record page under the class filter. So the link in the text is dead. S7c: `link_of` (or a `form_due` branch) should give `<base>/web/forms/my?project=<project>`. Until then the owner may prefer the template without `{link}` (one row of `templates.py`); not changed here (G4b item).
- F4 DONE: `_wanted` is gone. `_audience` reads names only; `_owes` (eligible binding, then `my_forms`) runs per person inside the capped send loop, so a run that reaches the cap stops reading. Same sends and notice ids. `DueStats.left` is now the people not yet looked at when the cap hit (an upper bound; the old count was exact). Test `test_the_cap_stops_the_reading_of_the_audience` (one `my_forms` read for cap 1 with two people).
- F5 DONE (wording only): `form.expired` is the one line for a dead review and for a repeat `YES` of a form already sent (S5 `confirm.py` cannot tell them apart). Was "Throughline: that form is no longer waiting. Nothing was sent."; now "Throughline: that form is no longer waiting. Check the web before you send it again." (one SMS segment). Essential set stays six; `form.capped` stays unbuilt. Pin edits: `test_channels_stopwork_templates.py` (text no longer holds "Nothing was sent"), `test_channels_formfill_meter.py` (a repeat YES after the held `form.sent` gets a line without "nothing was sent" and with "Check the web"). `p2_siteforms_c06_confirm.py` matches "no longer waiting": unchanged.
- F3: note only.
- Mutants: F1 (switch check removed) killed; F5 (old wording back) killed (2 tests); F4 (read before the cap check) killed; (cap `break` to `continue`) equivalent (the cap check repeats, same `left`).
- Fix-round gates: `just check` red only at compat; `just gate` (formfill, formplan, notify content, forms, channel, web forms, walks, ddl, generate, demo script, settings, dev/tests) 1818 passed 6 skipped; `just gate-pg` (due notice, meter, review) 105 passed; `just pins` exit 0; demo sqlite `CLAUSES="3 5 9 10"` all PASS (c03 leg now turns the switch on and checks off sends nothing).
- Extra edits outside Allowed paths: `test_channels_stopwork_templates.py`, `schema/settings/platform.yaml` (doc line), as ordered.

## Blocked
Q1 (`form.capped`): a fill held by the budget gets no line, and a person whose `form.sent` was held after the command ran gets no line either; a repeat `YES` then answers S5's essential `form.expired` ("Nothing was sent") although the command ran (test `test_a_confirm_after_the_budget_is_spent_...`). Any fixed line is held by a spent budget unless it is essential; making `form.capped` essential is a seventh essential id, a prompt id would only help the day cap (prompts are already exempt). Options: (A) add `form.capped` as the seventh essential id, once per fill (flag in `state_json`) and once per sent form (`ch_form_link` is not the place; a `state_json` flag on the plan), bounded at one line per fill; (B) leave it: the person sees the form on the web. Not built until the owner decides. Needs `send.py` only if code and time are wanted in `notice.form_due`.

## Candidate learnings
- A demo leg that submits a form settles every distribution of its code in the period; name the leg to sort after the legs that depend on the form being due.
- Reading a page can write (a one-use link): do it in the unit of work that reads and claim with one conditional UPDATE.
