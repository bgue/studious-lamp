# P2-UX1-U6 · Empty-state texts
kind: piece · review: full · branch `p2/ux1-u6-empty` · worktree `/home/user/wt/ux/u6` · base `p2/ux1` (builds with U2; merges after U2 in `log_screen.py`)
Process: `docs/build-spec/process-v3.md` section 2. Wording through `packages/tl-tui/src/tl_tui/messages.py`. Demo clause 6.

## Goal
An empty log or tab says what happened and what to do next, in the place where the rows would be, not only in the status line.

## Build
`empty_text(kind, noun, can_create, create_key=None, filter_text=None, chips=None)` in `messages.py`, with a table test, used in `LogScreen`, the two tab widgets and the about 31 per-log "No X matches." strings in `panel_text` (`inspection_log.py:125`, `forms_log.py:130`, `scaffold_register.py:127`, ...): route them all through it.
Four states: (a) no records: `No <things> yet.` plus ` Press <key> to add one.` only when `can_create` and the log has a real create key, read from that log's own hint (no log binds `n` for new except `module_roles_log.py:58`; `n` is next page in activity and schedule); no key, no sentence; (b) a typed filter matches nothing: `Nothing matches "<text>". Esc clears the filter.`; (c) a record tab: `No files.` / `No links.`; (d) server-side chips (`s`, `c`, `o`, `m` on punch) match nothing and Esc does not clear them: `Nothing matches <state Open, mine>. s or m changes it.`

## Notes
Confidentiality: `can_create` comes from a role word, never from a record-dependent read. Two-world test (all records hidden vs none exist): the WHOLE rendered screen is equal, including the summary count (`punch_summary`, `punch_text.py:74`), and with a filter typed and a chip set. Find strings with `rg -n "No .* (found|yet|matches)" packages/tl-tui/src`.

## Rules
Only `messages.py`, the empty branches of `log_screen.py` and the `panel_text` builders, the tab widgets, tests. Pins that break because an empty text changed are updated and listed.

## Gate
`just check`; `just gate packages/tl-tui/tests`. Security row: empty hidden equals empty missing. Report `docs/reports/P2-UX1/U6.md` at most 10 lines. Subject `P2-UX1-U6:`.
