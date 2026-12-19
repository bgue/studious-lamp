# ADR-0041 — Headroom for the hidden-record SQL statement: how to stop each subject row costing a byte-cap breach

Status: proposed
Date: 2026-12-19
Deciders: process-design session (drafts); the owner decides (core confidentiality code and, for option C, schema: owner gate)
Brief sections: §25.5 (human gates); ADR-0016 (class filters); ADR-0034 (no migration code before first deployment)

## Context
`tl_core.confidentiality.hidden_sql` builds the per-row "is this record hidden" statement. `packages/tl-core/tests/test_hidden_sql_size.py`
caps it at `STATEMENT_CAP = 20_000` bytes. After P2-RT1-S8 the worst case (`user:treyes`, level 1) is 19,653 bytes: 347 spare
(`docs/reports/P2-RT1/S8.md`; DEFERRED row "before the next `SUBJECT_LINKS` row"). `SUBJECT_LINKS` has 22 rows. The next module that
adds a subject row breaks the cap and forces an unplanned piece, as RT-1 S8 did.

Why a row is expensive (read from `_chain_sql`, `_hop_alias`; `_HOPS = 2`). Each hop is one flat `LEFT JOIN` per row. Hop 2 joins on
`COALESCE(<every subject column of hop 1>, _cf_k.subject_id, hr.id)`, and that expression is written again in each of the n join
conditions. So the join text grows with n squared, not n.

Byte facts, measured by importing `tl_core.confidentiality` with `is_module_record_type` forced true (the 12 module sources of a
bare checkout, not the RT-1 route and assign sources; not a test run, and about 970 bytes under the 19,653 figure):

| Fact | Bytes |
|---|---|
| 14, 16, 18, 20, 22 rows | 11,379, 13,053, 14,795, 16,609, 18,685 |
| Average cost of a row, 14 to 22 | 913 (the 22nd row alone: 1,072) |
| Join text (`_chain_sql` joins) of the 22-row statement | 13,662 of 18,685 (73%) |
| Same statement with alias prefix `_cf_` shortened to `c` | 16,837 (saves 1,848, about two rows) |

At the pilot (P2-FORMS V3-P1) the statement was 11,066 bytes (the plan named 16 rows then; the exact count is unverified), so the rows since cost about 8,600 bytes. A third hop would be
worse again. The cap is not to be raised (owner, 2026-12-19: no change to the cap, the test or confidentiality code outside a piece).

## Decision
Proposed, for the owner: **A now, then C**. A is a stopgap that restores about 1.8 KB (two rows) with no change of meaning. C
removes the cost of a row for good. B is the fallback if C is refused.

## Options
**A. Shorter aliases and a leaner chain.** One-letter prefix, drop the `_cf_` guard where the alias cannot clash, spell the final
`COALESCE` once. Measured above: about 1,850 bytes. Cost XS, one core file, filter unchanged (the equality tests must pass).
Does not change the n-squared growth: it buys two rows, then the next piece is forced again.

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
1. **HSQL-S1 (option A).** Allowed paths: `confidentiality.py`, `test_hidden_sql_size.py` (add the headroom assertion only),
   its report. Acceptance: all four viewer cases of `test_hidden_sql_size` at or under 18,000; differential test old versus new
   statement over the five-reader walk on the demo project, both dialects; `tests/perf/test_budget.py` unchanged; sentinel plus 5
   mutants (drop the type test, widen a class list, swap the exemption). Review: full plus security.
2. **HSQL-S2 (option C).** First step is a spike that reads the record projector and writes up where `subject_id` is set and what
   changes when a subject column is edited (unverified here). Then: schema column, `ModuleSpec` subject declaration, the chain
   rewritten to two joins, every `SUBJECT_LINKS` row moved to its module. Acceptance: statement size constant within 100 bytes when
   a fake row is added (new test); old and new chains equal for every record of the full demo ledger and every viewer class;
   `rebuild-projections` reproduces `subject_id`; speed budget under 1 s; Postgres parity; `just pins` headroom line green.
   Review: full plus security review; walk files not loosened.
3. **Standing rule (process).** `just pins` prints a warning when headroom under the cap is below 1,500 bytes, so the next row is
   planned (see `docs/build-spec/process-v3.md`).

## Consequences
- Contracts changed: A none. C adds a column to `cur_core_record` and a `ModuleSpec` hook; `SUBJECT_LINKS` moves into modules.
- Tickets re-issued: none yet; the two pieces above are written once the owner picks.
- Gates affected: `test_hidden_sql_size` keeps its cap; a row-independence test is added with C.

## Alternatives considered
| Option | Why not |
|---|---|
| Raise the 20,000 cap | Owner decision; moves the break by a few rows and keeps the n-squared growth |
| Per-viewer or per-module statements | Viewer changes about 480 bytes; a split breaks filter-before-LIMIT |
| Temp table of subjects | Write in a read path; dialect-specific SQL outside adapters |
