# P2-SITEFORMS-S15: a pack release that changes a form is not adopted by itself (Q24)

kind: piece | tier: builder | review: full | depends: S13 (merged) | branch: p2/sf-s15 from p2/sf-r8-plan | status: staged

## Why
`tl_schema/classify.py` compares `permits.kinds` (S13) but not `PackageDoc.forms`. A new pack version that
drops a precaution question from a kind's issue form classifies as no change and auto-adopts.

## Build
One call, one constant, in `classify.py`; nothing else in the product.
- `_FORM_FREE: frozenset[str] = frozenset({"version", "title"})` beside `_PERMIT_KIND_FREE`, with a comment.
- In `classify_packages`, directly after the `permits.kinds` call (not after `_conformance`, where
  `p2/register` adds its own): `_keyed_section("forms", "form", {f.form_code: f for f in old.forms},
  {f.form_code: f for f in new.forms}, _FORM_FREE, sink)`.
- `version` is free because the loader (`forms/handlers/template.py` `_package_problems`) requires every
  form of a republished package to carry a higher version: a binding version would block every release.
- Every entry of `forms` counts, named by a kind or not (Q27).

| Change in `forms` | code | class | auto-adopted |
|---|---|---|---|
| form code added | `form_added` | additive | yes |
| form code removed | `form_removed` | deprecation | no |
| `fields`, `format_version`, `channels`, `answer_class`, `numbering_code`, `bound_record_type` | `form_<name>_changed` | constraining | no |
| `version`, `title` | `form_<name>_changed` | additive | yes |
| questions reordered only | none | | yes |

Per stage (`request`, `issue`, `sign_on`, `hand_back`): a kind pointed at another code, or a stage added or
dropped, is already `permit_kind_forms_changed` (constraining). Changed questions under the same code are now
`form_fields_changed` on `forms.<code>`, once, however many kinds and stages share the form.

## Permits already open under the old version (state in the report; prove with a test)
A permit pins `(kind_package, kind_version, permit_kind)` at request. Request, issue, sign-on and hand-back
forms are read from that pinned version (`kinds.stage_form`), so an open permit keeps the old questions whether
or not the project adopts. Only permits requested after the pin moves get the new ones. Nothing stored changes.
A request page or message plan opened before the pin moved is refused (`the form does not match this kind`),
as today. Forms named by no kind are company templates: the publish supersedes them for every project at once,
whatever the class (existing behaviour, not changed here).

## Tests
`packages/tl-schema/tests/test_classify_package_forms.py` (new), on `co.throughline.permits@1.0.0` against a
copy at `2.0.0` with every form at `version: 2`; assert `(path, code, class)` and `auto_adoptable`:
- versions only: 14 x `form_version_changed` additive; adoptable.
- first question of `ptw-hot-work-checks` removed: `("forms.ptw-hot-work-checks","form_fields_changed",
  "constraining")`; not adoptable. Its text reworded: the same. A question added: the same.
- questions of that form reversed: no `fields` change.
- `ptw-sign-on` loses a question: one change, on `forms.ptw-sign-on`.
- a form added: `form_added` additive; adoptable. A form removed: `form_removed` deprecation; not.
- `channels` gains or loses `message`; `answer_class` set; `numbering_code` set: constraining.
- `title` changed: additive; adoptable.
- `set(FormDef.model_fields)` is exactly the eight names above (a new field is binding until listed free).
`packages/tl-modules/schemareg/tests/test_permit_forms_release.py` (new; setup as `test_permit_kinds_publish.py`,
both databases): 1.0.0 adopted; a hot-work permit P1 requested; 1.1.0 (one precaution fewer) published with
`auto_adopt=True` -> project still on 1.0.0; adopt without the impact digest -> `ImpactReviewRequiredError`;
with it -> on 1.1.0; P1 still offers and issues with the old precaution list; a new permit P2 gets the new one.

Existing tests may break only where they publish a second version of a forms package and expect it to adopt:
pass the impact digest and report each.

## Mutants (sentinel plus 3)
(1) `fields` added to `_FORM_FREE`; (2) `version` removed from it; (3) the call removed.

## Gates and docs
`just check`; `just gate packages/tl-schema/tests packages/tl-modules/schemareg/tests
packages/tl-modules/forms/tests/test_package_forms.py packages/tl-modules/permits/tests/test_kinds.py dev/tests`;
`just gate-pg packages/tl-modules/schemareg/tests`; `just pins`.
Docs: two lines in `docs/runbooks/schema-package-change.md` (forms are compared; open permits keep their pin);
the module docstring of `classify.py`; report `docs/reports/P2-SITEFORMS/S15.md`.

## Allowed paths
`packages/tl-schema/src/tl_schema/classify.py`, the two new test files, existing tests as said above,
`docs/runbooks/schema-package-change.md`, the report.
Other branches: `p2/register` and `p2/register-s5-class` change `classify.py` and `test_classify.py`. After the
commit `git merge-tree --write-tree HEAD p2/register` must name no conflict; do not edit `test_classify.py`.

## What a person on site sees
Before: A new pack that drops a fire-watch question reaches the project by itself.
After: The project stays on the old list until an administrator adopts the new one. Open permits keep the old list.
