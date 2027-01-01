# B-T05: submissions list and answers, read only

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T00, B-T01 (merged)
Branch `p2/register-web-b-t05` off `p2/register` | Worktree `/home/user/wt/web-b-t05` (`uv sync` first)

## Goal
`/web/p/{project}/submissions` lists sent forms and the reader's own drafts; the panel shows each question and answer.
No button and no Open link (accept and return are B2, not built).

## Interfaces
Model: `pages/correspondence.py`. Class on `WebLog["SubmissionRow"]`, `LOG_NAME = "Form submissions"`,
`HIDE_FORBIDDEN = True`, `register("submissions", ...)`. Keep `router` and the route path of the stub.
`present.py`: add `form_runner_text` to the `from tl_tui import (...)` list and to `__all__`.
- Rows: `page = self.client.list_form_submissions(self.project, limit=500)` (`.rows`, `.total`). Columns
  `SUBMISSION_COLUMNS`, drop `SUBMISSION_DROP`, cells `submission_cells(row, titles, self.labels)`.
  `titles` is `{t.id: t.title or ""}` of `client.list_form_templates(limit=500).rows`, read once; on
  `ForbiddenError` it is `{}`. Summary `submission_summary(counts_of(page.rows), page.total, len(page.rows))`.
- `row_key` = `row.id`; `row_record` = `(row.key or row.id, title)`; `row_open_key` returns `None`;
  `actions_for` returns `[]`. A draft has no key: override `_selected_context`, call `super()`, and for a keyless row set
  `context["crumb"] = present.breadcrumb_text(project, LOG_NAME, "(draft)", title or None, 1000)`. No id is printed.
- `panel_page`: `detail = client.get_form_submission(project, row.key or row.id)`. Fields:
  `client.get_form_template_version(t.key, detail.row.template_version or t.version)["fields"]`; when there is no template,
  or the read raises `ForbiddenError` or an error `tl_api.errors.body_for` maps, fields `()`.
  A record answer is stored as an id and `submission_page` ignores `detail.lookups`: before calling it, replace each
  answer whose `q` is in `detail.lookups` by `{**ans, "value": detail.lookups[q]}` (`dataclasses.replace(detail, answers=...)`).
  Return `submission_page(shown, template_row, fields, self.labels, technical=self.technical, panel=False)`
  (`panel=False`: the answers rows are `panel=False` and must show).

## Context (read these, nothing else)
- `src/tl_web/pages/correspondence.py`, `src/tl_web/log.py` (class `WebLog`)
- `packages/tl-tui/src/tl_tui/form_runner_text.py` lines 84 to 204
- `src/tl_web/reads.py` lines 620 to 690
- `tests/conftest.py` fixtures `forms_world_ro`; `tests/test_web_forms_confidentiality_walk.py` lines 1 to 80

## Allowed paths
- `packages/tl-web/src/tl_web/{pages/submissions.py,present.py}`, `packages/tl-web/tests/test_web_submissions.py`
  (create), `docs/reports/P2-WEB/B-T05.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_submissions.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py -q
```
## Tests to add
A sent form is listed and its panel has question texts and answers; another person's draft and a submission of a
`restricted` template are in no row or count for `bob`, and their panels equal the unknown key's 404; the author sees
their own draft with `(draft)` and no id in the panel or crumb; a record answer shows the key, or `not available`, never
the id; `<script>` in an answer is escaped; no `<button>` in `#log-panel` or `#log-actions`.

## Escalation triggers
- A read needs a method `WebReadClient` lacks (`UnsupportedRead`): stop and name it.
