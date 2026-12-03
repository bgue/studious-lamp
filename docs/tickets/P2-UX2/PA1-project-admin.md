# P2-UX2-PA1 · project administrators: people and project settings (owner D1, D7)
kind: piece · review: full + security · branch `p2/ux2-pa1` · base `p2/ux2`. Schema label (module-roles yaml): APPROVALS
line at merge (owner D1). Plan check 2026-12-03 F1-F9 applied.

## Rule
A project admin of P may (a) grant and revoke module roles on `project:P` (people), including `project_admin` itself,
which is granted only as (`project:P`, module `*`); (b) write P's project-layer settings. NOT lock/unlock: locks are
company-layer and bind every project (`settings/permission.py:93`, `resolver.py:15`); `require_lock_writer` stays
platform-admin. Refused, same text as today's non-admin refusal: `project=company`, any `project:Q` not P, a target
account of kind agent or service (explicit grants widen agent filing scope, P2-X2), unfiltered lists. Granting other
roles on P, `superuser` included, to anyone (self included) is intended by (a); module roles never filter records.
No last-admin guard (zero project admins is normal; platform admins remain).
## Build
1. Role `project_admin: []` (no words) in `schema/settings/module-roles.yaml`; no DDL (`role` is text). One function
   `is_project_admin(conn, actor, project)`: active person, exact actor, explicit grant on `project:P` module `*`, never
   derived. The resolver's `_grants` (module_roles.py:333-341) and `agent_scope` IGNORE this role, so holding it never
   replaces derived roles and never counts as an explicit grant for filing.
2. `may_administer_project` (settings/permission.py:51) = platform admin or `is_project_admin`.
3. Grant/revoke/list open to P's admins on every surface: core `module_grants._require_admin` / `_check_grant`; API
   `routes/admin.py` ~289, ~311 (`guard("admin.accounts.module_roles")`) and ~327 list (`Lister`, must pass
   `project:P`); CLI `admin_roles.py` `_change`, `ls`; embedded.py ~3056-3097; api client/admin.py ~114-155. Authorize
   BEFORE any account or grant lookup (no 404 `account_not_found`/`no_such_grant` leak to non-admins of P).
4. Finding a person (owner D7): by exact username or exact email address; an unknown one answers one fixed refusal; no
   account listing or search for project admins.
5. A capability read `may grant on P` (like `GET /settings/writable`). Screens come in follow-on ticket PA1s over it.
## Tests
Readers (platform admin, admin of P1, member of P1, member of P2 only, agent) × (grant/revoke on P1, on P2, on
company; grant project_admin on P1; target an agent account; list P1, list all; write P1/P2 project settings; lock a
key; company settings; find by username, by email, unknown). Exactly the rule's cells allow; hidden project = missing.
A holder of only project_admin on P keeps derived `user` on P. Existing settings and grant tests green.
## Gate
`just check`; named files only (tl-core auth/settings tests, tests/settings, touched api/cli/tui files); gate-pg
tests/settings. Mutation: sentinel + 4 (other project's admin allowed; agent target allowed; project_admin strips
derived words; project admin may lock). Report `docs/reports/P2-UX2/PA1.md` ≤15 lines. Prefix `P2-UX2-PA1:`.
