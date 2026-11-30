# P2-TOOLS-PG1 · the Postgres-only failures the CI shards expose
kind: piece · review: full (+ security for access-word items) · branch `p2/tools-pg1-reds` · base `p2/tools`. Process:
`docs/build-spec/process-v3.md` section 2. Found by T2c (`docs/reports/P2-TOOLS/T2c.md` item 4) and CI run 46418019975.

## Failing on Postgres (pass on SQLite)
- tl-core `tests/auth/test_module_roles_resolve.py::test_the_dev_ledger_gives_an_account_less_user_actor_the_user_role_only[postgres]` (account_id None; the known agent_grant/seed item).
- documents `test_derivation_files` x2 [postgres], engineering `test_import_apply` x9 [postgres]: "AttachFile / SetPsetValues needs the user access word" (the known pg seed/grant bug).
- forms `test_intake_cli` x6 [postgres]: "not signed in".
- tl-cli `test_cli_sim_agent_targets` [postgres]: actor list order/content.
- tests/query `test_query_plans` created_at-desc / updated_at-desc: USE TEMP B-TREE FOR ORDER BY (an index plan regression; fails on SQLite 3.53 too — classify first).
- tl-cli `test_cli_domains` ("exists already" export): unclassified; re-check.
Re-read the latest CI run's failed list first (`gh api repos/bgue/studious-lamp/actions/runs?branch=p2/tools&per_page=1`)
and take every remaining Postgres-only failure.

## Rules
Root-cause each; never skip, xfail or loosen. Most look like one cause (account/actor or access-word seeding that
differs on Postgres: ordering without ORDER BY, transaction visibility, or a dialect difference). Access-word or
auth fixes get a security review. No schema change without stopping to ask.

## Gate
`just gate-pg <each touched test dir>` plus `just gate` on the same dirs (SQLite stays green), `just check`. Report
`docs/reports/P2-TOOLS/PG1.md` ≤20 lines: per failure, cause, fix sha. Prefix `P2-TOOLS-PG1:`.
