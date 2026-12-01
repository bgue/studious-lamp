# V3-FD: discard a returned form's working draft; the server says who the author is (D49)
Branch `p2/v3-fd` off `p2/ux1` @e5a2c244. Resume: green after review fixes F1-F4; review and merge are left.
Deviation: key is Ctrl+T (Esc leaves a clean form at once; Ctrl+X is Input's cut). It asks y/n first.
Ruling (orchestrator): MCP `get_form_submission` carries `is_author` but it is false for every reader, the author
too (an MCP tool reads as the lowest viewer, no account); kept.
- `DiscardFormDraft` takes a Returned form with a working draft: clears it, state and sent answers stay.
  A non-author is refused as a form that is not there (same text with or without a draft).
- `SubmissionDetail.is_author` and `has_working_draft` (author alone, only while one is kept), additive;
  `openapi.json` regenerated, `--compat` passes. TUI uses them, never `app.actor`; Ctrl+T only with a draft.
- F2 fixed by has_working_draft, F3 hint restored. Tests: `tests/confidentiality/test_forms_discard_returned.py` (16), client and MCP walk, runner file (6).
- Gate (split: one run of the whole set died of memory twice): forms 246, mcp 689, tui 2551, api 2067, conf 57;
  after fixes forms + runner + four confidentiality files incl. mcp walk: 346 passed. gate-pg on mcp walk and
  discard file: 39 passed. `just check`: clean.
- Mutation: sentinel killed; author check removed killed; is_author always true killed (3/3).
- APPROVALS: add the additive API fields `is_author`, `has_working_draft` next to D49 at merge.
