# P2-HSQL: the stored subject (ADR-0041 option C)

Owner, 2026-12-26: build the parent-link table and switch the hiding rule to it. A record whose stored connection is missing is hidden from everyone; existing databases need
one rebuild. **Not decided and not built here:** following more than two hops, and "hidden when anything on the way is hidden" (S2c).
Evidence, measurements and traps: `docs/reports/P2-PROCESS-V3/HSQL-S2-spike.md` (read it first). Prototype patch (throwaway, read it, do not commit it):
`/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/hsql/hsql-s2-prototype.patch`.

| Piece | What | Needs | Branch | Status |
|---|---|---|---|---|
| T | table `cur_core_subject`, its projector, the rebuild rule, the check; nothing reads it | - | `p2/register-hsqlt` | todo |
| D | each module declares its subject columns in its `ModuleSpec`; the core list goes | T for its last step | `p2/register-hsqld` | todo |
| B | the hidden statement reads the table; no row means hidden; tests write real events | T, D | `p2/register-hsqlb` | todo |

T and D run side by side: T reads today's list, D changes who holds it. All three: `review: full` plus a security review of B (T and D are read in that review too), both databases.
Then P2-QUAL U1a has its room (`docs/tickets/P2-QUAL/U1a-issue-spine.md`).

## Rules for all three
- The model and drawing viewers are the owner's own work: `tl_core/viewer`, `packages/tl-modules/models/**`, `docs/reference/viewer-contract` and the viewer pages of `tl-web` are not
  touched. The four `models.*` rows therefore stay in the core until that work lands (DEFERRED).
- The cap of 20,000 bytes and its 1,500 margin do not move. No walk, equality or confidentiality test is loosened, skipped or deleted; a test of a removed private function is replaced
  by one of what took its place, and the report names each.
- No migration code (ADR-0034). No event changes. No baseline, pin or permission snapshot is refreshed by a builder.
