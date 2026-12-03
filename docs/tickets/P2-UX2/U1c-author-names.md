# P2-UX2-U1c · authors of readable records shown by name off-project; work-order not-found text
kind: piece · review: full + security · branch `p2/ux2-u1c` · base `p2/ux2`. APPROVALS line at merge (owner D6 Q7, D7).

## Today
Screens name people from `project_people` (members of the viewer's project plus the viewer). An author of a record
the viewer can read who is not on that project reads "someone" (P2-UX1 D7). Work-order screen not-found text: check
it against the plain-language and hidden=missing standard (`tl_tui/widgets/work_order_backlog.py`, other record
screens' not-found text).
## Build
1. A server read that, for record ids the viewer can read, answers the authors' `{actor, display_name}` and nothing
   else (no email, role, class, account id). Ids the viewer cannot read are answered exactly like ids that do not
   exist. Agents: as `project_people` (nothing). Batch per screen page, not per row.
2. Screens use it for author columns/fields; off-project authors of readable records show their name.
3. Work-order not-found: the same plain text as other record screens, byte-equal for hidden and missing, proven by
   the walk.
## Tests
Five readers: author names appear only for records they can read; a hidden record's id gives the same answer as a
missing id; no extra fields; the TUI walk shows names, not "someone", for off-project readable authors.
## Gate
`just check`; tl-core auth tests, touched api/mcp/tui files, `tests/confidentiality/test_*people*` or the walk files
the read touches (SQLite; the orchestrator runs Postgres). Mutation: sentinel + 2 (unreadable id answered; extra
field). Report `docs/reports/P2-UX2/U1c.md` ≤15 lines. Prefix `P2-UX2-U1c:`.
