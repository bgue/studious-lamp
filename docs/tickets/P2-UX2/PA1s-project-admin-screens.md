# P2-UX2-PA1s · screens for project admins (owner D1, D7)
kind: piece · review: middle · sec: wave · branch `p2/ux2-pa1s` · base `p2/ux2` (@9c4611ea, PA1 merged).
Read first: `docs/reports/P2-UX2/PA1.md`, `PA1-project-admin.md` §5, skill `tui-layout`, `packages/tl-tui/README.md` key map.

Today a project admin has the rights (PA1) but no screen: module roles open only from the F10 accounts screen (admin).
1. Entry. One key or palette entry "Project people" on the main app, documented in the tl-tui README key map. It asks
   `client.may_grant_module_roles(project:<current>)`; true opens `ModuleRolesLog` for that project; false shows the
   same refusal text a non-admin sees today for F10 (one text, no hint that the project or role exists).
2. `ModuleRolesLog` gets a project-admin mode (no accounts list). `can_create` = the capability answer, not
   `app.is_admin`. The grant form's Account field is free text "Username or email" -> `client.find_person(P, text)`;
   `AccountNotFoundError` shows its one fixed text, byte-equal for unknown, agent, disabled. Revoke unchanged.
   Role `project_admin` is offered; on a module other than `*` the server's refusal text is shown as is.
   The F10 path for platform admins stays byte-identical (choice list of accounts).
3. Settings screen: no code change expected (`writable_layers` already widened). Add a test: a project admin sees P's
   project layer writable, company read-only, no lock key; a plain member sees no write.
4. Hidden = missing: no screen lists accounts to a project admin; the list shows only P's grants (server-filtered).
Tests (named files only, fake client): open as project admin / non-admin / platform admin; grant by username; unknown
name text; project_admin on non-`*` module refusal shown; F10 path unchanged. Snapshot only if the README asks for one.
Gate: `just check`; `just gate` on the touched tl-tui test files. No API, core or schema change (stop and report if needed).
Report `docs/reports/P2-UX2/PA1s.md` ≤12 lines, pushed. Prefix `P2-UX2-PA1s:`. Hand-back ≤5 lines.
