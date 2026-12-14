# Report — P2-MOD3-M3T4E (ticket T4e, plan id M4a)

Branch: `p2/mod3-t4e-attach-view-route`   Commit(s): see the commit on this branch (report and route in one commit)

## Deviations
Status blocked: the route and its wiring are in; the test file the ticket names is not. Report path is the ticket's allowed path `docs/reports/P2-MOD3/T4e.md` (the harness message named `M3T4E.md`; the ticket's Allowed paths decided it). No file outside Allowed paths was touched.

## Changed files
- `packages/tl-web/src/tl_web/attach_view.py` (create) — `POST /web/p/{project}/records/{record_id}/attach-view`: CSRF dependency, form read, project and record check (same `WebReadClient.get_record_by_id` and scope check as `actions._gate`, copied not imported), fragment/viewpoint/snapshot refusals (422), `AttachView` stamped and run with `run_command`, `View attached` with `HX-Refresh`.
- `packages/tl-web/src/tl_web/routers.py` — `"tl_web.attach_view"` after `"tl_web.create"`.
- `packages/tl-web/tests/test_web_imports.py` — the same line in the pinned list.
- `packages/tl-web/tests/walk.py` — one `NO_RECORD_TEXT` entry for the new POST route.

## Commands and output
```
$ just check
ruff check: All checks passed!
ruff format --check: 3362 files already formatted
pyright: 0 errors, 0 warnings, 0 informations
generate --check: generated files are up to date (1133 files)
licences ok
```
```
$ just gate packages/tl-web/tests/test_web_attach_view.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_create_walk.py
part 1: exit 4, no tests ran in 0.87s
gate: FAIL
```
Exit 4 is "file not found": `test_web_attach_view.py` does not exist (see Blocked).
```
$ uv run pytest -q packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_create_walk.py
73 passed in 231.13s (0:03:51)
```
Gate summary: `.gate/summary.txt` is not committed (ignored); the FAIL line above is its content.

## Tests added
none. The ticket's tests were not written (see Blocked).

## Learnings (proposed)
- `present.stamp` is not defined in `tl_web/present.py`; it is re-exported from `tl_tui.action_ui` (the ticket's "present.stamp" works, but the definition is elsewhere).
- The ticket's Context lists no fixtures for the world (records with an `xref`, five readers, a ledger counter). Every named test needs them, and `test_web_create_walk.py` (`rw`, `sessions`, `k`) is the only pattern for them.

## Open questions / Blocked
The named test file `packages/tl-web/tests/test_web_attach_view.py` needs a world: a readable record that carries an `xref`, a second record, the five readers (`boss`, `ctl`, `bob`, `amy`, `bot`) with a hidden record, a missing record and another-project record, a hidden and a missing model, and a ledger length. The ticket's Context lists `test_viewer_open.py` (`world`, `k`, `on`, a stored model) and `test_web_create_walk.py` (only as a pattern to copy in the Tests section), but not the `conftest.py` or the world fixtures they use (`rw`/`ReqWorld` for the walk, and how an `xref` is seeded on a record). Under the ticket's "read these, nothing else" and "may explore: none", I did not read them. Question for the supervisor: may the implementer read `packages/tl-web/tests/conftest.py` and the `rw`/`sessions` fixtures of `test_web_create_walk.py` (read only, no edits) to write the five-reader and xref tests, or should the Context list be extended? Until then the gate cannot pass.
