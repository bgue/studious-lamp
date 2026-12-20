# P2-PROCESS-V3-HSQL-S1 — hidden-record statement headroom, option A (shorter hop aliases)

Status: ready (2026-12-19)
kind: piece
tier: builder
review: full plus security (confidentiality code); owner gate afterwards
Depends on: none (cut from `p2/rt1`)
Branch: `p2/hsql-s1`
Worktree: `/home/user/wt/hsql-s1`
Approver: the repository owner accepted this piece on 2026-12-19 (ADR-0041 option A).

## Goal
The per-row hidden-record statement is 19,653 bytes against a 20,000 cap (347 spare, under one `SUBJECT_LINKS` row). Buy back
about one row without changing what is hidden: shorten the hop aliases from `_cf_<hop><base36>` to `_c<hop><base36>`, which
keeps a 2-character reserved prefix (`_c`) so an alias can never meet a caller's alias, and prove it with a no-clash test.

## Built facts
- `_hop_alias(hop, number)` in `confidentiality.py` is the only place hop aliases are made; `_chain_sql` and `_staged_chain_sql`
  call it. Each alias is written about `len(links)` times in each hop's `COALESCE` (616 uses at 22 rows).
- The other chain names (`_cf_k`, `_cf_rr`, `_cf_h<n>`, `_cf_chain`) stay as they are. A hop alias has a digit after `_c`, the
  others have `f`, so none of them can be equal.
- The cap (`STATEMENT_CAP = 20_000`) and the four viewer cases in `test_hidden_sql_size.py` are not changed.

## Build
1. Measure first, from the code: the four statement sizes, the cap, the headroom, the `SUBJECT_LINKS` count, bytes per added row.
2. `_hop_alias` returns `_c{hop}{row}`; update its docstring and the `_Chain` docstring (`_c`-prefixed). No filter, part or
   class list is touched.
3. New test file `packages/tl-core/tests/test_hidden_sql_alias_clash.py`: over every `SUBJECT_LINKS` row and both hops (the
   builder forced to take every row), no duplicate hop alias; every alias of the chain starts with `_c`; no alias equals a table
   or column name of the statement or the outer aliases `hr` and `l`; a caller condition naming `c0a` is not captured (no
   `c0a` alias exists). Also an assertion that the headroom is strictly more than the one measured before (a floor, not the cap).
4. Re-measure; report headroom in bytes and rows. If the saving is under 800 bytes: stop and write a proposal.

## Allowed paths
`packages/tl-core/src/tl_core/confidentiality.py` (the alias function and two docstrings), the new test file,
`docs/tickets/P2-PROCESS-V3/HSQL-S1.md`, `docs/reports/P2-PROCESS-V3/HSQL-S1.md`.

## Acceptance
- Saving at least 800 bytes (expected 1,232); headroom strictly larger.
- `just gate tests/confidentiality packages/tl-core/tests` green on SQLite (old-versus-new statement equality, five readers);
  `just pins` green. No Postgres run, no whole suite.
- Mutants: sentinel plus the three targeted ones (drop the prefix, reuse an alias, remove the no-clash check) reported.
