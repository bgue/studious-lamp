# P2-COMPLETIONS-S7 — taking an item out of category A

Status: ready | kind: piece | review: full (security) | Branch: `p2/register-comp-s7`
Source: wave security review W4, F3. Owner question Q40: built as the stricter default, owner review PENDING.
Path Q = `packages/tl-modules/quality`. Stop at 30 added lines in `src`.

## Why
A category A item holds the mechanical completion certificate. Today the assignee of a punch item, or any holder of
`quality.issue.edit`, changes A to B and the hold is gone. Voiding or verifying the item, which also ends the hold, asks a controller word.

## What
- `Q` `handlers/punch.py` `handle_edit_punch_item`: a change of `category` from `A` to anything else asks
  `quality.punch.verify` (`_holds_verify`), also of the raiser and the assignee.
- `Q` `handlers/issue.py` `handle_edit_issue`: a change of `category` from `A` to anything else, null included, asks
  `quality.issue.void`, read as `_holds_verify` reads its word.
- Both: `ForbiddenError`, new text `MSG_CATEGORY_A` = `you may not take an item out of category A`. After the checks that the
  caller sees and may edit the item, before anything is written. Another field in the same command: all refused.
- To `A`, between other categories, and on items not in `A`: no change.
- Every other door to `category` (import, correction, merge, agent proposal, automation): list what you find; one that
  lowers it without these handlers is a stop and report.

## Tests
Both types: assignee or user refused and no event; controller allowed; B to A by a user allowed; A kept with another field
changed allowed. One completions test: a user cannot end the hold by an edit, a controller can. Existing tests that lower A as a user use a controller.

## Rules
Allowed: `Q/{src,tests}`, `packages/tl-modules/completions/tests/test_holds.py`, tests that lower A as a user,
`docs/modules/quality/README.md` (one sentence), `docs/reports/P2-COMPLETIONS/S7.md`, `just gen` and pin manifest output. No schema, event,
word or API signature change. No baseline or permission snapshot edit. Not the model or drawing viewers.

## Gate
`just check`; `just gate` on quality and completions; `just gate-pg` on quality; `just pins`; `just demo P2-QUAL` and `just demo P2-COMPLETIONS` on SQLite.
