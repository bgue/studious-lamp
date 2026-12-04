# P2-UX2-U1c: authors of readable records shown by name

Deviations: edited `packages/tl-api/tests/test_module_hooks_api.py` (PEOPLE_ROUTES gains the new route) and
`packages/tl-tui/tests/fakes_admin.py` (FakeClient answers `author_names`, needed by the client protocol). No schema or event change.
- Author = actor of the record's first event: `events` stream_version 1 joined to `cur_core_record` (no created_by there). No better author field found.
- Core `tl_core/auth/author_names.py`: input record ids only, at most 200 (ValueError; API 422), answer an unkeyed sorted set of `{actor, display_name}`, no other field.
  Unreadable ids drop out via `hidden_among` before the events query, so hidden is byte-equal to missing.
- Follows `ui.people_source`: `admin` answers nothing for anyone; `members` and `authors` name authors. Agents: nothing (route 403 via `people.read`; core returns [] for non-user actors).
- Everyone named, active or disabled, person or agent/service, by display name; an actor with no account stays unnamed.
- API: `POST /people/authors` (body `{record_ids}`, extra forbidden); API client and embedded client `author_names`; no MCP tool.
- TUI screens now naming authors: forms log (list Author column and the panel) and the submission page, batched once per page via `labels_load.with_authors` (batches of 200, a failed read leaves "someone"). The forms log passed no labels before, so it printed "someone" for every author.
- tl-web: `reads.py` shows no author today, so untouched.
- Tests: `packages/tl-api/tests/test_people_walk.py` (extended: readers maria, rob, outsider, dora, ada, agent, no token; readable, off-project, hidden, missing, disabled, agent, admin and authors sources, cap) and `packages/tl-tui/tests/test_author_names.py`.
- Mutation: sentinel (admin-source guard off) killed; M1 unreadable id contributes: killed; M2 extra field on PersonView: killed; M3 cap off by one: killed.
- Merged origin/p2/ux2 (TW1 only, clean); PA1 not yet in it, so re-merge and regenerate docs/reference/openapi.json if PA1 lands first.
