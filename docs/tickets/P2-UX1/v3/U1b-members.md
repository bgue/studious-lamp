# P2-UX1-U1b · People by name: the setting and the project-members read
kind: piece · review: full + security · branch `p2/ux1-u1b-members` · worktree `/home/user/wt/ux/u1b` · base `p2/ux1` (U1a merged) · APPROVALS line first (new read of people, access-worded)
Process: `docs/build-spec/process-v3.md` section 2. Decision D3: the name source is a setting, default B. Read `docs/runbooks/accounts-and-access.md`.

## Goal
A viewer who may read a project sees the names of that project's members, with no admin right. Today the only reads are `list_accounts` and admin `list_module_roles` (`client.py:1679`), so B has no read.

## Build
1. Setting `ui.people_source`: `members` (B, default), `admin` (A: accounts list), `authors` reserved for U1c. Registered like the other settings (T5 manifest regenerates: `just gen`).
2. New non-admin read `project members`: core query, API route, embedded-client method, MCP tool. It answers `{actor id, display name}` only (no email, no role, no class). The route and the tool are DENIED to agents until allowed (AGENTS.md: authorization is closed for agents); a human grant is the APPROVALS line.
3. The answer for a project the viewer cannot read equals the answer for a missing project (same status, text, shape). Five-reader walk (`tests/confidentiality/` pattern, API and MCP walk files).
4. `labels_load.py` calls it under B through U1a's `Labels.with_people`; A keeps `list_accounts`; `forget_labels` on sign-in and on a setting change.
5. Tests: five readers x route and tool; restricted viewer reads `someone` for a non-member; the signed-in person always sees their own name; setting switch changes the source.

## Notes
Authors of readable records outside the viewer's project (owner default yes) are U1c: a small builder piece scoped from this unit's report if the name has to ride on the record read; U1b states in its report whether it is small. No `confidentiality.py` change unless the reviewer shows it is needed.

## Gate
`just check`; `just gate-changed`; `just gate packages/tl-api/tests packages/tl-mcp/tests`. Security review in the unit: Sec rows U1. Report `docs/reports/P2-UX1/U1b.md` at most 15 lines. Subject `P2-UX1-U1b:`.
