# S9 a step done up to seven days ago can be recorded with your own fresh photo

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s9` off `p2/register` | Worktree `/home/user/wt/rt2a-s9`
Size about 100 production lines, stop at 160. Depends: S1, U5 (merged). Can run beside S4. Gate: owner class G4 (`WINDOWED`).
Contract: ADR-0070 d8; default 10 (accepted). Security row Sec-6.

## Goal
`RecordStep` takes a `done_at` up to `forms.late_accept_hours_with_photo` (168) hours old when it cites a photo the actor uploaded and
no record had claimed; otherwise 72 hours, as today. The web record form gets a "Done on" field (it posts no `done_at` today, so
without it no person could use the window).

## Interfaces as they are now
- `tl_core/files/photo_window.py`: `BASE_HOURS = 72`, `WINDOWED = frozenset({...three Raise commands})`,
  `late_window_hours(conn, command_name) -> int`.
- `tl_mod_route/handlers/step.py`: `_field_time(cmd: RecordStep) -> str` (uses `BASE_HOURS`, `MSG_TOO_LATE`); called in
  `handle_record_step` before `_checked_evidence`.
- `tl_core/files/uploads.py`: `_BY_BYTES` (account, project, sha256), `HELD_FOR` (24 h), `stamp(at)`; `account_id` holds the actor text.
- `tl_core/files/queries.py`: `get_file(uow, scope, file_id) -> FileInfo` (has `sha256`, `record_id`).
- `tl_core/files/photo_attach.evidence_hooks`: attaches the uploads in `before`, releases the held rows in `after`, so they still
  exist while the handler runs.
- `tl_web/pages/steps.py`: `_record(request, project, key, step_key, quantity, assignment, submission, uploads, idempotency_key)`.

## Rules
1. Add `"RecordStep"` to `WINDOWED`; fix the module docstring. The create hooks are unaffected (`RecordStep` never calls `check_window`).
2. New `uploads.holds_unclaimed(conn, *, actor: str, project: str, sha256: str, now: datetime) -> bool`: an upload row of this actor in
   this project with these bytes, received within `HELD_FOR`.
3. In `step.py`: hours = `late_window_hours(conn, "RecordStep")` if some id in `cmd.evidence.file_ids` is a file **of this traveler** (readable
   with `get_file`, unknown ids skipped here and refused later as today) whose sha256 `holds_unclaimed` for `cmd.actor`; else `BASE_HOURS`.
   `_field_time(cmd, hours)`. No new field on the command: a client cannot claim the longer window by saying so.
4. Web: `<input type="datetime-local" name="done_on">` labelled "Done on (leave empty for now)", only on a step that takes photos.
   The value is the site's wall clock. New function in `tl_api/routes/route.py` (not a route, like `assign.acts_of`):
   `site_instant(ctx, project: str, wall: str) -> datetime | None` (`sitetime.zone_of`; `None` when not a date and time). The page passes it
   as `done_at`; `None` for a non-empty value answers `status_fragment(request, "that is not a date and time", 422)`.

## Refusal texts
`MSG_TOO_LATE` and `MSG_FUTURE` unchanged. A hidden or missing traveler, file or upload answers exactly as before (one answer; the window
check must not give a different text for someone else's upload or a hidden file). `UploadMissing` unchanged.

## Events, states, schema
None. No new command, word or event: no list to join. `docs/reference/openapi.json` should not change (check).

## Tests (route `tests/test_record_window.py`, `tl-core/tests/test_photo_window.py`, `tl-web/tests/test_web_record_step.py`; both databases)
| Rule | Fails if |
|---|---|
| 100 h old, own upload: recorded; 200 h: too late | window not applied, or unbounded |
| 100 h old, no photo: too late | longer window without a photo |
| 100 h old, citing a file whose upload row is someone else's: too late | another's upload widens it |
| 100 h old, citing an old claimed file (no upload row): too late | claimed counts |
| 100 h old, own upload of the same bytes but a file of another record: refused | record check dropped |
| setting below 72 or past retention gives 72 | setting not read through `late_window_hours` |
| exact edge accepted, one second older refused | off by one |
| web: "Done on" read in the site's time zone (a zone east of UTC in the test) | UTC assumed |
| web: empty field posts no `done_at`; bad value gives the text | field handling |
| web: refused record leaves the upload held | release too early |

## Mutants (sentinel plus 5)
Upload of any account counts; claimed file counts; window applied with no photo; edge off by one; wall clock read as UTC.

## Gate
`just check`; `just gate packages/tl-modules/route/tests packages/tl-core/tests/test_photo_window.py`;
`TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_record_step.py packages/tl-web/tests/test_web_traveler.py packages/tl-web/tests/test_web_imports.py`;
`just pins`; `just gate-pg` on your test files; `just demo P2-RT1` on both databases.

## Allowed paths
`tl_core/files/{photo_window,uploads}.py`; `tl_mod_route/handlers/step.py`; `tl_api/routes/route.py`; `tl_web/pages/steps.py` and the
record form in `templates/traveler.html`; the three test files; `docs/build-spec/DEFERRED.md` (the "offline half" row only: the online
half now takes 168 h with a photo); `docs/reports/P2-RT2A/S9.md`. Not: viewers, `test_web_imports.py`, `handlers/confirm.py`.
