# P2-HSQL B: the hidden statement reads the stored subject   kind: piece   review: full + security

**Goal.** `hidden_sql` follows `cur_core_subject` twice in place of 22 tables twice. Same answers for every record and reader. A record on the way that has no stored row hides the record
from **everyone**, administrators and named persons too (the `system` viewer reads everything, as today).

## Build
1. `confidentiality.py`: `_chain_sql` and `_staged_chain_sql` as in the prototype: the constraint row, then `_HOPS` lookups by primary key; `lost` is the id read by the last lookup,
   NULL when a row is missing at any hop, and its part comes first in the `WHERE`: `rid IS NOT NULL AND lost IS NULL` (as in the prototype; without the first half a record
   whose subject is no record, readable today, would be hidden, F9). `_HOPS` stays 2; a constraint is still followed before the hops. `_hop_alias` and its base-36 names go if nothing
   needs them; the reserved prefix `_c` stays. `ALSO_SUBJECT_LINKS`, the class sources, the draft rule and the own-class rule are not changed.
   A viewer for whom there are no parts today (no confidential source installed) must still be refused a record without a row.
2. Module text and ADR-0016: how the subject is followed, and "no row: hidden from everyone". ADR-0041: status "option C built", the measured size.
3. Test data is ready before this piece (B0). A test that still fails for a hand-written row gets B0's helper; the report names it.
4. `dev/tools/hidden_sql_headroom.py` and `just pins` keep working: they measure the new statement.

## Tests
- **Equality.** The old builder that the tests keep as the oracle against the new statement: whole-ledger and per-row form, every reader class, on the full demo ledger, the equality world, and
  3,000 random records in random chains with constraints, travelers, second subjects, drafts, NULL and dangling subjects. 0 differences, both databases. One allowed difference: a record of a type whose module is not installed is now hidden from everyone (T, F1): shown by its own test.
- **No row.** For each reader: a record without its row; its subject without one; the subject's subject without one. Hidden in the statement, in `is_hidden`, `hidden_among`, `visible_rows`,
  events, feed, files and links. A write that names it answers "no record".
- **Stale.** The check of piece T finds a stored subject that differs. A draft's subject changed to a restricted record hides the draft from others in the same transaction.
- **Size.** Ten fake kinds with a subject add 0 bytes. The largest statement is under 7,000 bytes; `test_the_alias_saving_keeps_headroom` is green with its number as it is.
- Speed: `tests/perf/test_budget.py` unchanged and green. Time a one-record read, a page of 1,000 and the whole ledger on both databases before and after, and once with
  Postgres `jit` off (`docs/reports/P2-TOOLS/PG5.md` asks for it).
- Mutants, nine: `lost` dropped; its `rid IS NOT NULL` dropped; `lost` after an `AND` with a source; one hop; the constraint not followed; the second hop reading the first id; `NOT IN` over a NULL; the draft part dropped;
  the per-row form joined without its key.

## Allowed paths
`packages/tl-core/src/tl_core/{confidentiality.py,subject_chain.py}` (its text); tests and test helpers named in 3 (`packages/*/tests/**`, `packages/tl-modules/*/tests/**` without `models`,
`tests/**`, `packages/tl-testkit/src/**`); `dev/tools/hidden_sql_headroom.py`; ADR-0016, ADR-0041; `docs/reports/P2-HSQL/B.md` (60 lines at most).
## Gates
`just check`; `just gate` of every module's tests, tl-core, tl-api, tl-mcp, tl-web, tests/confidentiality, tests/kit, tests/services, tests/perf, tests/reports, tests/query, tests/integration, tl-cli, tl-tui, tl-lake;
`just sqlite354`; `just pins`;
`just gate-pg` of tests/confidentiality, tests/kit, tests/services, quality, permits, forms, route, scaffold. The orchestrator says which run on the box and which on the hosted run.

## Fix round 1 (review of 2026-12-27; no record readable now that the old statement hid)
Allowed paths grow by `projection/subject.py` (the check only), `docs/runbooks/record-subjects.md`, `docs/build-spec/DEFERRED.md`.
1. **The end of the chain needs a row too** (deviation 1 undone; the owner's rule is "a missing stored connection hides from everyone"). One more lookup by the id that governs; `lost` is its
   id; the condition stays `rid IS NOT NULL AND lost IS NULL`. One lookup is enough: a row missing earlier leaves the final id at that same record. `_HOPS` stays 2 and the last lookup's
   `subject_id` is never followed.
2. **F1.** A record of type `core.Constraint` without its `cur_core_constraint` row is hidden from everyone (today it falls back to itself). `subject_drift` names it, with a text that says a full
   rebuild is needed. A constraint's own `cur_core_subject` row stays outside the statement; docstring and ADR-0016 say so for that row only.
3. **F2, F3, F4: the runbook** says what is true now. Before anything reads the database: stop the server, `tl lake sync` and the webhook dispatcher; `init`; the full rebuild. Until the rebuild every
   record is hidden from everyone. If a lake sync ran in between, `tl lake rebuild --yes` after it (records do not come back by themselves; ticket L); webhook events judged in between are not sent
   again. A type that gains or changes a link: the `--only core_subject` rebuild comes before the new release serves anyone; until then the records of that type are readable without the new link.
4. **F7.** The two DEFERRED rows about `_hop_alias` go; a row about `awp/tests/test_cwp.py:390` (leaves `SCHEDULE_BASE["actor"]` changed, so two schedule tests fail when both directories run in one session) comes.
5. Random equality worlds also hold self and circular subjects and a constraint about a constraint.
6. Two more mutants: the last lookup dropped; the constraint condition dropped.
Gates again: `just check`; tl-core; tests/confidentiality on both databases (halves); tests/kit; tests/property; tests/perf; `just pins`; the lake and CLI tests that read the check's text.
