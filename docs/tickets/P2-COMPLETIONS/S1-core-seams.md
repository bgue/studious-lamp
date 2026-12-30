# S1 core seams for completions: module link source, tag as traveler subject, evidence author is a doer

kind: piece | review: full | Branch: `p2/register-comp-s1` | Depends on: nothing | Stop: 150 production lines
Gates: owner class (core link source in a schema enum, route confirm rule). Owner approval is pending; do not record it.
Plan: `README.md`, "Re-plan r1". Contract: ADR-0090 d2, d4, d6 and the proposed amendment lines.

## Goal
Three small seams completions stands on, each useful without it.

## 1. Link source `module`
- `schema/core/links.yaml` enum `LinkSource`: add `module` (description: a link a module keeps through its own commands).
- `packages/tl-core/src/tl_core/links/vocabulary.py`: the `LinkSource` literal. `just gen`.
- `packages/tl-core/src/tl_core/services/links.py`: add `module` to `SYSTEM_LINK_SOURCES`, so `AddLink` and `SuggestLink`
  refuse it unless the caller is `by_module=True` (existing `ReservedLinkSourceError` and its text).
- Same file, `_act` (shared by accept, decline, re-pin, verify, flag, retract; `_LINK_SQL` already selects `source`):
  when `link.source == "module"` and not `by_module`, raise the error type `_require_owner_allows` uses for a kept link,
  with exactly `this link is kept by its module; change it there`. Check it after the visibility check, so a hidden link
  still answers as a missing one.
- Look for any other door that changes or ends a link without `_act` (merge, void, bulk, rules, proposals). Report each
  one you find; change none.

## 2. `engineering.Tag` as a traveler subject
- New `packages/tl-modules/engineering/src/tl_mod_engineering/traveler_subject.py`: `TAG_SUBJECT`, a
  `tl_core.modules.TravelerSubject` with `record_type` `engineering.Tag`, `subtype_field="class_code"`,
  `reserved=("class_code", "area", "mnemonic", "psets.")`, no `iwps`, no `blockers`, `ordered=False`. `values` returns
  the set ones of class_code, area, mnemonic from `cur_engineering_tag` and the standard-layer `psets.<set>.<property>`,
  as `tl_mod_techreg/traveler_subject.py` `_standard_values` does (copy the few lines; no dependency on techreg).
- `module.py`: `traveler_subjects=("tl_mod_engineering.traveler_subject:TAG_SUBJECT",)`.
- The route module reads the tag as the actor before calling `values`; the function decides no visibility.
- `values` refuses a `Superseded` or `Deleted` tag, as techreg refuses an item that is not Active (review F1).
- `applies_to.subtype` of an `engineering.Tag` route is a tag class code (`ControlValve`); every other record type keeps the
  lower case code (`tl_schema/packages.py`; D9, review F2, F3).

## 3. The author of a check sheet is a doer of the step
- `packages/tl-modules/route/src/tl_mod_route/handlers/confirm.py` `check_step` (the assign module reuses it): for each
  fact of the open attempt that names a `submission_id` (`handlers/common.py` `Fact`):
  - on a confirm (`seen is not None`), if the submission is hidden from the current viewer
    (`confidentiality.is_hidden`), raise `ForbiddenError` with exactly
    `this step has evidence you may not read, so you cannot confirm or waive it` (new in `errors.py`);
  - if the `author` of that row in `cur_forms_submission` (`names.SUBMISSION_TABLE`) is the actor, raise
    `ForbiddenError(MSG_DOER)` (`the person who did a step may not confirm it`), for confirm and refuse alike.
  - The same author rule on a waiver: `handlers/acts.py` `check_waive` builds its own doer set; the author of a sheet named by a fact of
  any attempt it looks at is a doer there too (ADR-0090 d6: the doer set gains the author, for every traveler). One shared helper.
  A sheet of any such attempt that is hidden from the actor refuses the waiver with the same text (D10); a refusal stays free.
Never read the author of a submission the viewer filter hides.
- Quality issues get this rule too: their sign, refuse and waive acts and their offers go through these checks. An offer must not be
  made to the author. `docs/tickets/P2-QUAL/STATE.md` Q15 is answered by this (accepted with ADR-0090 on 2026-12-20): say so there and in
  `docs/modules/quality/README.md` ("who may confirm when") and `docs/runbooks/quality-issues.md`.
- Route hashes, traveler fixtures and events do not change. If an existing test confirms as the sheet's author, report it
  by name; do not edit what it asserts without saying so.

## Tests, on SQLite and Postgres (the module's `new_db` pattern)
- Links: `AddLink` and `SuggestLink` with `link_source="module"` refused; `by_module=True` writes it; each of the six
  generic acts refused on it with the exact text and no event; `by_module` retract works; a manual link is unchanged;
  adding the same ends again after a module retract works.
- Tag subject: the registry resolves it; a route with `applies_to {record_type: engineering.Tag, subtype: Pump}` makes a
  traveler for a pump and refuses a motor with `that route does not apply to the subtype of that record`; an input that
  shadows `class_code` or `psets.x.y` is refused; a second live traveler on the tag is refused.
- Doer: author records nothing, another records with the author's sheet, the author's confirm and refuse raise
  `MSG_DOER`; a third person confirms; a hidden (restricted answer class) sheet refuses a confirmer without the
  clearance with the exact text; the `assign` confirm path refuses the same way; the author's waiver is refused; on a quality issue the author is
  offered no sign, refuse or waive, and each is refused.
- One sentinel mutant and at most 4: drop the `_act` check, drop `module` from the set, drop the author check, drop the
  hidden check.

## Gate paths
`just check`; `just gate packages/tl-core/tests packages/tl-modules/route/tests packages/tl-modules/engineering/tests
packages/tl-modules/assign/tests packages/tl-modules/quality/tests`; `just gate-changed`; `just pins`; `just gate-pg`
on the test files you added or changed; `just demo P2-QUAL` and `just demo P2-RT1` on both databases (one after the other; a demo step
that signs its own sheet is changed to another person, and reported). `uv run python -m tl_api.openapi` if `--check` asks; the baseline is the owner's.

## Allowed paths
The files named above, `route/handlers/{acts,common}.py`, their generated output, the demo drivers of the two demos, `docs/reference/openapi.json`, tests under `packages/tl-core/tests`,
`packages/tl-modules/{engineering,route,assign,quality}/tests`, `integration/contract.py` (`RESERVED_LINK_SOURCES`),
`tl_schema/packages.py` and `packages/tl-schema/tests/test_route_format.py`, pin files a new enum value moves, the piece report
`docs/reports/P2-COMPLETIONS/S1.md`.
Do not touch the model or drawing viewers (tl-core viewer code, `packages/tl-modules/models`,
`docs/reference/viewer-contract`, the PDF pane, viewer pages of tl-web).

## Stop
Stop and report if the diff passes 150 production lines, if a route file beyond
`confirm.py`, `acts.py`, `common.py` and `errors.py` needs a change, or a file of the models module, or if a permission or confidentiality question comes up that this spec does not answer.
