# P2-UX2-PA1 report: project administrators (owner D1, D7)
Deviations: (1) accounts have no email field and no DDL is allowed, so "exact email" is the exact username, which may
be an email address. (2) `project_admin` is refused on `company` and on any module but `*` (422), platform admins too.
(3) New coarse actions `projectadmin.{grant,list,find,can}` (in no agent list) replace the `admin.*` guards on the
routes; a refused caller reads the old action's text. (4) `docs/reference/openapi.json` regenerated (two new GETs).
Built: role `project_admin: []`; `auth/project_admin.py` (`is_project_admin`, `find_person`); resolver `_grants` drops
the role (derived roles stay, never explicit for filing); `may_administer_project` widened; `module_grants`
`may_grant_on` authorizes before any lookup (unknown account, agent target: the one refusal for a project admin);
API routes, `tl admin roles`, embedded and API clients, `ClientInterface` and the fake; lock stays platform-only.
Tests: tl-api test_project_admin.py (85, five readers x all cells), tl-core auth/test_project_admin.py (9), CLI, embedded.
Mutation: sentinel killed; 4/4 killed (other project's admin, agent target, strips derived words, may lock).
Gate: `just check` green; gate-pg (706 passed, PASS) before the U1c merge; after it named tests re-run green. Blocked: none.
