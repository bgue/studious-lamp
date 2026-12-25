# P2-REGISTER-T13a — DEFERRED rows for what this slice left out

Status: ready
Tier: haiku
Labels: docs
Depends on: —
Branch: `p2/register-t13a-deferred`
review: lite

## Goal
`docs/build-spec/DEFERRED.md` has one row for each item below, in the table's three columns and style, at the end of the table.

## The rows (text of column 1, reason for column 2, when for column 3)
| Item | Reason | When |
|---|---|---|
| Technical register: sampling (NDE selection, `samples` pack section, `SelectSample`, demo clause 7) | Needs route reconfigure (P2-REGISTER D10) | REG-2 |
| Technical register: agent reads and propose tools; every command is closed to agents in the first slice | Owner default R6 | REG-2, with its MCP unit |
| Technical register: derived import door (`PublishDerivedRegisterItems`) and its compensation | Plan check F14 | REG-2 |
| Technical register: list filters by IWP and by step state | The kit lists filter typed columns only | When a user asks for either view |
| Technical register: column maps inside a pack (`techreg.import_maps`); maps are files today | P2-REGISTER D25 | With the second discipline pack |
| Technical register: `CreateTravelers` for an IWP selection (it takes an item and what is under it) | An IWP holds scope items, not register items | With the IWP filter |

## Allowed paths
- `docs/build-spec/DEFERRED.md`
- `docs/reports/P2-REGISTER/T13a.md` (create, <= 15 lines)

## Acceptance
```
just check
```
Expected: no new failure (red at `tl_schema.compat` and `openapi --check` on the base). `git diff --stat` shows the two files only.

## Escalation triggers
- A row already says one of these things: do not add a second one; name it in the report.
