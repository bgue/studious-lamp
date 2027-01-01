# T2: "Done on" on every step form

Status: ready | Tier: haiku | review: full | Labels: web, tests | Depends on: none | Branch: `p2/ready-t2`

## Goal
The web step record form shows "Done on (leave empty for now)" on every step that has a record form, not only on steps
that take photos. The server already reads the field for every step.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/templates/traveler.html`
- `packages/tl-web/src/tl_web/pages/steps.py`
- `packages/tl-web/tests/test_web_record_step.py`

## Steps
1. In the template move the `done_on` paragraph out of the `min_photos` and `evidence` blocks, keeping one per form and
   the same `d-{{ loop.index }}` id.
2. Correct the sentence in the docstring of `steps.py` that says it is offered on photo steps. No other code change.
3. The test `test_done_on_is_only_on_a_step_that_takes_photos` pins the old form: change it to require the field on both.

## Allowed paths
The three files above and `docs/reports/P2-READY/T2.md`.

## Tests to add
- `test_web_record_step.py`: a plain step recorded with `done_on` yesterday is dated yesterday; one older than the late
  window is refused with the page's existing text and writes nothing.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_record_step.py packages/tl-web/tests/test_web_traveler.py
```
Expected: `gate: PASS`, no drift.
