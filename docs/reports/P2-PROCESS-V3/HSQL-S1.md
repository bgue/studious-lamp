# Report — P2-PROCESS-V3-HSQL-S1 (hidden-record statement headroom, ADR-0041 option A)

Branch `p2/hsql-s1` (from `p2/rt1` @5bfa60ed5). Spec `docs/tickets/P2-PROCESS-V3/HSQL-S1.md`. Code commit: see `git log -2`.

## Deviations
None. Touched: `tl_core/confidentiality.py` (one return line and two docstrings), one new test file, the spec, this report.
The cap (`STATEMENT_CAP = 20_000`) and `test_hidden_sql_size.py` are not touched. No dependency, no schema.

## Measured before (from the code: `dev/tools/hidden_sql_headroom.py`, the cap test's own call)
`SUBJECT_LINKS` rows: 22, all 22 installed (all 12+ module sources of this tree). Cap 20,000.
| viewer (account, level) | bytes |
|---|---|
| `''`, 0 | 18,694 |
| `''`, 1 | 18,904 |
| `user:treyes`, 0 | 19,443 |
| `user:treyes`, 1 (largest) | 19,653 |
Headroom 347 bytes. Bytes per added row (fake rows 23 to 26 added to the builder): 911, 937, 963, 989 (grows with n). So the
spare held 0 rows. The ADR's 19,653 reproduces; its 18,685 and 15,253 were bare-checkout figures (this tree has the RT-1 sources).

## Change
`_hop_alias(hop, number)`: `_cf_<hop><base36>` -> `_c<hop><base36>`. The reserved prefix is `_c`; a hop alias has a digit after
it, `_cf_k`, `_cf_rr`, `_cf_h<n>`, `_cf_chain` have `f`, so no two chain names can be equal and none is a bare `c0a`.
No filter, part, class list or join order changed; only alias text.

## Measured after
| viewer | bytes | saved |
|---|---|---|
| `''`, 0 | 17,462 | 1,232 |
| `''`, 1 | 17,672 | 1,232 |
| `user:treyes`, 0 | 18,211 | 1,232 |
| `user:treyes`, 1 (largest) | 18,421 | 1,232 |
Saving 1,232 = 616 alias uses x 2 characters, exactly the ADR's figure (over the 800 floor). Headroom 347 -> **1,579 bytes**.
Next row costs 809 then 831 then 853: headroom is now **1 row** (was 0); a second row needs 1,640. `just pins` prints
`hidden-sql headroom: 1579 bytes` and `WARN headroom 1579 < 2500` (the warn stays on, by design of the 2,500 rule).
The ADR's 18,000 target is not reached (18,421); not claimed. Option C is still the lasting fix.

## Tests added (`packages/tl-core/tests/test_hidden_sql_alias_clash.py`, 6 cases, no ledger)
Builder forced to take every `SUBJECT_LINKS` row (`is_module_record_type` patched true), both the inline chain and the staged
whole-ledger chain: hop aliases unique (also over 2,000 rows, base 36 past one digit); each starts `_c` plus a digit; no
duplicate alias in the statement; no alias equals a table, column, `hr`, `l`, `r`, `d`, `id`, `type`, `subject_id`, `subj`,
`rid`, `rtype`; a caller condition `hr.id = c0a.id` is the only `c0a` in the statement; worst-case size at most 18,500
(spare at least 1,500, per the ADR acceptance).

## Equality and gates
- `just check`: green.
- `TL_GATE_PART_CAP=7200 just gate tests/confidentiality packages/tl-core/tests` (SQLite; contains the old-versus-new statement
  equality over five readers, `test_hidden_sql_equal_old.py`, `test_paths_equal_old.py`, the nesting test, the size test):
  `part 1: exit 0, 3407 passed, 4 skipped, 4 xfailed in 1416.54s`, `gate: PASS`. Summary in `.gate/summary.txt`.
- `just pins`: `241 passed`, exit 0, 133 s. Postgres not run, whole suite not run (not asked; alias text only).
- Hidden-equals-missing: the equality tests compare ids hidden by the old builder with the new, unchanged and passing.

## Mutation
Sentinel (alias ignores the hop, `_c<row>`): killed by `test_hop_aliases_are_unique_and_reserved`.
Drop the prefix (`c<hop><row>`): killed by `..._unique_and_reserved`.
Reuse an alias (rows mod 20): killed by `..._unique_and_reserved` and `test_a_statement_over_every_hop_has_no_duplicate_alias`.
Alias equal to outer `hr` (the no-clash check's case): killed by `..._unique_and_reserved`, `..._no_duplicate_alias`,
`test_no_alias_is_a_table_or_column_name`. 4 of 4 killed; no survivor, no redundant line found.

## Blocked
Nothing.
