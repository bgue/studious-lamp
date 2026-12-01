# P2-UX1-UR1 · reds after p2/tools merged into p2/ux1 (81509fe9)
kind: piece · review: full (+ security if a settings or people read changes who sees what) · branch `p2/ux1-ur1-reds` ·
base `p2/ux1` (81509fe9). Process: `docs/build-spec/process-v3.md` section 2. List: `/home/user/wt/ux1/ux1-fails.txt`.

## Failing (local full gate and CI run 46663547574 alike)
- tl-tui `test_log_migration::test_a_migrated_log_has_an_actions_bar_a_keys_row_and_a_status_line` x11 (:196): keys-row
  text differs (U5 rebinds / T3 / SW1?).
- tl-tui `test_commercial_text::test_the_panel_shows_the_figures_the_basis_the_origin_and_the_assessment` (:105): a
  `Status —` line expected, not rendered (U7a/U7b `stated()` empty-value rule vs the test?).
- tl-tui `test_remote_settings::test_the_screen_edits_and_undoes_through_the_server` (:105): the settings screen now
  writes the project layer (SW1 writable layers) where the test expects the user layer ("you").
- tl-web `test_web_reads_mirror` (:338): UnsupportedRead for `get_setting`, `project_people` (U1b people read and SW1
  writable read not mirrored for the web reader). tl-web `test_web_log_standard::test_offered_actions_follow_the_servers_order_and_the_tables_keys`.
- CI also: shard-31 (tl-api-6 mod-schemareg tests-webhooks) — read its log and classify. The `security` job is pypdf
  (handled on p2/tools by R3b; not yours).
Re-read the newest CI run on p2/ux1 first; take every red that is not on p2/tools too.

## Rules
Decide per failure whether the product or the test is wrong, from the owner rulings (D5 settings layers; U1b people
source; the TUI layout rules) and the unit reports; never regenerate snapshots or loosen to pass without saying why.

## Gate
Touched test files, `just check`. Report `docs/reports/P2-UX1/UR1.md` ≤15 lines. Prefix `P2-UX1-UR1:`.
