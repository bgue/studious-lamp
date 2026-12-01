# P2-TOOLS-SW1 · who may write which settings layer (owner D5)
kind: piece · review: full + security · branch `p2/tools-sw1-scopes` · base `p2/tools`. Process:
`docs/build-spec/process-v3.md` section 2. Found by the U1b review (docs/reports/P2-UX1/U1b.md).

## Finding (pre-existing)
`setting.write` is open to any non-agent person: `tl_api/routes/settings.py:33` guard -> `RoleAuthorizer.authorize`
(`tl_core/auth/provider.py:118`, gates only `admin.` and `control.` prefixes) -> `change_setting._writable`
(`tl_core/settings/service.py:104,215`, checks the layer's scope only). The embedded client's `set_setting`
(`tl_tui/.../embedded.py:2801`) has no gate. So any signed-in person can write company- and platform-layer values
(for example `ui.people_source`).

## Ruling (owner D5, 2026-11-30)
"Platform admins change company-wide settings. Project admins can change project-wide settings. Everyone else -
personal." So: platform and company layers: platform admins only (the existing human-admin notion, `is_admin`);
project layer: an admin of that project (find the existing project-admin notion — a module role or access word on
`project:<id>` that already means "administers this project"; if none exists or two candidates exist, STOP and ask
with the options); user (personal) layer: the person themself, for the keys the user layer already allows
(`ui.*`). Agents: as today (never `admin.*`; no settings writes unless an existing rule grants one — say which).

## Build
1. One server-side check used by every write path: API route, embedded client, MCP tool if any, CLI. Lock and
   unlock of a setting follow the same layer rule. Reading settings is unchanged.
2. A refused write answers the same way as today's refusals (a 403 for a person who lacks the right, the same
   text whatever the key), and never reveals a hidden project (a project the person cannot see answers like a
   missing one).
3. The TUI/web settings forms offer only the layers the person may write (from a server answer, not a client
   guess); others are shown read-only.

## Tests
Five readers (platform admin, project admin of P1, plain person on P1, person on P2 only, agent) × layers
(platform, company, project P1, project P2, user): exactly the cells above may write. A hidden project's layer
refuses like a missing project. Existing settings tests stay green; the pin manifest is unchanged unless a key
is added.

## Gate
`just gate packages/tl-core/tests tests/settings packages/tl-api/tests packages/tl-tui/tests packages/tl-mcp/tests`,
`gate-pg tests/settings`, `just check`. Mutation: sentinel plus 3 (company layer open to non-admin; project layer
open to another project's admin; embedded path ungated). Report `docs/reports/P2-TOOLS/SW1.md` ≤15 lines. Prefix
`P2-TOOLS-SW1:`. APPROVALS line D5 committed by the orchestrator.
