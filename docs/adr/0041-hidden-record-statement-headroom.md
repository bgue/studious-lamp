# ADR-0041 — Headroom for the hidden-record SQL statement: how to stop each subject row costing a byte-cap breach

Status: accepted (owner defaults, 2026-12-20; plan check F10 and F11 applied 2026-12-19)
Option C: accepted by the owner, 2026-12-26 (build the table and switch the hiding rule to it; a missing stored connection hides from everyone; one rebuild). Built as `docs/tickets/P2-HSQL/`. More hops: not decided.
**Option C built** (P2-HSQL, 2026-12-27): the statement follows `cur_core_subject`, a side table, not a column of `cur_core_record` as the option below describes. Largest statement of the cap test 6,051 bytes (was 18,783); largest of the headroom tool 6,462 bytes, headroom 13,538; ten more kinds with a subject add 0 bytes. Option A's aliases per row are gone.
Date: 2026-12-19
Deciders: process-design session (drafts); the owner decides (core confidentiality code and, for option C, schema: owner gate)
Brief sections: §25.5 (human gates); ADR-0016 (class filters); ADR-0034 (no migration code before first deployment)

## Context
`tl_core.confidentiality.hidden_sql` builds the per-row "is this record hidden" statement. `packages/tl-core/tests/test_hidden_sql_size.py`
caps it at `STATEMENT_CAP = 20_000` bytes. After P2-RT1-S8 the worst case (`user:treyes`, level 1) is reported as 19,653 bytes:
347 spare (`docs/reports/P2-RT1/S8.md`; DEFERRED row "before the next `SUBJECT_LINKS` row"). **Unverified base figure:** the plan
check could not reproduce 19,653 (nor the 18,685 below); a bare checkout measures 15,253. Only the cap's own test, run on the
RT-1 branch, gives the real number, and HSQL-S1 must record it first. `SUBJECT_LINKS` has 22 rows (counted from the code at `75343c8ac`). The next module that
adds a subject row breaks the cap and forces an unplanned piece, as RT-1 S8 did.

Why a row is expensive (read from `_chain_sql`, `_hop_alias`; `_HOPS = 2`). Each hop is one flat `LEFT JOIN` per row. Hop 2 joins on
`COALESCE(<every subject column of hop 1>, _cf_k.subject_id, hr.id)`, and that expression is written again in each of the n join
conditions. So the join text grows with n squared, not n.

Byte facts, measured by importing `tl_core.confidentiality` with `is_module_record_type` forced true (the 12 module sources of a
bare checkout, not the RT-1 route and assign sources; not a test run). The plan check repeated this and got 15,253 for the bare
environment, not 18,685; the size ratios below reproduce, the absolute bytes do not, so treat the byte columns as unverified:

| Fact | Bytes |
|---|---|
| 14, 16, 18, 20, 22 rows | 11,379, 13,053, 14,795, 16,609, 18,685 |
| Average cost of a row, 14 to 22 | 913 (the 22nd row alone: 1,072; both from the unverified measurement above) |
| Join text (`_chain_sql` joins) of the 22-row statement | 13,662 of 18,685 (73%) |
| Same statement with alias prefix `_cf_` shortened to `c` | 16,837 (saves 1,848: reproduces, 616 alias uses; 22 x 22 + 6 x 22 x 3 characters) |
| Same, keeping a 2-character reserved prefix (`_c`) | saves 1,232 (616 uses x 2 characters); this is the figure to plan with |

At the pilot (P2-FORMS V3-P1) the statement was 11,066 bytes (the plan named 16 rows then; the exact count is unverified), so the rows since cost about 8,600 bytes (unverified: it rests on the 18,685 figure). A third hop would be
worse again. The cap is not to be raised (owner, 2026-12-19: no change to the cap, the test or confidentiality code outside a piece).

## Decision
Proposed, for the owner: **A now, then C**. A is a stopgap that restores about 1.2 KB (about one row) with no change of meaning. C
removes the cost of a row for good. B is the fallback if C is refused.

## Options
**A. Shorter aliases and a leaner chain.** Shorten the alias prefix to **two characters, kept reserved** (`_c`), and spell the final
`COALESCE` once. Do not drop the prefix: `_cf_` is what stops an outer alias being captured (`confidentiality.py:262`), so a
one-letter `c0a` could collide with a caller's alias. Corrected saving **about 1,232 bytes** (not 1,848), about one
row; the spare becomes about 1,579 bytes if the unverified base figure holds, so the 18,000 target is not claimed. Required test: no
caller alias that matches the reserved prefix can be captured, and a caller alias `c0a` still works (a no-clash test). Leave
`_cf_k` and `_cf_rr` as they are. Cost XS, one core file, filter unchanged (the equality tests must pass). It does not change the
n-squared growth: it buys one row, then the next piece is forced again.

**B. One derived table per hop.** Hop 1 becomes a single flat subselect that yields one `subject` column (`COALESCE` written once);
hop 2 joins on that column. The statement is then about linear in rows (estimate 5 to 6 KB at 22 rows; unverified). Cost M, one
core file, no schema change. Risk: SQLite cannot flatten a join subquery on the right of a `LEFT JOIN`, so the per-row form
(`hr.id = l.id`) may compute the hop for all records, the 86 s list read that V3-P1 removed. Needs the speed budget as the
acceptance test, and an SQLite 3.53 and 3.54 check (L-P2-TOOLS-CF1: "nested too deep").

**C. A stored subject column.** `cur_core_record` gets a derived `subject_id` (the record's direct subject, NULL when none),
written by the record projector from each module's declared subject column (`ModuleSpec` hook, replacing `SUBJECT_LINKS` rows).
Each hop is then one join on `cur_core_record`, whatever the module count: a new subject row costs 0 bytes. Cost L: a schema
column (additive, rebuilt by `just rebuild-projections`, no migration code per ADR-0034), a core interface, every module's
declaration, and a differential test. Owner gates: schema, core interface, confidentiality.

Considered and set aside: raising the cap (owner said no; it only moves the break); per-viewer composition (viewers differ only in
class lists, about 480 bytes); per-module composition (a list read must filter before `LIMIT`, so the check cannot be split into
statements; pruning the chain by the list's own record type would shrink one caller, not the general statement the test caps);
a temp table (a write in a read path, and dialect-specific).

## Piece spec outline (recommended path)
Two builder pieces, each with the owner's approval on its APPROVALS line (confidentiality path; C also schema and interface).
Both are `p` pieces with full review plus a security review; neither is a `t` ticket.
1. **HSQL-S1 (option A), wave 1, owner gate: confidentiality code.** Allowed paths: `confidentiality.py`,
   `test_hidden_sql_size.py` (add the headroom assertion and the no-clash test only; the cap and the four viewer cases are not
   touched), its report. First step: run the cap test on the RT-1 branch and record the real worst case. Acceptance: the worst
   case falls by at least 1,200 bytes; spare over 1,500; differential test, old versus new statement, over the five-reader walk on
   the demo project, both dialects; a no-clash test (caller alias `c0a`, and any alias matching the reserved prefix, is never
   captured); `tests/perf/test_budget.py` unchanged; sentinel plus 5 mutants (drop the type test, widen a class list, swap the
   exemption, drop the prefix, change the prefix to one character). Review: full plus security.
2. **HSQL-S2 (option C), after a spike, owner gates: schema, core interface, confidentiality.** First step is a spike that reads
   the record projector and writes up where `subject_id` is set and what changes when a subject column is edited (unverified
   here); S2 is written only after the owner reads it. Then: schema column, `ModuleSpec` subject declaration, the chain rewritten
   to two joins, every `SUBJECT_LINKS` row moved to its module. Acceptance: statement size constant within 100 bytes when a fake
   row is added (new test); old and new chains equal for every record of the full demo ledger and every viewer class;
   `rebuild-projections` reproduces `subject_id`; speed budget under 1 s; Postgres parity; `just pins` headroom line green.
   Review: full plus security review; walk files not loosened.
3. **Standing rule (process).** `just pins` prints a warning when headroom under the cap is below **2,500** bytes (about two rows at
   roughly 1,000 each by the unverified measurement, and rising; 1,500 would fire after one row and stays on today), so the next row is planned (see
   `docs/build-spec/process-v3.md`).

## Consequences
- Contracts changed: A none. C adds a column to `cur_core_record` and a `ModuleSpec` hook; `SUBJECT_LINKS` moves into modules.
- Tickets re-issued: none yet; the two pieces above are written once the owner picks.
- Gates affected: `test_hidden_sql_size` keeps its cap; a no-clash test is added with A and a row-independence test with C.

## Alternatives considered
| Option | Why not |
|---|---|
| Raise the 20,000 cap | Owner decision; moves the break by a few rows and keeps the n-squared growth |
| Per-viewer or per-module statements | Viewer changes about 480 bytes; a split breaks filter-before-LIMIT |
| Temp table of subjects | Write in a read path; dialect-specific SQL outside adapters |
