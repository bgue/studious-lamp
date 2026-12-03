# P2-UX2-PA1s report: screens for project admins (owner D1, D7)
Deviations: (1) the test fake `tests/fakes_admin.py` gained a grantor gate (a platform admin or the holder of
`project_admin` there) on the module role calls and the server's `project_admin` refusal; F10 behaviour unchanged.
(2) The key is `P` (free), palette id `project-people`; `keymap.py` has the matching entry.
Built: `TlApp.action_project_people` asks `may_grant_module_roles(scope)`; false (or an error) shows the F10 text
"Accounts need the admin role"; true opens `ModuleRolesLog(..., people_only=True)`. In that mode: no `list_accounts`,
no `effective_roles` (both admin reads), names from the grant rows, `can_create` = the capability answer, the Account
field is free text "Username or email" -> `find_person`; a refusal reaches the status line as the server worded it
(`no such person` byte-equal for unknown, agent, disabled; the `project_admin` on non-`*` text as is). F10 path as before.
README key map row extended. Settings screen: no code change; test added (embedded: project admin writes P's
project layer only, company and lock refused, `lock=False`; a plain member none).
Tests: `test_project_people.py` (10: entry text, open as project admin / non-admin / platform admin, grant by
username, three unknown names, project_admin refusal, project_admin on `*`, revoke, F10 unchanged),
`test_settings_writers.py` (+1). Existing log, admin, palette, keymap tests re-run in the gate.
Mutation: sentinel killed (`if not may:` inverted); 3/3 killed (can_create from is_admin, accounts read in people
mode, grant after a failed find).
Gate: `just check` green; `just gate` on the 7 named tl-tui test files: 108 passed, PASS. Blocked: none.
