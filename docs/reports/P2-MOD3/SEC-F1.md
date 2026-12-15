# Report — P2-MOD3 SEC-F1 (a scope stricter than the record leaked its title)

Branch: `p2/mod3-sec-f1` (from `p2/mod3`)   Commit(s): the code commit, then this report.

## Deviations
1. Reverse read (`referrers`): done, not only the write guard. It adds ONE read (a batch of the rows' scope ids) and only when a returned row sits at a scope other than the one the reader named; with no such row the read counts are unchanged (27 shown / 20 hidden = missing stand).
2. Forward read too (orchestrator ruling 13): `locations_for` (the one function behind `GET .../records/{id}/locations` and the MCP tool) now leaves the scope out for a reader who cannot read the hit's scope. See Built.
3. `views.get_scopes` added (batch twin of `get_models`), outside the named files but inside the models package.

## Built
- `xref_guard.check_xref`: after the scope is found as the writer, `_class_of(uow, scope.id)` is compared with the record's class through `xref_allowed(storage, ...)`; a stricter scope is `MSG_XREF_STRICTER` (same fixed text as a stricter model, nothing echoed). One guard, so it covers `CreateFromFragment`, `AttachView` and a direct `SetPsetValues` of `xref`. A reader who cannot read the scope still meets the earlier `REFUSAL_TEXT` / `MSG_XREF_UNKNOWN` (hidden = missing), so only controller, admin and system reach the new refusal.
- `referrers`: rows also select `pset__xref__scope_id`; a row whose scope the reader cannot read (hidden, gone, other project) answers `location_text` = the cleaned model title only (the model the reader resolved), else the stored text as before. Byte-equality of hidden and missing is untouched (refusal happens before any row read).
- `docs/build-spec/DEFERRED.md`: one row under "P2-MOD3 follow-ups" for F2 (no process-wide limit on concurrent snapshot re-encode children; semaphore of 2 to 4, `image_refused` when full).

- `locations.locations_for`: for each model hit whose fragment names a scope, one batch `views.get_scopes` read as the reader (none when no hit names a scope). A hit whose scope the reader cannot read answers a fragment without `s` (`e`, revision kept) and the cleaned model title alone as label. `visible_page` still drops hidden hits first, so hidden = missing and the page, the cursor (none) and the answer shape do not move.

## Tests (new)
- `test_create_from_fragment.py`: create and AttachView, five readers each (user, controller, agent, admin, system): refused, nothing written, ledger/record/viewpoint counts unchanged, xref unchanged, same text as the model-stricter case, no scope title or id in the text; a restricted record may name the restricted scope of a stored internal model (and an internal one may not).
- `test_xref_guard.py`: six record types (scope stricter than record but model not: refused; model alone fine; record as strict as the scope fine); five-reader matrix of `check_xref` on a strict scope.
- `test_locations.py`: five readers; the scope's document is made restricted AFTER the xref was set (the guard passed): readers of it keep the stored text and fragment, user and agent get model title and no `s`, and no scope title or id anywhere in the answer; a hit with no scope costs no scope read; many hits, one read.
- `test_referrers.py`: five readers, a row whose scope the reader cannot read shows "Plant" only, controller/admin/system see the stored text, agent refused, naming the hidden scope is the plain refusal; a gone scope; one scope read for many rows and none when not needed.

## Pins that move
None. No route, tool, access word or openapi change; models tests, tl-web and `test_api_referrers.py` pass unchanged. Twin walk `_FULL` cannot move (no walked route or tool added, the walked reverse read has navigation off): not run.

## Commands
```
just check                      -> exit 0
just gate packages/tl-modules/models/tests test_viewer_records.py test_web_attach_view.py test_web_create_fragment.py test_web_create_fragment_rows.py test_api_referrers.py test_api_locations.py
  part 1: exit 0, 733 passed in 588s ; gate: PASS
just gate-pg test_create_from_fragment.py test_referrers.py test_xref_guard.py test_locations.py test_xref_locator.py
  part 1: exit 0, 479 passed in 1298s ; gate: PASS
just gate tests/confidentiality/test_twin_walk.py (detached, the route is walked)
  part 1: exit 0, 10 passed, 4 xfailed in 708s ; gate: PASS (pin unchanged)
```

## Mutation
Sentinel (guard ignores the scope class): killed. 3 of 3 killed after one added test: (1) reverse read returns the stored text always: killed; (2) readable set built from the asked ids instead of the found ones: killed; (3) the named-scope exemption dropped: SURVIVED (only one more read), added `test_the_scope_titles_are_checked_in_one_read_and_only_when_a_row_needs_it`, then killed. Forward read (3 more mutants, all killed): rule off; label kept; fragment kept.

## Open questions
none. (The viewer-open packet is not changed: it resolves the fragment as the reader, which already refuses a scope the reader cannot read.)
