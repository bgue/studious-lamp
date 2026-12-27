# P2-HSQL: the stored subject (ADR-0041 option C)

Owner, 2026-12-26: build the parent-link table and switch the hiding rule to it. A record whose stored connection is missing is hidden from everyone; existing databases need
one rebuild. **Not decided and not built here:** following more than two hops, and "hidden when anything on the way is hidden" (S2c).
Evidence, measurements and traps: `docs/reports/P2-PROCESS-V3/HSQL-S2-spike.md` (read it first). Prototype patch (throwaway, read it, do not commit it):
`/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/hsql/hsql-s2-prototype.patch`.

| Piece | What | Needs | Branch | Status |
|---|---|---|---|---|
| T | table `cur_core_subject`, its projector, the rebuild rule, the check; nothing reads it | - | `p2/register-hsqlt` | merged |
| D | each module declares its subject columns in its `ModuleSpec`; the core list goes | T for its last step | `p2/register-hsqld` | merged |
| B0 | tests and test worlds write rows the way the product does | T | `p2/register-hsqlb0` | merged |
| N1 | a company type cannot take a module's namespace (ticket) | T | `p2/register-hsqln1` | merged |
| D2 | guides and comments (ticket) | D | `p2/register-hsqld2` | merged |
| B | the hidden statement reads the table; no row means hidden | T, D, B0 | `p2/register-hsqlb` | merged |
| S | a server, sync or dispatcher does not start on stale stored subjects | B | `p2/register-hsqls` | built; its own tests running |
| L | a record readable again returns to the lake | B | `p2/register-hsqll` | merged |

T and D run side by side (T reads today's list, D changes who holds it); B0 runs beside D's last step. T, D and B: `review: full`; both databases.

## Security review (one, at B; range: `p2/register` before T to B's head; approver: the orchestrator under the owner's yes, logged; the owner may review afterwards)
| Sec | Question |
|---|---|
| H1 | Can a stored subject be stale or wrong after any command, import, merge, void or replay? |
| H2 | Can a stored NULL stand where a module declares a subject (module absent at a rebuild, link added later, late type)? |
| H3 | Is a record without a row hidden on every read path and for every reader? |
| H4 | Does a partial rebuild leave the table wrong? |
| H5 | Does a read in the same transaction as the write see the new subject? |
| H6 | Do old and new statement agree for every record and reader, apart from the one named difference? |
Then P2-QUAL U1a has its room (`docs/tickets/P2-QUAL/U1a-issue-spine.md`).

## Rules for all pieces
- The model and drawing viewers are the owner's own work: `tl_core/viewer`, `packages/tl-modules/models/**`, `docs/reference/viewer-contract` and the viewer pages of `tl-web` are not
  touched. The four `models.*` rows therefore stay in the core until that work lands (DEFERRED).
- The cap of 20,000 bytes and its 1,500 margin do not move. No walk, equality or confidentiality test is loosened, skipped or deleted; a test of a removed private function is replaced
  by one of what took its place, and the report names each.
- No migration code (ADR-0034). No event changes. No baseline, pin or permission snapshot is refreshed by a builder.

## Plan check (2026-12-26): F1 to F12
Taken: F1 (no row for an absent module's type), F3 (B0 split out), F4, F5 (lock trap), F6, F7, F8, F9, F10 (Sec rows), F11, F12; D's texts are ticket D2. F2: one test file of the models package
(`test_referrers.py`, `forge`) copies record rows by hand and needs one line before B can merge; that package is the owner's. The owner said yes on 2026-12-26 to that one line of test data in that
file, and to nothing else in the package. B0 adds it.
