# A-S4: suspend and resume a permit on the web

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s4` | Worktree `/home/user/wt/web-s4`
After A-T08 (both edit `log.py`). No owner gate.

## Goal
The record page (and the A logs, through their default `actions_for`) offers `SuspendPermit` and `ResumePermit` when the server
does, and sends the version the person was shown. The terminal does not change. No approve, issue, revalidate, verify (W4),
cancel or reinspect (scheduling is increment B).

## Context
`tl_tui/action_ui.py` (abridged): `ACTION_UI: Mapping[str, ActionUi]`; `ActionUi(key, fields=(), confirm=None, *, build)`;
`Build = Callable[[dict[str,str], str, int|None], Command]`; `ENVELOPE`; `FormField(name,label,kind,required)`; `_reason()`.
`tl_mod_permits.commands.SuspendPermit(permit, reason, expected_version)`, `ResumePermit(permit, expected_version)` (no reason
field; `permit` is the record id).
`tl_web/log.py` `offered_actions` (`ui = present.without_keys(present.ACTION_UI, own_keys)`, else `kit_ui.find_action`);
`action_views` already sends `?version=` for any command not in `present.ACTION_UI`, and the record page passes
`record.get("version")`. `tl_web/actions.py` `_gate` (`present.kit_ui.find_action`), `_run` and `action_form` test
`command not in present.ACTION_UI` to mean "register command". **Trap:** `action_form` then calls `find_base`, which raises a 404
for a command outside a register.

## Do
1. New `WEB_ACTION_UI: Mapping[str, ActionUi]` in `action_ui.py`, **not** merged into `ACTION_UI`. Two rows, `key=""` (a button,
   no key binding): Suspend `fields=(_reason(),)`; Resume `confirm="Resume this permit?"`. Builds pass `version` as
   `expected_version`.
2. `present.py` re-exports it and gives `web_rows() -> dict = {**ACTION_UI, **WEB_ACTION_UI}`.
3. `offered_actions` uses `web_rows()`; `_gate` resolves `present.web_rows().get(c) or present.kit_ui.find_action(c)`.
4. `_run`: a command in `WEB_ACTION_UI` with no parsed version is refused (`BAD_VERSION`, 422), never run unchecked.
5. `action_form`: for `WEB_ACTION_UI` keep `?{request.url.query}` on the form's URL and do not call `find_base` or `picks`.

## Allowed paths
`tl_tui/action_ui.py` (the new table only), `tl_web/{present,log,actions}.py`, `tl_web/tests/test_web_site_acts.py` (new),
`docs/reports/P2-WEB/A-S4.md`.

## Tests
- `test_a_stale_resume_is_refused` (F2): suspend; take the Resume URL and version from the page; another person resumes and
  suspends again; POST the old URL: refused by a status line, no event, the permit stays Suspended. Same for a POST without
  `?version=`.
- Offered only in the states that take them; the question form of both opens (200) with the version in its URL; without the word
  none is offered and a forged POST writes no event; hidden record is the one 404; `set(WEB_ACTION_UI) & set(ACTION_UI) == set()`;
  no button labelled Approve, Issue or Revalidate.
World: `tl_testkit.permits.permit_world.World` (as `packages/tl-modules/permits/tests/conftest.py`), an app as
`tests/test_registers.py` builds one.

## Gate
`just check`; `just gate packages/tl-web/tests packages/tl-tui/tests/test_action_ui_pure.py packages/tl-tui/tests/test_plain_walk.py`.

## Demo
Clause 4 (the acts).

## Rulings after the security review (orchestrator, 2027-01-01; they win over the text above)
1. **Resume shows what it lifts** (F1). `action_form` for `ResumePermit` reads `get_permit` and `list_gas_tests` as the person. A refused
   read, or `detail.version` other than `?version=`, answers a 409 status line and no form. Else the form shows the suspend reason,
   location, holder, valid until, the newest gas test with its result, and "Valid to the end of this shift at most".
2. **A gas test recorded since the form was shown stops the Resume** (F1): the form's URL also carries `gas=<mark of the whole set
   of tests, or none>` (the newest alone misses a failed test entered late; review F5); `_run` compares it with the tests now and answers 409 "a gas test was recorded since this was shown; look again".
   A missing `gas` is refused like a missing version.
3. **Stop work is never refused for a stale page** (F2; stop wins): Suspend sends `expected_version=None` and needs no `?version=`. The state
   guard still refuses a Suspend that no longer applies. Resume alone requires the version.
4. A test pins the read order of the record page (F3): a resume and a new suspension between the version read and the state read leave the
   old version on the button, and its POST is 409.
