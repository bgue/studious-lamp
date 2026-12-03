# P2-UX2-PA1 · project administrators: people and project settings (owner D1)
kind: piece · review: full + security · branch `p2/ux2-pa1` · base `p2/ux2`. APPROVALS line at merge (D1).

## Today
- Project membership = an explicit module-role grant on `project:<id>` (`tl_core/auth/module_grants.py`,
  `cur_account_module_role`; read by `tl_core/auth/project_people.py`). Who may grant: check the admin routes/CLI.
- Project-layer settings: `tl_core/settings/permission.py:51 may_administer_project` is the one widening point and
  answers platform admin only (P2-TOOLS-SW1).
## Rule (owner, 2026-12-02)
A project admin of P may (a) grant and revoke module roles on `project:P` (adding and removing people), including
granting and revoking project admin on P to others; (b) change P's project-layer settings, lock/unlock included.
Platform admins keep all of this. Nothing on another project, the company layer, platform accounts, clearances or
confidentiality; module roles still never filter records (ADR-0016). Agents never hold or use it.
## Build
1. The notion: prefer an existing mechanism (a reserved module role on `project:P`, e.g. `core.project_admin`) over a
   new table; if a schema change is needed, STOP and say so (APPROVALS then). One function
   `is_project_admin(conn, actor, project)`, used by `may_administer_project` and the grant/revoke paths.
2. Grant/revoke of roles on `project:P` open to P's admins on every surface that does it today (API, CLI, embedded,
   MCP if any), with the same refusal text as today's non-admin refusal; a project the caller cannot see refuses like
   a missing one. Last-admin guard: a project admin may not revoke the last project admin of P unless a platform
   admin does it (say if you think it unneeded).
3. Events: grants are already events; record who granted (actor) as today. Additive only.
4. Screens: the existing people/settings screens show grant controls only when the server says the viewer may
   (like `GET /settings/writable`).
## Tests
Readers: platform admin, admin of P1, plain member of P1, member of P2 only, agent × actions: grant/revoke on P1,
on P2, grant project admin on P1, revoke the last admin, write P1/P2 project settings, company settings. Exactly the
rule's cells allow. Hidden project = missing (byte-equal). Existing settings and grant tests green.
## Gate
`just check`; named files: tl-core auth/settings tests, tests/settings, the touched api/cli/tui test files; gate-pg on
tests/settings only (short). Mutation: sentinel + 3 (other project's admin allowed; agent allowed; last-admin guard
off). Report `docs/reports/P2-UX2/PA1.md` ≤15 lines. Prefix `P2-UX2-PA1:`.
