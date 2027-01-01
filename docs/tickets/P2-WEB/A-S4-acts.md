# A-S4: permit and inspection acts on the web

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s4` | Worktree `/home/user/wt/web-s4` | After A-T03, A-T04

## Goal
The record page and the A logs offer `SuspendPermit`, `ResumePermit`, `CancelInspection`, `ReinspectInspection` when the server
offers them. The terminal does not change. No approve, issue, revalidate or verify (owner question W4).

## Context
`tl_tui/action_ui.py` (abridged): `ACTION_UI: Mapping[str, ActionUi]`; `ActionUi(key, fields=(), confirm=None, *, build)`;
`Build = Callable[[dict[str,str], str, int|None], Command]`; `ENVELOPE` placeholder; `FormField(name,label,kind,required)`; `_reason()`.
Commands: `tl_mod_permits.commands.SuspendPermit(permit, reason, expected_version)`, `ResumePermit(permit, expected_version)`;
`tl_mod_quality.commands.CancelInspection(inspection, reason, expected_version)`, `ReinspectInspection(inspection, planned_on, expected_version)`.
`permit`/`inspection` is the record id. `build` gets `version=None` for non-register commands: pass it as is.
Web: `tl_web/log.py` `offered_actions` (`ui = present.without_keys(present.ACTION_UI, own_keys)`, else `kit_ui.find_action`) and
`action_views` (`a.command not in present.ACTION_UI` means "register command, send ?version="); `tl_web/actions.py` `_gate`
(`present.kit_ui.find_action`), `_run` and `action_form` (same `not in present.ACTION_UI` test).

## Do
1. New `WEB_ACTION_UI: Mapping[str, ActionUi]` in `action_ui.py`, **not** merged into `ACTION_UI` (the terminal record screen must
   not start offering these). Four rows: reason rows use `_reason()`; `ResumePermit` has `confirm="Resume this permit?"`;
   `ReinspectInspection` asks an optional `planned_on` date. Keys unique across both tables.
2. `present.py` re-exports it and gives `web_rows() = {**ACTION_UI, **WEB_ACTION_UI}`; `log.py` and `actions.py` use it wherever they
   test or look up `present.ACTION_UI`. `_gate` resolves `web_rows().get(c) or present.kit_ui.find_action(c)`.
## Allowed paths
`tl_tui/action_ui.py` (the new table only), `tl_web/{present,log,actions}.py`, `tl_web/tests/test_web_site_acts.py` (new),
`docs/reports/P2-WEB/A-S4.md`.

## Tests
Offered only in states that take them (active, suspended permit; planned, rejected inspection); a person without the word is offered
none and a forged POST writes no event; hidden record is the one 404; no offer on any record has label Approve, Issue, Revalidate or
Verify from these rows; `set(WEB_ACTION_UI) & set(ACTION_UI) == set()`; keys unique. Use `tl_testkit.permits.permit_world.World`
(see `packages/tl-modules/permits/tests/conftest.py`) with an app as `tests/test_registers.py` builds one.

## Gate
`just check`; `just gate packages/tl-web/tests packages/tl-tui/tests/test_action_ui_pure.py packages/tl-tui/tests/test_plain_walk.py`.

## Demo
Clauses 3 and 4 (the acts).
