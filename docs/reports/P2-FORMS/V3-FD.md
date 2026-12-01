# V3-FD: discard a returned form's working draft; the server says who the author is (D49)
Branch `p2/v3-fd` off `p2/ux1` @e5a2c244. Resume: all green and pushed; only review and merge are left.
Deviation: MCP `get_form_submission` carries `is_author` but it is false for every reader, the author too: an
MCP tool reads as the lowest viewer with no account (the draft rule), so it shows the sent answers and is
nobody's author. Not widened. Question: keep it so, or give MCP an author viewer (a confidentiality change)?
Deviation: key is Ctrl+T, not Esc then x: Esc leaves a clean form at once, and Ctrl+X is Input's cut key.
- `DiscardFormDraft` takes a Returned form with `draft_answers_json`: appends DraftDiscarded, no transition,
  state and sent answers stay. Non-author: `load_submission(own=True)` refuses as a form that is not there
  (same text for a returned form with or without a working draft). Returned with none: refused as today.
- `SubmissionDetail.is_author: bool = False` from `views._is_author`; hidden form still 404 before any field.
  `docs/reference/openapi.json` regenerated (additive; `--compat` passes).
- TUI: `_resumable` and the runner use `is_author`, never `app.actor`; Ctrl+T asks (y/n) then sends
  DiscardFormDraft; keymap row; hint on the key line for the author of a returned form only.
- Tests: `tests/confidentiality/test_forms_discard_returned.py` (15: only the author discards, strangers get
  the not-there text byte-equal, sent answers after discard, is_author per reader), API client + embedded
  (`test_client_forms.py`), MCP walk, `packages/tl-tui/tests/test_form_runner_discard.py` (5, fake whose
  `app.actor` lies in both directions).
- Gate (split because one `just gate` run on the whole set died of memory, exit 137, twice): forms 246,
  mcp 689+1 skip, tui 2551, api 447+456+1164 (3 chunks), confidentiality 57; all PASS. `gate-pg` on the three
  forms confidentiality files: 114 passed. `just check`: clean.
- Mutation: sentinel (discard never takes Returned) killed; author check removed (`own=False`) killed;
  `is_author` always true killed. 3 of 3.
- No schema or event change. APPROVALS: add the additive API field `is_author` next to D49 at merge.
