# P2-UX2-U1c · authors of readable records shown by name off-project (owner D6 Q7, D7, D8)
kind: piece · review: full + security · branch `p2/ux2-u1c` · base `p2/ux2`. APPROVALS line at merge. Plan check
2026-12-03 F15-F18 applied. Work-order not-found text moved to ticket WO1.

## Rule
- Author of a record = the actor of the record's first event (`cur_core_record` has no created_by). Name the one query
  in the report; if a module keeps a better author field, STOP and ask.
- Follows `ui.people_source` (`project_people.py`, `labels_load.py:29`): nothing extra under `admin`; authors are
  named under `members` (default) and `authors`.
- Everyone is named (owner D8): people active or disabled, agents and services, by their display name.
## Build
1. One server read: input = record ids only (never actor ids), at most 200 per call; answer = an unkeyed set of
   `{actor, display_name}` for the authors of the ids the viewer can read; ids the viewer cannot read contribute
   nothing, so hidden is byte-equal to missing. No other field. Agents asking: nothing (as `project_people`). API and
   embedded client; no MCP tool.
2. TUI screens that print "someone" for an author use it, batched per page. List the screens in the report; tl-web
   only where `tl_web/reads.py` already shows an author.
## Tests
Five readers × records on their project, off-project readable, hidden, missing: names only for readable records;
hidden and missing ids give byte-equal answers; no extra fields; `admin` source answers nothing extra; agent and
disabled-account authors named. `packages/tl-api/tests/test_people_walk.py` (extend) and named tui tests.
## Gate
`just check`; named files only. Mutation: sentinel + 2 (unreadable id contributes; extra field). Report
`docs/reports/P2-UX2/U1c.md` ≤15 lines. Prefix `P2-UX2-U1c:`.
