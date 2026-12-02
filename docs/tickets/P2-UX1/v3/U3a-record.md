# P2-UX1-U3a · One record-page base, punch and permit screens
kind: piece · review: full + security · branch `p2/ux1-u3a-record` · worktree `/home/user/wt/ux/u3a` · base `p2/ux1` (U2, H1 merged; U1a if merged)
Process: `docs/build-spec/process-v3.md` section 2. Read `.claude/skills/tui-layout/SKILL.md`, `punch_log.py`, `permit_log.py` with their `*_text.py`. Demo clause 3 (punch and permit).

## Goal
The base plus punch and permit on it; U3b ports the other three. At 80 columns, one page:
`Harbour > Punch > PL-0042 Handrail loose` / `Open · category A · due 2026-12-04` / sections / `c Clear   v Verify` / `F5 reload  p panel  Esc back   | Working: Clear PL-0042...`. Absent actions stay absent, never greyed with a reason.

## Build
1. `widgets/record_page.py`: class `RecordPage`, a NEW class distinct from the Phase 1 `RecordScreen` (`widgets/record_screen.py`), which stays untouched. Breadcrumb, `layout.Page` body (identity line first), action bar, key bar (`keymap.py`), status line (U2 `run_command`), `F5`, `Esc`. Subclasses give `load()`, `page()`, action-name to command map. Pure text Textual-free.
2. Actions come ONLY from the offers the detail read returns (`allowed_actions`, hooks of H1 for permit). Move `_send` (`punch_log.py:361`, `permit_log.py:473`; they run commands on the UI thread) onto U2's helper.
3. Punch then permit on the base, commit and push after each green step; each keeps its keys; no screen loses a capability. Permit uses `a x s r v h c`: reserve `F5`, `Esc`, `p` in the base and fail the pilot test on a clash.
4. Tests: pilot per screen (breadcrumb, bar equals offers, F5, Esc); five-reader walk: whole rendered screen AND key bar equal for hidden vs missing, no command key responds; ONE not-found text for all five (punch says "This punch item could not be read.", `punch_log.py:268`); written so U3b adds rows without editing the harness; lint sweep green with record entries removed.

## Notes
Fetch offers with the detail in one off-thread read. Access-worded actions keep their commands and confirmation texts. Do not add hooks here (H1).

## Rules
No change to commands, `allowed_actions` or client signatures; no new dependency. Consequential pins updated and listed (rule 12). Wording through `messages.py`.

## Gate
`just check`; `just gate-changed`; `TL_DEMO_BACKENDS=sqlite just demo P2-UX1`. Security review in the unit: actions and walk rows. Report `docs/reports/P2-UX1/U3a.md` at most 15 lines. Subject `P2-UX1-U3a:`.
