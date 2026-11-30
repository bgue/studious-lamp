# V3-FD · discard a returned form's working draft; the server says who the author is (owner D49)
kind: piece · review: full + security · branch `p2/v3-fd` · base `p2/ux1` (it carries forms D45-D49 and the U4 runner).
Process: `docs/build-spec/process-v3.md` section 2.

## Decisions
D49 (owner, 2026-11-30, "All defaults"): the author may discard the working draft of a returned form; the form goes back
to its sent answers for the author too. U4 follow-up review F1: the form runner decides author vs not by comparing
`app.actor` with `row.author` (`packages/tl-tui/src/tl_tui/widgets/forms_log.py:193-199`); the server must give that
answer (on a remote launch with a bare token `app.actor` is display-only, `main.py:82-83`).

## Build
1. `DiscardFormDraft` (`tl_mod_forms/commands.py:197`, handler `handlers/submission.py:278`, today `_require_state(...,
   DRAFT)`) also accepts a Returned submission that has a working draft (`draft_answers_json`): it clears the working
   draft (the existing DraftDiscarded projector path does), never the sent answers, and refuses a non-author with the
   same text as an absent draft. A Returned form with no working draft refuses as today.
2. `SubmissionDetail` (`tl_mod_forms/views.py:102`) gains an additive `is_author: bool` computed by the server
   (`views._is_author`), on the API route, the embedded client and MCP; OpenAPI regenerated (additive, compat check).
   For a hidden submission nothing changes (404 before any field).
3. The TUI runner uses `is_author` instead of comparing actors, and offers a discard key on a returned form's working
   draft (Esc then `x` or a named key; keymap row) that sends DiscardFormDraft and asks first.
4. A schema or event change is not expected; stop and ask if one appears.

## Tests
Five readers: only the author can discard; the others get the absent-draft refusal byte-equal to a missing draft;
after discard the author reads the sent answers; `is_author` true only for the author on every client; the runner never
offers resume or discard to a non-author (driven by `is_author`, a fake that lies about `app.actor` proves it).

## Gate
`just gate packages/tl-modules/forms/tests packages/tl-api/tests packages/tl-mcp/tests packages/tl-tui/tests
tests/confidentiality/test_forms_working_draft.py tests/confidentiality/test_forms_draft_history.py`, `gate-pg` on the
forms confidentiality files, `just check`. Mutation: sentinel plus 2 (author check in discard; is_author always true).
Report `docs/reports/P2-FORMS/V3-FD.md` ≤15 lines. Prefix `V3-FD:`. APPROVALS line: D49 is the owner's line; add the
additive API field to it at merge.
