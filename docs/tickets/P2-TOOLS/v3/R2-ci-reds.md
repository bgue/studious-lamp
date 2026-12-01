# P2-TOOLS-R2 · the remaining CI reds on p2/tools
kind: piece · review: full (+ security for access-word or settings-permission items) · branch `p2/tools-r2-reds` ·
base `p2/tools` (50494f11). Process: `docs/build-spec/process-v3.md` section 2.

## Failing on CI run 46592322527 (p2/tools @2b03a70a), list `/home/user/wt/tools/ci4-fails.txt`
- tl-cli `test_cli_tag_report` x6 [postgres], documents `test_rendition_commands` x1 [postgres]: `ForbiddenError:
  SetPsetValues/AttachFile needs the user access word` (the PG1 seeding class; PG1 fixed the others: same cause?).
- tl-cli `test_cli_config::test_set_at_each_layer` [postgres], `test_cli_controller_gates` [postgres],
  tests/services `test_proposal_access` [postgres]: likely SW1 (setting-layer rule) or actor seeding on Postgres.
- tl-web `test_web_actions` x3: 422 instead of 200/403 (red on the box too, sqlite).
- tl-api `test_module_hooks_api::test_the_route_set_is_the_old_set_plus_the_requisitions_command_routes`: route set
  changed (a merged unit added a route; check which and whether the pinned set or the route is wrong).
- tl-adapters `test_backend::test_sslmode_in_the_url_reaches_the_driver`: BackendUnavailableError on the runner.
- tests/query `test_query_plans` created_at-desc / updated_at-desc: USE TEMP B-TREE (CF1 is now merged: re-check).
Re-read the newest CI run on p2/tools first (`gh api "repos/bgue/studious-lamp/actions/runs?branch=p2/tools&per_page=3"`,
then `.../runs/<id>/jobs?per_page=100` and `.../jobs/<id>/logs`); take every red that is not the webhook catalog
parity test or a shard timeout (those are PG2).

## Rules
Root-cause each; never skip, xfail, loosen or regenerate a pin to pass unless the pin is shown wrong (say why).
Settings-permission or access-word changes get a security review. No schema change without stopping to ask.

## Gate
Targeted: each touched test file on sqlite and (`--adapters postgres`, `TL_PG_URL` as in dev/gate.sh) on postgres,
`just check`. Report `docs/reports/P2-TOOLS/R2.md` ≤20 lines: per failure, cause, fix sha. Prefix `P2-TOOLS-R2:`.
