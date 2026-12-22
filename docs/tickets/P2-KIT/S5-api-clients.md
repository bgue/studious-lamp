# P2-KIT-S5 — the register routes and the client methods

kind: piece | labels: api, access | review: full | wave 2 (needs S3, S4) | branch `p2/kit-s5-api`

## Goal
Five fixed routes serve every register, and `ClientInterface` gains the five methods in `FANOUT.md` "Shared contracts", over
HTTP and in process, with the same answers. A new kit module adds nothing here.

## Routes (`tl_api/routes/registers.py`, all `GET`, tag `registers`)
| Path under `/projects/{project}/registers` | Answers |
|---|---|
| `` (the bare path) | the registers whose `view_word` the caller holds here: slug, label, lists, filters with choices, columns |
| `/{slug}` | `KitPage`; query `list`, repeated `filter=name:value`, `limit`, `offset` |
| `/{slug}/export` | attachment; `format` csv or jsonl, `list`, `filter` |
| `/{slug}/records/{key}` | `KitDetail` |
| `/{slug}/options/{command}/{field}` | a list of `RecordOption` (id, key, title); query `q` |

## Context
`tl_api/routes/scaffold.py` (the pattern to follow: `guard`, `require_word`, `current_viewer`), `tl_core/kit/{reads,registry}.py`,
`tl_api/app.py`, `tl_api/errors.py`, `tl_api/client/{__init__,base,scaffold}.py`, `tl_tui/client.py:1129-1170`,
`tl_tui/embedded.py:1440-1460, 2005-2090`, `tl_testkit/tui/fakes_scaffold.py`, `tests/api/test_client_scaffold.py`.

## State of the tree
Scaffold's `spec()` already carries `kit=KIT`, so its register is live; its commands still run the old handlers until S8, which
is built at the same time. Rely on names, words and answers, never on which handler ran.

## Allowed paths
`packages/tl-api/src/tl_api/routes/registers.py` (create), `app.py` (mount), `errors.py` (four rows: `record_scope` 422,
`record_rule` 422, `record_state` 409, `record_stale_version` 409 for the `Kit*Error` classes, base `record_error` 422),
`client/registers.py` (create), `client/__init__.py`; `packages/tl-testkit/src/tl_testkit/api/walk.py` (`candidates`: `slug`,
`command`, `field`) and `packages/tl-api/tests/test_confidentiality_walk.py`; `packages/tl-api/tests/test_module_hooks_api.py` (its
route set: yours, no other piece edits it); `packages/tl-tui/src/tl_tui/{client,embedded}.py` (the five methods),
`packages/tl-testkit/src/tl_testkit/tui/fakes_registers.py` (create) and the fake's one registration line; tests: `packages/tl-api/tests/test_api_registers*.py`,
`tests/api/test_client_registers.py`; route-order and error-table pins that list routes; `docs/reports/P2-KIT/S5.md`.

## Rules
1. Order on every route: authentication and agent rules (`guard("document.read")`), slug lookup, `require_word(view_word)`, then
   the read. An unknown slug and a slug whose word the caller lacks: 404 `register_not_found` for unknown, 403 for the word; a
   project the caller cannot see answers as today's scaffold route does.
2. `options` needs the *command's* word, not the register's view word, and only for a field of kind `record`; otherwise 404.
   Its `types` come from `offers.readable_types` for the caller; none left is an empty list, not a refusal.
3. An agent principal is refused unless `agent_read` is true, whatever else it holds.
4. A `ValueError` of a read is 422 with its fixed text. `today` is the server's date.
5. `kit_command` in process goes through the same gates as `_module_command` (own actor, command gate, handler, own-writes
   note); over HTTP it is `POST /commands/<Name>`. The command holds record ids: a screen sends the `id` of the option
   a person picked, and the handler reads it again as that person.
6. Do not refresh `openapi.json`. Show in the report that the diff against it is only these paths and their schemas.

## Tests
The five routes for scaffold, against the four old scaffold routes where they overlap; unknown slug, filter, list, column;
no word; no session; an agent with and without `agent_read` (a test module through `use_modules`); hidden equals missing by
comparing bodies and status of a hidden and an invented key; CSV headers; HTTP client and embedded client give equal values. The confidentiality walk covers the five routes: slug `scaffolds`, hidden
seeded rows, all its readers. A person with the command's word and no requisitions `read` gets no option.
`fakes_registers` serves the scaffolds that `seed_scaffolds` seeds, so the old screen tests keep their data (S9).
Mutants: the word check; the agent check; the options word; `current_viewer` replaced by a cleared one.

## Gate
`just check` (openapi red is owner-held); `just gate packages/tl-api/tests tests/api tests/kit`; `just gate packages/tl-tui/tests`;
`just pins`.
