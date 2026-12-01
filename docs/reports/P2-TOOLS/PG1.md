# P2-TOOLS-PG1 report: Postgres-only reds
Deviations: none outside tests/fixtures (one test helper in documents `src/.../testing.py`, one root `conftest.py` fixture). No product, access-word, auth or schema code changed. Security review: nothing to review in product code; the test fixtures only create `person`/`user` accounts so that actors hold the `user` word the way the rules already require.
Resume: branch `p2/tools-pg1-reds` is pushed; all targeted files green on sqlite+postgres; gate below.

One root cause: on a server an account-less `user:` actor holds nothing (ADR-0009 addendum item 3; the dev-ledger rule is SQLite-file only), while the test worlds act as `user:u`, `user:admin`, `user:dc`. The product is right; the worlds had no account.
| Failure | Cause | Fix |
|---|---|---|
| tl-core `test_module_roles_resolve` dev-ledger holder | test asserted the SQLite side on Postgres | asserts the Postgres side (no dev rule, source none) @9d1d3942 |
| documents `test_derivation_files`, and every documents test that uploads (about 290 on Postgres; the CI list: documents, cli_doc*, lake document_silver, `AttachFile`) | `DocumentsWorld.upload` acted as account-less `user:u` | `ensure_actor()` makes the account when the ledger is not SQLite; `people()` skips an existing name @9d1d3942, @474448dd |
| engineering `test_import_apply` x9, tag/registry/actions, schedule, `tests/services/test_module_guards`, `test_modules` | same, `SetPsetValues`/`AddLink` | root fixture `seed_actor` (no-op on SQLite) called from the module `db` fixtures @15319d10, @77ec2196 |
| legacy (lifecycle, confidentiality, rebuild, loaders), engineering `test_legacy_template`, correspondence (flow, mail, technical, evidence, dedupe, hardening, threads) | actors `user:admin`, `user:dc`, `user:other`, `user:u` | seeded per world; `test_loader` keeps a bare ledger (it counts events); three correspondence tests skip an existing `u` @fd4580b8 |
| forms `test_intake_cli` x6 "not signed in" | a server needs a session; the Cli helper only passed `--actor` | signs in as the actor on a `postgresql` target @15319d10 |
| tl-cli `test_cli_sim_agent_targets` | the simulator also makes accounts for its people (the SQLite branch counted them, the Postgres branch did not) | Postgres branch counts `3 + people`, all by `user:root` @15319d10 |
| tl-cli `test_intent_cli` x2 [postgres] (not in the spec) | the test sign-in (tl-cli conftest) writes the `dev` Account.Created event on the first command, so "no event appended" read 1 | count after a first command @77ec2196 |
| tl-cli `test_cli_domains` | passes on sqlite+postgres at base (22 passed); was the colour/env item | none |
| `tests/query/test_query_plans` created_at/updated_at desc | NOT Postgres: fails on SQLite 3.53.1 too (`USE TEMP B-TREE FOR LAST TERM OF ORDER BY` in a plan that carries the `_cf_*` confidentiality filter) | not fixed here: belongs to CF1 (flat filter); left red, not skipped |
tl-lake `test_xer` x21 [postgres] (AttachFile, schedule world): `ScheduleWorld.attach_xer` makes the actor's account on a server (27 passed) @5f84cea9.
Environment only, not touched: tl-web `/home/user` paths, tl-tui snapshots.
Mutants: none (no guard code written; the tests assert existing guards).
Gate: `just check` exit 0. `just gate-pg` (sqlite+postgres) on the 18 touched/failing files: 495 passed, PASS. Earlier full-dir gate-pg of engineering, legacy, schedule, correspondence: 28 failed -> fixed @fd4580b8, re-run on both adapters (515 passed). Whole documents dir on Postgres before the fix: 64 failed/224 errors, re-run on its failing files (all pass). The full-dir gate over all ten touched dirs was cut (box queue, hours); files not re-run whole: rest of schedule, forms, tl-cli.
Review round 1 @45db6e52: F1 helpers use `dev_ledger(conn)` (no dialect word; schedule test_review_fixes passes), F3 holder test renamed. F2: whole-dir `just gate-pg` over ten dirs (about 8 h on the shared box) was started and not completed; schedule/documents-file/auth re-run on both adapters, 141 passed.
