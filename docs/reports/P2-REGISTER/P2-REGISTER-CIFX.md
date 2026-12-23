# P2-REGISTER-CIFX: failures of the first hosted full run

Deviations: none in product code. Tests, test helpers and one testkit module only.

| item | cause | fix |
|---|---|---|
| 1 `test_auth_review` (2) | `SetItemClass` route action undecided for agents; the three S6a actions likewise | four actions added to `AGENT_MAY_NOT` |
| 2 `test_api_document_controller` | pin of the controller set; the four register actions are `controller` in design section 6 | added as set `techreg`; the documents twelve are unchanged |
| 3 `tl-cli` kit tests on Postgres (11) | a database server takes `--actor agent:x` only from that actor's session | `auth_support.sign_in_agent` (agent token in the session file); the conftest keeps that session |
| 4 `test_no_cross_dir_sys_path` | `tests/kit/test_s5_moves.py` loaded the scaffold module's test file by path | scaffold `CASE` moved to `tl_testkit.scaffold.case` |

`test_the_word_comes_before_any_lookup`: a live agent account derives words, so on Postgres "no word" is an
explicit grant of a test-only role with no words (the role-table patch the same file already uses). SQLite is
unchanged (no account). No assertion changed.

Note: `tl login` cannot make an agent session; the tests store an agent token in the session file.

The CI `check` job (schema compat) and the channel notes path test are green at this head without a change here.

## Runs
- `just check`: exit 0.
- `just gate-pg` (26 `tl-api` files that pin command, action or role sets and neighbours, `tests/auth`,
  `tl-core/tests/auth`, the seven `tl-cli` kit files; `-n 2`): `part 1: exit 0, 1597 passed in 1848.18s`.
- `just gate` (`tests/tools` without `test_demo_project*`, the sys.path test, `test_s5_moves`, scaffold conformance):
  `part 1: exit 0, 203 passed in 433.45s`.
- No memory cap (systemd-run unavailable). The full `tl-api` directory and tl-core headroom test were not run.

## Mutation check (Postgres, reverted)
- `refuse_agent` disabled: `test_an_agent_runs_no_write_verb[postgres-design]` fails.
- `agent_read` check in `kit_group` disabled: `test_an_agent_reads_only_a_register_that_says_so[postgres]` fails.
