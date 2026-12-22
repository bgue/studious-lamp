# P2-KIT-S9 — registers in the terminal

kind: piece | labels: tui | review: full | wave 3 (needs S5, S7, S8) | branch `p2/kit-s9-terminal`

## Goal
One log screen and one record page serve every register: filter, chips, named lists, panel, action bar, create form, export.
Each register is in the command palette by its label. Scaffold's screen is this one with its slug set (D5).

## Context
Skill `tui-layout`; `tl_tui/kit_ui.py`, `tl_tui/widgets/{log_screen,record_page}.py`, `tl_tui/log_actions.py`,
`tl_tui/widgets/{permit_log,scaffold_register}.py`, `tl_tui/app.py:760-900`, `tl_tui/commands.py`, `tl_tui/create_ui.py`,
`packages/tl-tui/tests/test_scaffold_{nav,screens,text}.py`, `tl_testkit/tui/fakes_registers.py`.

## Allowed paths
`packages/tl-tui/src/tl_tui/widgets/{register_log,register_page,register_form}.py` (create), `widgets/scaffold_register.py`,
`tl_tui/{app,commands,log_actions}.py`
(`run_module_command` also sends a kit command to `client.kit_command`), `packages/tl-tui/tests/test_register_*.py`, snapshot files of new tests,
`packages/tl-tui/README.md` (one paragraph), `docs/reports/P2-KIT/S9.md`.

## Rules
1. `ScaffoldLogScreen` subclasses the register log with slug `scaffolds`. Its existing tests keep what they assert; the two that
   patch `list_scaffolds` and `get_scaffold` patch `list_register` and `get_register_record` instead. An assertion that
   cannot hold is listed in the report with both texts; do not edit it: the orchestrator rules on each.
2. Actions come from the server's offers for the highlighted record, shown through `kit_ui.find_action`; a refusal is the
   status line. The person's cursor, filter and list survive the reload after an action.
3. A create form shows when the person holds the command's word (as other logs decide `can_create`, from the role word, never
   from the records). A `record` field picks from `register_options`; typing filters it; the form sends the picked option's id.
   A required choice starts with nothing chosen, never with its first value (an inspection must not default to a result); if the
   form widget cannot do that, extend it for kit forms only and say so.
4. Keys come from `kit_ui.filter_keys` and `RESERVED_KEYS`: `v` the next named list, `n` new, `x` and `X` the exports. Named
   lists are chips; `choice` and `flag` filters cycle by key as the permit log does.
5. Works against the remote client as well as the embedded one.

## Tests
Scaffold: from an approved request to in use by keys only, embedded and remote; a refusal shown; a stale version; a hidden
record's request absent from the picker; empty, filtered-empty and failed-read lines; 80 and 160 columns; a second register from
a test module opens from the palette with no other change. Snapshots at the pinned sizes.

## Gate
`just check`; `just gate packages/tl-tui/tests`; `just test-parity packages/tl-tui/tests -k register`.
