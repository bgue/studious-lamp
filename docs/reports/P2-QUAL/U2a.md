# P2-QUAL U2a: hop rules for a traveler whose subject names a subject (done; one open path named under Blocked)

Code at `d2d250d7b`. No deviation from Allowed paths. `SUBJECT_LINKS`, `ALSO_SUBJECT_LINKS`, `_HOPS`, the hidden
statement, `tl_core/modules.py`, permissions snapshot and baselines are unchanged. d3 and d4 are not built (cut).

## Built
- `tl_core/subject_chain.py`: `link_rows`, `named_subject`, `is_long_traveler`.
- d5: the gate inspection of a long traveler names the root; `for_iwp_id` keeps its old value, now passed explicitly
  (left out, `PlanInspection` would have set it to the root).
- Depth rule in `CreateTraveler`; d6, d7 and the permit, isolation and intake code refusals, each after the readable check.
- `qr` refusal is in `_issue`, so rotate is refused too.

Note for U1a: it lifts the `SUBJECT_LINKS` refusal in `tl_core/modules.py` for `quality.Issue` only, in the merge that
adds its row. Until then no production traveler is long.

## Tests
`tests/services/test_long_traveler_guards.py`, 10 tests on each adapter, with a demo module and a patched `link_rows`.
These are write refusals, not a visibility walk (the walk with the real row is U1a's).

## Gates
- `just check`: exit 0.
- `just gate`, one run per directory: new file 10 passed; route 271; assign 67; qr 95; forms 505; permits 634.
- `just gate-pg` of the new file: 20 passed (both adapters).
- Not run: full suite, `just pins`, `tests/confidentiality` (RT-1 walk), quality module tests, `gate-pg` of modules.

## Mutants (on `d2d250d7b`, new file, SQLite, each restored)
- Sentinel (`is_long_traveler` returns False): killed, 7 failed.
- 5/5 killed: offer guard removed (1 failed); evidence drops the NULL case (1); gate inspection always names the
  traveler (1); depth rule removed (1); one hop only (7).

## Blocked: open paths the spec does not cover (named, no rule guessed; by reading only, no test)
The rows above guard travelers. The same three hops exist through any other record that names a subject and has no
class of its own (punch item and inspection today, `quality.Issue` once U1a adds its row):
1. Gas test, permit, that record: `RequestPermit` accepts it (`permits/handlers/permit.py`, `for_record_id`).
2. Intake item, intake code, that record: `IssueIntakeCode` accepts it (`forms/handlers/intake.py`, `context_id`).
3. Scan code, permit, that record: `qr.issue` accepts the permit (`qr/service.py`, `_issue`).

In each, the hidden statement stops at that record, so the class of its subject is not asked. Question: does a
piece before U1a's merge refuse these by the same depth test (`forms/subject_depth.chain_hops` already does it for
submissions), or does the hop engine change (HSQL-S2)?

Also: the guards look at the data when the act is made. If a subject's link column could be set after a traveler,
code or assignment exists, nothing re-checks. No command in this piece does that.
