# P2-FIELD-S7: the thread read model keeps `via`, and the message kind `system` exists

Status: ready (r4 2026-12-19; no stack: needs only S2a, merged; runs beside S3, S4, T06, T07a, T11)
kind: piece
tier: builder
review: full
Labels: core, schema (additive, optional)
Depends on: S2a (the optional `via` and `binding_id` fields of `Thread.MessagePosted`, merged).
Branch: `p2/field-s7-thread-via`
Worktree: `/home/user/wt/field-s7`
Approver: owner (APPROVALS id `P2-FIELD-S7`, gate G4, batched with S4): additive optional columns of the core thread table.

## Why this piece exists (r4 finding)
S2a put `via` and `binding_id` on the event payload only. Nothing projects them: `cur_thread_message` has neither column, `MessageRow` (`threads/messages.py`) and `ThreadMessageView` (`threads/contract.py`) have neither field. So demo clause 5 ("the web thread shows it"), T10 (the badge) and S5 (a message that carries `via` cannot be relayed, D16) cannot be built over the tree. Second gap: S4 and README demo 5 post the echo and result of a grammar act "as a system line", but `ThreadMessageKind` has only `message`, `dispatch`, `summary` and `reminder`, so there is no kind for it. Both were found when T10 failed checklist items 2, 5 and 6; they are schema-touching core changes, so they are one small piece.

## Goal
A message posted with `via` (`sms` or `chat`) and `binding_id` keeps both in the current-state row; `load_message` and `MessageRow` carry them; `ThreadMessageView` carries `via` only (a read never shows a binding id). A message without them reads as before. `ThreadMessageKind` gains the value `system` ("a line the channel wrote about a text act: the echo of a grammar act and its result; written by the server, never by a person's command"); `PostThreadMessage` and the web and API composers still refuse it (a person cannot post a `system` message); `post_message` (the internal function S4 calls) accepts it.

## Brief references (pasted; ADR-0037 d17; README D16)
The thread never holds an address. The marker of a message that cannot be relayed is: it carries `via`, or its kind is not `message` (D16). The binding id is for audit and the writer's own checks; no read view, API body or feed text shows it.

## Built facts (tree `6cb0707e1`; ls before use)
- `schema/core/threads.yaml`: class `ThreadMessage` (current state; its attributes become `cur_thread_message` through `just gen`), enum `ThreadVia`, event `MessagePosted` with the optional `via`, `binding_id` (S2a).
- `packages/tl-core/src/tl_core/threads/projector.py` `_INSERT_MESSAGE` (lines 39 to 44) and the insert at about line 156; `threads/messages.py` `MessageRow`, `load_message` (lines 114 to 147); `threads/queries.py` `_view_of` (line 65); `threads/contract.py` `ThreadMessageView` (line 371).
- Generated DDL: `packages/tl-schema/src/tl_schema/generated/ddl/{sqlite,postgres}/cur_thread_message.sql`. Compat gates: `tl_api.openapi --compat` (`just check`), the event-schema baseline (no event payload changes here).
- ADR-0034: no migration, no upcasting; change the shape once, regenerate.

## Design fixed by the supervisor
Two optional columns `via` and `binding_id` on `ThreadMessage` (null for every old and web message); projector writes them from the payload (`p.get`); `MessageRow` gains `via: str | None` and `binding_id: str | None` (defaults `None`, so S4 and S5 construct nothing new); `ThreadMessageView` gains `via: Literal["sms", "chat"] | None = None` and nothing else; `_view_of` fills it. A retracted message keeps `via` (it is not text). `system` is added to the enum, to the kind lists the thread contract and `ThreadPage.kinds` document, and to nothing that a client may send (the `kind` column of a command stays out of every command model; a test pins that no command model has a `kind` field that takes it). The REST and web JSON gain one optional key (additive); `docs/reference/openapi.json` is regenerated. Decision envelope: D? the name of the view field, default `via`.

## Context (at most 8)
`schema/core/threads.yaml` (the two classes); `threads/projector.py` (20 to 60, 130 to 175); `threads/messages.py` (110 to 150); `threads/queries.py` (40 to 95); `threads/contract.py` (365 to 385); `tests/threads` (ls).

## Allowed paths
`schema/core/threads.yaml`; generated outputs of `just gen`; `packages/tl-core/src/tl_core/threads/{projector,messages,queries,contract}.py` (the lines above only; in `messages.py` only `MessageRow` and `load_message`: S4 edits `post_message` in the same file); `docs/reference/openapi.json` (regenerated); tests under `tests/threads/` (new file `test_thread_via.py`); the pin tests that `just pins` names; `docs/reports/P2-FIELD/S7.md`. Not allowed: `confidentiality.py`, `SUBJECT_LINKS`, the hidden-SQL statement, any module, any route.

## Pins
`just gen` clean; `just pins` (openapi, any table-shape pin); `tests/threads`; `packages/tl-api/tests/test_threads_walk.py`; `tests/tools/test_no_sqlite_imports.py`; `dev/tests/test_gate_coverage.py`; `packages/tl-core/tests/test_hidden_sql_size.py` reported (headroom 347 bytes expected unchanged).

## Tests to add
A message posted with `via` `sms` and a binding id: the row, `load_message` and the page view show `via`; the view JSON holds no binding id (key scan); a web-posted message has `via` `None`; both dialects (parity) give one shape; a payload with `via` only or `binding_id` only is as the event schema allows (S2a rule), and the projector does not invent the other; a retracted message keeps `via`; the API thread read returns the optional key and an old client body still validates (compat test); a rebuild of the projections from the ledger gives the same rows; a `system` message posts through `post_message`, shows in the page with kind `system`, and cannot be posted by `PostThreadMessage` or edited by `EditThreadMessage`; `system` counts in `message_count` like the others.

## Mutation cap
Sentinel (the projector ignores `via`) plus at most 4: `PostThreadMessage` accepts kind `system`; the view shows `binding_id`; `via` not kept on a retracted message; `via` written for a message that has none.

## Gate
`just check`, then once `just gate tests/threads packages/tl-api/tests/test_threads_walk.py packages/tl-core/tests/test_hidden_sql_size.py tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` and `just gate-pg tests/threads`; `just pins`.

## Report / Escalation
As S2a. Blocked if: the new column needs a `SUBJECT_LINKS` row or any confidentiality change; the compat gate demands a baseline refresh (tranche release, as RT-1 S7); `just gen` changes an unrelated file; two failed gates.

## Blocked
(builder writes here)

## Decision
D26 (r4, STATE).
