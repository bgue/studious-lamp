# P2-REQ1 A1: an edit keeps the fields it was not sent   kind: piece   review: full   tier: builder

Base `p2/register` with S5. Branch `p2/register-req1-a1`, worktree `/home/user/wt/register-req1-a1`. Older than REQ-1 (found by its wave review, F5; proved by the orchestrator). In every release so far.
Not touched: model and drawing viewers (`packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`). No baseline, pin manifest or permission snapshot refreshed.

## The fault
`POST /commands/UpdateDocument` with only a title sets description and originator to null: `tl_api/commands.py` builds the command from `body.model_dump()`, so every field counts as sent, and handlers that ask `model_fields_set` ("a field left out stays, null clears") clear the rest. `tl_api/client/base.py` `_command` (and `client/files.py`) sends every field too, so the command line and the terminal screens on a server do the same. `POST /commands/EditRequisition` always answers 422 for the same reason.

## Build
1. Server: only the top-level fields the body set (`body.model_fields_set`) go into the command. Nested models keep all their fields (a union may need a default such as `kind`). `actor`, `source` and the idempotency key as today.
2. Client: `_command` and the file commands send only the top-level fields the command has set (`model_fields_set`), always with `scope` and `source`. A command whose defaults matter gets the same default on the server: check that no command has a default that differs by place or time (a factory, a clock).
3. Sweep: every other place that stores or sends a command and builds it again. Look at least at proposals (submit, accept, edit before accept), MCP propose tools, offline drafts and relay sync, jobs, web forms and record actions, bulk actions, channel and SMS commands, `attach` and create units of work, simulation. Table in the report: place, keeps the set fields or not, fixed or why not.
   A stored form without the list of set fields: an old stored proposal reads as today; no event or table shape changes. If one is needed, stop and report.
4. Idempotency: the hash stays as it is (stored hashes must keep matching). Say in the report that a field left out and the same field null hash alike, and whether that can answer a wrong replay.
5. The first answer: `run_command` returns the events raw, only a replay goes through the viewer's redaction (`idempotency.replay_result`). Give the first answer the same treatment, so a command never shows the id of a record the caller may not read. The web and the client get it too. If a caller needs a raw id to go on, stop and report.
6. A test that walks the whole command table: for every command with a handler that reads `model_fields_set` (find them by source, fail when a new one is not listed), an HTTP call with one field changes one field.

## Tests (both databases)
Raw HTTP and `ApiClient`, for documents, correspondence, awp (cwa, cwp, wbs, package), materials (item, PO line, receipt), quality (issue, punch item, checklist), forms, requisition: one field sent, the others stay; null sent, it clears; nothing sent, the old refusal. Parity: the same command through the embedded services and through the API gives equal events. A proposal that edits one field, accepted. First answer equals the replayed answer for a caller with a hidden record in it.
Mutants (sentinel plus 5): server dump back to all; client dump back to all; nested models cut to set fields; proposals back; redaction of the first answer dropped.
## Gates
`just check`; `just gate packages/tl-api/tests`; `just gate packages/tl-cli/tests packages/tl-tui/tests`; `just gate packages/tl-web/tests packages/tl-mcp/tests tests/parity`; `just gate-pg` on the new tests and `packages/tl-api/tests/test_api_*.py`; `just pins`.
## Stop
A stored shape or the OpenAPI document changes; a command relies on a cleared field; more than about 15 places in the sweep need code.
Report `docs/reports/P2-REQ1/A1.md`, at most 70 lines.

# Round 2 (security review 2026-12-28; the reviewer's proofs are in the orchestrator's scratch, described here)
1. **F1.** `test_api_sent_fields.py` `_reads_fields_set`: a new indirect reader stays unseen (a helper `given(cmd: Command)`, `cmd: Any`, keyword-only `cmd`, `cmd: A | B`, `model_dump(exclude_unset=True)`).
   Fail on every function or class in the sources that reads `model_fields_set`, `__pydantic_fields_set__` or `exclude_unset` and gives no command name, unless it is on a short named list with a reason (today `sent_fields`, `_stored_command`, `tl_schema/compile.py`).
   Read keyword-only arguments and unions. One test feeds synthetic sources of all five shapes.
2. **F2.** `idempotency.shown_events(own=...)`: `own` overrides only "this stream is hidden from the caller". An event of the own stream that names a hidden record is redacted where the type has `PAYLOAD_REFS`, else dropped, as a replay does. Correct the docstring.
   Test: one scanned type (`route.Traveler` `Step.Added` or `techreg.Item` `Item.Superseded`) and `awp.IWP` `ScopeAdded`. The replay walks stay green unchanged. If a caller needs "events not empty" to go on, stop and report.
3. **F3.** `tl proposal show` prints a stored null as `<field>  (cleared)`; the terminal and web review pages the same (check them; change only what hides it). A reviewer sees every field an accept will change.
4. **F4.** The other routes that return a `CommandResult` or events straight from a handler: `routes/threads.py` dispatch, `routes/extypes.py` records, and `FileResult.events` of upload and attach. All pass `shown_events` with the caller's viewer. Search for more; a test lists the routes and fails on a new one.
5. **F5.** `docs/runbooks/api-retries.md`: one sentence, a field left out and the same field null count as the same body, so use a new key for a new request. No OpenAPI change.
6. Report: correct the line on `tl proposal show`; add that an old client on a new server, and a new client on an old server, still clear unsent fields until both are upgraded. Commits have a body that says why (rule 9); no history is rewritten.
Mutants (sentinel plus 3): helper reader unseen; `own` keeps the naming event; a null hidden from the reviewer.
Gates: `just check`; `just gate packages/tl-api/tests/test_api_sent_fields.py packages/tl-api/tests/test_run_command.py tests/confidentiality tests/services`; `just gate packages/tl-cli/tests packages/tl-tui/tests`; `just gate packages/tl-web/tests packages/tl-mcp/tests`; `just gate-pg packages/tl-api/tests/test_api_sent_fields.py`; `just pins`.
