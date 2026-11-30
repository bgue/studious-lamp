# V3-FH · draft events stay with their author after submit (owner D45)
kind: piece · review: full + security · branch `p2/v3-fh` · worktree `/home/user/wt/v3p/fh` · base `p2/v3-fg-gate`
@c2276483. Process: `docs/build-spec/process-v3.md` section 2.

## Finding (V3-FG item 2)
The author-only draft rule (`confidentiality.py` ~209, `DRAFT_TYPE`) hides a submission's stream only while
`submitted_on` is null. After submit the stream falls to the class rule, so a reader who may read the submitted
form also reads its `Submission.DraftSaved` and `Submission.DraftDiscarded` events with the earlier draft answers in
clear. Proof (V3-FG probe): user:uma saves EARLY-A, re-saves EARLY-B, submits FINAL; user:rob (level 0) and agent:bot
got all six events through `queries.record_history` and `filter_events` + `redact_for_viewer` (the path behind
`GET /events`, `events.py:116`, and the SSE feed, `feed.py:132`).

## Ruling (owner D45, 2026-11-29: "only the author ever sees drafts")
A `Submission.DraftSaved` or `Submission.DraftDiscarded` event on a `forms.Submission` stream is read by the
submission's author alone, before and after submit, through every read that serves a person or an agent. The
`system` viewer still reads everything (jobs, rebuilds). To every other viewer those events look exactly as if
they were never recorded: no placeholder, no count, no "hidden" note; gaps in event sequence are the D41 limit
(ADR-0016 Known limits), say so in the report. `Submitted` and later events are unchanged.

## Build
1. In `confidentiality.py`, next to the draft rule: an event-level rule for the two draft event types (reuse the set
   `DRAFT_EVENT_TYPES` from `tl_core/webhooks/dispatch.py:91`: move it to `confidentiality.py` and import it back in
   dispatch, one definition). Apply it wherever events are read for a viewer: `filter_events`, the history read
   (`queries.record_history` and its route/CLI/MCP callers), the activity feed, SSE, `GET /events`, record activity
   tabs in the TUI and web, exports and reports, lake/mart syncs that serve people, search. Find them with a grep over
   event reads (`stream_events`, `events_for`, `record_history`, `filter_events`, `FROM events`, `ledger` reads);
   list every read you checked in the report, with "applies" or "system-only".
2. SQL and Python paths both: if a read filters in SQL, filter there, so counts, limits and pagination never reveal
   a hidden event (a page of 50 still holds 50 visible events).
3. Author identity: the submission's author as the draft rule already defines it; an agent acting for the author
   follows whatever the draft rule does today for agents (say which).

## Tests
`tests/confidentiality/test_forms_draft_history.py`: the probe story above, on both adapters where the suite does,
with five readers (author, level-0 person, higher-class person, agent, project hook/webhook-irrelevant reader as the
walk harness provides). Non-authors get the byte-equal result of a ledger where the draft events never happened
(build the comparison world without them). The author still sees all six. The existing five-reader walks stay green.

## Gate
`uv sync --frozen --all-packages`; ruff and pyright on changed files; `just gate tests/confidentiality
packages/tl-core/tests packages/tl-modules/forms/tests packages/tl-api/tests` plus the touched packages' tests;
`gate-pg` on tests/confidentiality; `TL_DEMO_BACKENDS=sqlite just demo P2-FORMS`. A whole-suite run may hold
`/tmp/claude-0/tl-heavy.lock`; use `.2.lock` and wait for it. Mutation: sentinel plus 3 targeted (drop the rule in
filter_events; in the history SQL; in the feed). Report `docs/reports/P2-FORMS/V3-FH.md`, at most 20 lines. Prefix
`V3-FH:`. This edits `confidentiality.py`: core interface, APPROVALS line by the orchestrator (D45).
