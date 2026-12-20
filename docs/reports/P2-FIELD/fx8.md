# P2-FIELD fx8: three tl-tui settings tests after the channel keys

Deviations: (1) `just gate` was not run (queued over 10 minutes); the plain `-n 4` run is below. (2) The
coordinator added `tests/settings/test_phase2_keys.py` to this piece (see the last section). Only tests and two
committed snapshots changed; no product screen, no schema, no `platform.yaml`.

## Cause
The settings screen lists the real registry sorted by key (`FakeClient.list_settings` and the
server both read `definitions()`). P2-FIELD added 21 `channel.*` keys. They sort before `feed.*`,
so in the 120x40 window the first rows are now `ai`, `api`, `awp` and `channel`:
- `test_remote_settings.py::test_the_remote_list_shows_the_raw_layer_kind_only_in_technical_mode`
  looked for `project ●` on the row of `feed.reactions.enabled`, now below the visible rows.
- `test_the_settings_list_snapshot` no longer showed the seeded `feed.*` rows (the marks and the lock).
- Both snapshots changed because the Value column is as wide as the widest value of the first full
  list (30 to 38 columns), so even the filtered form snapshot moved.

## Fix (test side, no screen edit)
- Remote test: type the key into `#settings-filter` before the assertions, so the test looks at the
  one key it means.
- List snapshot: filter on `feed.` in `run_before`, so the snapshot shows the seeded keys whatever
  modules add keys later.
- Regenerated the two snapshots with `--snapshot-update` on `test_snapshots_settings.py` only
  (the tracked `snapshot_report.html` restored with `git checkout`).

## Snapshot review
- List: title, filter `feed.`, header with the wider Value column, two rows
  (`feed.reactions.enabled` Project ●, `feed.signal_tags` Company ● locked), panel for the first,
  keys row. No number or secret; layout as before.
- Form: same filtered row and modal as before; only the Value column is wider.

## Results
- The three tests pass.
- `just check`: lint, types and drift steps pass (the note "baseline stale" is the existing
  additive-compat message, not a failure).
- `just gate packages/tl-tui/tests` queued behind another full gate for over 10 minutes, so I ran
  `uv run pytest packages/tl-tui/tests -q -p no:cacheprovider -n 4` instead: 2724 passed, 2 failed,
  40 snapshots passed (16 minutes, the machine was loaded by other gates).
- The 2 failures, `test_live_remote_app.py::test_remote_the_banner_shows_during_an_outage_and_the_feed_resumes`
  and `test_plain_walk.py::test_admin_ctrl_d_walk_shows_technical_text_then_hides_it`, are not settings
  tests and pass when run alone (343 s for the pair under the same load). Read as load timeouts; unproven.

## Added: tests/settings/test_phase2_keys.py (settings key count)
- The pin (`tests/pins/manifest.json`, `settings_keys`) was already 89 with the channel keys; the test's own sum
  of per-increment terms was 68 (21 short). Added `P2_FIELD` (the 21 `channel.*` keys, P2-FIELD S2a) beside
  `P2_MOD2` and added `len(P2_FIELD)` to both sums and to the subset assertion, as for each earlier phase. No `>=`.
- The test name said 54 keys (already stale at 68); renamed to
  `..._defines_the_keys_of_every_phase_2_increment_up_to_p2_field`. No other reference to the old name.
- No other test in `tests/settings` counts keys; the API, CLI and MCP tests read the same pin.
- `uv run pytest tests/settings -q -p no:cacheprovider -n 4`: 208 passed. `just check`: exit 0.
