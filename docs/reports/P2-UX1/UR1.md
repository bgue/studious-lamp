# P2-UX1-UR1: reds after p2/tools merged into p2/ux1
Deviations: none outside the spec. One product file touched (`tl_web/reads.py`, two mirrored reads) and the web README count.
| Red | Verdict | Cause | Fix |
|---|---|---|---|
| test_log_migration keys row x11 | test | U5 added `p panel` as the last keys-row cell; the test computed the row without it | test builds the row with `PANEL_CELL` |
| test_commercial_text panel | test | an Assessment section with no value collapses to heading + `No assessment yet.` (tui-layout, `group_items`), so no `Status —` row | test pins the collapsed note and no Status row |
| test_remote_settings edits_and_undoes | test | not the layer: the remote app deliberately has no own id until main.py asks the server (UF1 F2), so the history read `someone`, not `you` | test calls `set_signed_in` as main.py does |
| test_web_log_standard offered_actions | test | UF1 F3: a log key meeting a table key now raises `ValueError` instead of dropping the offer | test pins the raise and the unclashed offer |
| test_web_reads_mirror no_unsupported_read | product | `WebReadClient` lacked `get_setting`, `project_people` (labels read both) | two mirrors; MIRRORS 53 to 55, cases added |
| CI shard-31 tl-api-6 | not reproduced | part exit 124, no pytest summary, empty durations; mod-schemareg and tests-webhooks green; tl-api-6 is 832 passed in 12 min locally; not red on p2/tools | none; rerun, log artifact unreachable |
Security review: the web `get_setting` omits the route's `user` query (a page never reads another person's layer); `project_people` calls the route function with the caller's principal after the `people.read` guard, so the hidden-equals-missing answer is the route's own. The mirror test compares both with the JSON routes for an admin and a plain user.
Gate: touched test files 83 passed; `just check` green.
