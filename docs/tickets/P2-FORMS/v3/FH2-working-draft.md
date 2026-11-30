# V3-FH2 · a returned form's working draft stays with its author (owner D46, D47, D48)
kind: piece · review: full + security · branch `p2/v3-fh` (continue) · worktree `/home/user/wt/v3p/fh` · base: head of
`p2/v3-fh`. Process: `docs/build-spec/process-v3.md` section 2. Schema change: additive, APPROVALS line D46 already
committed by the orchestrator.

## Findings (V3-FH full + security review, 2026-11-29)
F1 HI: a Returned submission can be saved as a draft again (`handlers/submission.py:72`). The save writes the draft
answers into `cur_forms_submission.answers_json` (`projectors/submission.py:44,104`), the record stays Returned and
readable, so a non-author reads the unsent draft through `views.submission_detail` (GET /forms/submissions/{key},
MCP `get_form_submission`). Probe: `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/probe/probe_fh.py`
(user:rob, level 0, got "SECRET-DRAFT").
F2 MD: `SubmissionRow.draft_saves` (`views.py:48,178`) shows every reader how many drafts were saved.

## Rulings (owner, 2026-11-29: "I accept all of them" = A1 B1 C1)
D46 (A1): the author's working draft of a returned (or any submitted) form is kept apart from the sent answers.
Everyone but the author reads the last submitted answers until the author submits again; the author reads and resumes
the working draft. Additive only: one new nullable column on the submission projection (e.g. `draft_answers_json`,
plus `draft_class` if the answer class can change in a draft), filled by DraftSaved on a submitted stream, cleared by
Submitted (which copies it into `answers_json`) and by DraftDiscarded. A never-submitted draft is unchanged (it is
already hidden whole by the draft rule). No data migration: the projection is rebuilt from events by the normal
projector rebuild; say in the report whether the demo ledger has any returned-then-redrafted forms.
D47 (B1): `draft_saves` reads as `0` for every viewer but the author (what a form submitted with no drafts shows:
hidden looks like missing). `version` stays (the D41 gap limit).
D48 (C1): accepted as known limits, no code change: the lake's `Internal.Redacted` placeholder rows (seq + UTC day)
for hidden draft events, and `Record.Created` showing when the first draft was saved. Write both into ADR-0016
"Known limits" next to D41.

## Build
1. Schema: the new column(s) in `schema/modules/forms/submission.yaml` (description says author-only), `just gen`.
2. Projector: as D46. Views: every read of `answers_json` / `answer_class` for a viewer picks the working draft only
   for the author (`viewer.account == author`) and the sent answers otherwise; the author's resume/fill path (TUI form
   runner, web fill page, CLI, MCP) reads the working draft. Find every reader of the submission's answers
   (views, reports per module line-level data, search, exports, lake silver/marts, tl-web pages, tl-tui screens,
   tl-mcp tools, tl-cli); list each in the report with "sent answers", "author draft" or "system-only".
3. The lake/silver copy of the new column: system-only or excluded from person-facing marts; say which.
4. D47 in views (and anywhere else `draft_saves` is served).
5. ADR-0016 Known limits: D48 text.

## Tests
Extend `tests/confidentiality/test_forms_draft_history.py` (or a new file beside it): submit FINAL, return, save
draft SECRET-DRAFT; five non-author readers get FINAL and `draft_saves == 0` byte-equal to a form submitted once with
FINAL and never redrafted; the author gets SECRET-DRAFT on resume; resubmit makes it the sent answers for all;
discard restores FINAL for the author too. Both adapters where the suite runs them. The probe above becomes a test.

## Gate
`uv sync --frozen --all-packages`; `just gen` clean; ruff and pyright on changed files; `just gate tests/confidentiality
packages/tl-modules/forms/tests packages/tl-api/tests packages/tl-mcp/tests packages/tl-web/tests packages/tl-schema/tests`
plus touched packages' tests (a whole-suite run may hold one heavy slot; use the other and wait);
`gate-pg tests/confidentiality` (the pre-existing twin_walk stall, CR1 Q5, may be skipped by id: say so);
`TL_DEMO_BACKENDS=sqlite just demo P2-FORMS`; `just check`. Mutation: sentinel plus 2 targeted (author check in the
answers view; projector writing the draft into answers_json). Report: extend `docs/reports/P2-FORMS/V3-FH.md`
(at most 30 lines). Prefix `V3-FH:`. Commit after each green step and push `p2/v3-fh`.
