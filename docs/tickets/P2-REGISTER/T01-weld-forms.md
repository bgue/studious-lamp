# P2-REGISTER-T01 — three weld form templates and the weld visual checklist (plan unit T-fix, part a)

Status: ready (r1 2026-12-21; wave W0/W1, beside S1)
Tier: haiku
kind: ticket
review: lite
Labels: tests, fixtures
Depends on: —
Branch: `p2/register-t01-weld-forms`
Worktree: `/home/user/wt/register-t01`
Approver: none (fixtures, no schema)

## Goal
After this ticket `schema/fixtures/forms/templates/` holds `weld-fitup-record.yaml`, `weld-record.yaml` and `nde-report-record.yaml`, and `schema/fixtures/quality/checklists/weld-visual.yaml` exists, so the `cs-butt-weld` route of the piping pack (a later unit) can name them. The pack file, import maps and sample CSV/XLSX are NOT here: they wait for the `techreg` section shape (S2) and the import freeze.

## Brief references (pasted)
The route `cs-butt-weld` (design 3.5, abridged) names `weld-fitup-record` v1 (fit-up), `weld-record` v1 (weld: welder stamp, WPS, filler batch as answers), `nde-report-record` v1 (method, result, report), and the visual hold checklist `weld-visual` (party contractor-qc). The welder is a form answer in slice 1 (R11).
Template file shape (copy `schema/fixtures/forms/templates/concrete-pour-record.yaml`): header keys `title, format_version: 2, form_code (= file stem), bound_record_type: null, answer_class: null, intake: null, purpose: null, accepts_as: null, fields`. Every field has all twelve format 2 keys written out (`id text kind required unit min max choices fails_when section help visible_when`; a null is written `null`). Kinds allowed: `yes_no_na number text choice multi date photo`.
Checklist shape (copy `schema/fixtures/quality/checklists/pre-pour-hold.yaml`): `title`, `discipline: piping`, `questions` with exactly nine keys `id text kind required unit min max choices fails_when`; kinds `yes_no_na number text choice`; `fails_when` one of `null`, `"no"`, `"out_of_range"`.

Content (use these ids; wording yours, plain and short):
- `weld-fitup-record` (4 to 6 fields): `joint_fit` yes_no_na (fails_when "no"), `gap_mm` number mm min 0 max 6 (fails_when out_of_range), `fitup_photo` photo, plus up to three of your own (e.g. pipe heat marking visible).
- `weld-record` (4 to 6): `welder_stamp` text required, `wps` text required, `filler_batch` text required, `weld_date` date, `shop_or_field` choice (shop, field).
- `nde-report-record` (4 to 6): `method` choice (rt, ut, mt, pt), `result` choice (accept, reject), `report_ref` text required, `examiner` text.
- `weld-visual` (7 to 9 questions, include one number question in mm with min/max and one text remarks question; all four kinds not required).

## Interfaces (verbatim)
```python
# packages/tl-core/src/tl_core/forms/rules.py
def validate_questions(fields: list[dict[str, Any]], *, fmt: int = 1) -> list[str]  # [] = publishable
```

## Context (read these, nothing else)
`schema/fixtures/forms/templates/concrete-pour-record.yaml`; `schema/fixtures/quality/checklists/pre-pour-hold.yaml`; `packages/tl-core/tests/test_techreg_fixture_forms.py` (provided, do not edit); `packages/tl-schema/tests/test_quality_schema.py` lines 490 to 525 (the pinned checklist list); `docs/templates/haiku-report.md`.

## Allowed paths
`schema/fixtures/forms/templates/{weld-fitup-record,weld-record,nde-report-record}.yaml` (create); `schema/fixtures/quality/checklists/weld-visual.yaml` (create); `packages/tl-schema/tests/test_quality_schema.py` (the stem list in `test_the_checklist_fixtures_parse` only: add `"weld-visual"` in sorted place; consequential pin, list it in the report); `packages/tl-core/tests/test_forms_surveyjs.py` (`test_fixture_element_counts`: add the three template names with their counts, counts only; added by the orchestrator, see Decision); `packages/tl-core/tests/test_techreg_fixture_forms.py` (ruff format only, no assertion change; added by the orchestrator, see Decision); `docs/reports/P2-REGISTER/T01.md` (create).

## Acceptance
```
just check          # expected red ONLY at tl_schema.compat --check, if at all; record the message, do not run just compat-update
just gate packages/tl-core/tests/test_techreg_fixture_forms.py packages/tl-core/tests/test_forms_surveyjs.py packages/tl-core/tests/test_forms_jsonschema.py packages/tl-schema/tests/test_quality_schema.py packages/tl-schema/tests/test_forms_schema.py packages/tl-modules/forms/tests/test_template_commands.py
```
Expected: all pass (the provided test turns green; the existing fixture-wide tests still pass with four more files).

## Tests to add
None beyond the provided file (byte-identical, do not edit).

## Report requirements
Standard report; deviations first; list the pin edited and why.

## Escalation triggers
- L-P2-SITEFORMS-1: `grep -rn` `concrete-pour-record` and `pre-pour-hold` in `packages/tl-cli/tests` and `tests/tools`; if a test lists every template or checklist, add it to the gate and report it.
A fixture-wide test outside the Allowed paths fails on the new files. A field kind the format does not allow is needed.

## Blocked
(implementer writes here)

## Decision
2026-12-21 orchestrator: the surveyjs count pin is a consequence of adding templates (the ticket said four files; there are three templates and one checklist), so its three counts are in Allowed paths; the provided test failed `ruff format` and E501 at base, so it is formatted with no assertion change. Both edits are in commit 65d17b088.
