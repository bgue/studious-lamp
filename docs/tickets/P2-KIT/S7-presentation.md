# P2-KIT-S7 — how a register looks, as pure functions

kind: piece | labels: tui | review: full | wave 2 (needs S4; may start as soon as it is merged) | branch `p2/kit-s7-presentation`

## Goal
`tl_tui/kit_ui.py` filled: columns, cells, summary, record page, and the action and create rows of any register, in the
layout and words of the existing logs. The terminal (S9) and the web (S10) both render from it.

## Context
Skill `tui-layout`; `packages/tl-tui/README.md` "Log screens" and "Plain and technical display"; `tl_tui/kit_ui.py`,
`tl_tui/scaffold_text.py` (the oracle for scaffold), `tl_tui/{layout,display,awp_text}.py`, `tl_tui/action_ui.py`,
`tl_tui/create_ui.py`, `tl_web/present.py`, `tl_core/kit/answers.py`.

## State of the tree
Scaffold's `spec()` already carries `kit=KIT`, so its register is live; its commands still run the old handlers until S8, which
is built at the same time. Rely on names, words and answers, never on which handler ran.

## Allowed paths
`packages/tl-tui/src/tl_tui/kit_ui.py`, `packages/tl-web/src/tl_web/present.py` (re-exports only),
`packages/tl-tui/tests/test_kit_ui*.py`, `docs/reports/P2-KIT/S7.md`.

## Rules
0. `RecordIR.sections` (added on `p2/kit` after the first review) gives the page its sections, in order; a section with no value left
   is dropped, and a record with no sections has one.
1. For scaffold: `columns`, `drop_order`, `cells`, `summary` equal `scaffold_text` for the same rows. `page` has the same
   sections and order; list in the report each line that differs and why.
2. An empty value on a page is left out, in a cell is the standard empty text. Dates, actors, enums and states go through the
   existing helpers. A record id is never shown; `technical` mode shows what the other pages show in it.
3. Form fields: `line`, `text`, `choice`, `int` and `decimal` as `number`, `date`, `record` as today's `FormField` kinds;
   `datetime` is a line whose label says `YYYY-MM-DDTHH:MM+HH:MM`; `bool` is a yes and no choice. `json` inputs have no form:
   the command gets no row, and `action_rows` leaves it out.
4. `build` goes through `parse_answers` and the generated model; an `AnswerError` reaches the person as its text. An act sends
   the record's id in `target` and the version it was shown at. Find the model with the module's command table, by name.
5. Keys: `RESERVED_KEYS` and `filter_keys` are as the frozen file says, and an action never takes one of them. Stable for a
   given declaration, unique per register. When letters run out the row has no key and the action bar lists it by number, if the bar can; if not,
   say so in the report.
6. `find_action` and `find_create` keep hand-written rows first.

## Tests
Scaffold against `scaffold_text`; a hand-written register that uses every column kind and input kind; keys (clash, exhaustion,
bound letters); a record answer; a blank optional; wrong date text; wide and narrow column plans. Pure: no client, no loop.

## Gate
`just check`; `just gate packages/tl-tui/tests`; `just gate packages/tl-web/tests`.
