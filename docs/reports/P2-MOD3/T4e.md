# Report — P2-MOD3-T4e (plan id M4a): the web route for `attach-view`

Branch: `p2/mod3-t4e-attach-view-route`   Commit: see the last commit on this branch (tests and report)

## Deviations
- The predecessor's blocked report is replaced. After `git merge p2/mod3`, the orchestrator ruled that the world may be explored; I read `conftest.py`, `test_web_create_walk.py`, `test_web_create_fragment.py` and the `AttachView` handler. No new helper file: the model makers and `call` are copied into the test file, as `test_web_create_fragment.py` does.
- Only `packages/tl-web/tests/test_web_attach_view.py` is new this round; the route, `routers.py`, `test_web_imports.py` and `walk.py` are the predecessor's commit.
- The positive control for a cleared reader on the hidden record is the command's own 422 (`stricter than this record`), not a write: an external model on a record that is not internal is always refused by `AttachView`, and a restricted record is never internal. The control still shows `boss` and `ctl` pass the gate (not the 404 page, not byte-equal to it).
- `_readable` (the route's copy of the `actions._gate` check) is behaviourally redundant: `AttachView` refuses an unknown, hidden or other-scope record with one text that `WebRoute` shows as the same 404 page. Kept, as the ticket asks.

## Changed files
- `packages/tl-web/tests/test_web_attach_view.py` (create, 16 tests, 54 s): world is `req_world` plus a model class source; `uma` owns the open requisition, `bob` and `amy` do not read the restricted one, `boss` and `ctl` do, `bot` is the agent.
- `docs/reports/P2-MOD3/T4e.md`.
`actions._gate`'s check (`WebReadClient.get_record_by_id` and the scope test) is the one the route reuses (copied, not imported).

## Tests
Replaced xref and one Viewpoint, second record's xref untouched, body `record_id`, `actor`, `scope` ignored (event actor `user:uma`, scope project). 422 table: no place, blank place, bad view JSON, wrong view shape, bad snapshot id; nothing echoed, ledger unchanged. Four readers x (hidden, missing, other project): bob and amy answers are the 404 page, byte equal in status, headers (but `Date`, `Set-Cookie`) and body, ledger length equal, no marker of the hidden record; boss and ctl pass the gate. `bot` 401 on all three, one body, nothing written. Hidden and missing model (and a non-fragment): equal status, equal body once the fragment is swapped, nothing written; a cleared reader gets the other refusal, an open model writes. Repeated key writes once (header wins over field; field alone). CSRF-less and foreign-origin 403 `csrf_refused`, nothing written, same post with the token is 200. No session: refused (303, 401 or 403), nothing written. GET of the path is the 404 catch-all.

## Commands and output
```
$ just check
ruff check, ruff format --check, pyright 0 errors, generate --check, openapi --check and --compat, licences ok
$ just gate packages/tl-web/tests/test_viewer_open.py packages/tl-web/tests/test_web_attach_view.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_create_walk.py packages/tl-web/tests/test_web_imports.py
part 1: exit 0, 121 passed in 298.36s (0:04:58)
gate: no memory cap (systemd-run unavailable)
gate: PASS
```
Mutation (on `attach_view.py`, each restored): sentinel "record id read from the body" killed; "field wins over header" killed; "no snapshot check" killed; "no HX-Refresh" killed; "no `_readable` check" and "no scope test in it" survived (equivalent: the command makes the same refusal, shown as the same page); not a missing test.

## Learnings (proposed)
- A restricted record can never take an external model's place: `AttachView` refuses it, so a success test for a restricted record needs a stored model.
- `uv run just check` takes about 5 minutes here; the five-path gate about 5 more.

## Open questions / Blocked
none
