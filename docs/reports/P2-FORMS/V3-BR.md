# V3-BR: four red tl-api tests at the root

Deviations: none. Tests only; no schema change, confidentiality.py untouched.

## Settings list, 34 vs 53 (three tests)
- test_api_settings::test_the_list_has_every_platform_key_with_its_definition_and_state
- test_client_settings::test_list_and_get_return_the_models_the_routes_serve
- test_client_settings::test_an_agent_token_reads_but_every_write_is_refused
- Cause: the platform settings file grew to 53 keys over P2 (IP modules, forms). Commit b569ca8f
  (P2-IP-INT2) moved the pins in tl-mcp and tl-tui to 53; the three pins in tl-api stayed at 34.
- Wrong side: the tests (stale pin). The keys are legitimate platform keys the other packages' pins
  already count; the list is still asserted sorted.
- Fix: the three `34` pins are now `53`, as in tl-mcp and tl-tui.

## Activity walk, 16 selects vs 15
- test_activity_walk::test_a_call_issues_a_fixed_number_of_selects_however_many_rows_it_returns[sqlite]
- Cause: 4ea04913 (P2-FORMS-CR1) made `record_activity._visible` call
  `confidentiality.hidden_answer_templates`, one SELECT per own-class source, so a proposal for a form
  template of a class the viewer may not read stays out of the feed. The test's STATEMENTS stayed 15.
- Wrong side: the pin. The extra select is one fixed statement per call (not per row, link or
  proposal), and it closes a confidentiality leak; no N+1.
- Fix: STATEMENTS = 16, comment lists the new statement. The guard is unchanged in kind: the same
  test still asserts the count equals STATEMENTS after growing the data twice and with limit=200.

## Proof
- The four ids red before, green after. `just gate packages/tl-api` was OOM-killed twice (shared memory); tl-api then ran in 4 file chunks: 2053 passed. `just check` clean.
