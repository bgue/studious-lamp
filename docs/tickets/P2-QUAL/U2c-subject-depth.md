# U2c: no record sits further from its root than the hidden rule follows   kind: piece   review: full (security)
Branch `p2/qual-u2a-route-rules` (on top of U2a; both merge together), worktree `/home/user/wt/qual-u2a`.
Source: security review of U2a, part B, with running proofs in `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/u2a-sec/`
(`proof_b.py`, `proof_b2.py`, `proof_models.py`, `proof_scope.py`). Read them first: they are the failing cases.

## The leak (in the product before U2a)
The hidden statement follows a record's subject twice. Commands accept longer chains, and then the record in the middle, which has no class,
governs. With a restricted root: gas test -> permit -> punch item or inspection -> root is readable by anyone, readings included; so is an
intake item with its answers, a scan code, a permit about an inspection of a punch item. Also: the statement joins a **constraint** only as
the record under test, never after a hop, so anything about a constraint is readable; and `ALSO_SUBJECT_LINKS` (a model scope's own document)
is not followed after a hop.

## The rule: one core function
`tl_core/subject_chain.py`, built on `named_subject`:
- `named_subject` also answers for a `core.Constraint`: `cur_core_constraint.subject_id` (review F1).
- `chain_depth(conn, record_id) -> int`: hops from the record to the last one it names, counted to 4 at most. A `route.Traveler` that is not
  long is 0 (its class is copied, it is a source of its own; ADR-0040 d27, register S3). A chain that passes a constraint, or a record with
  an `ALSO_SUBJECT_LINKS` second subject that is set, answers the maximum, because the statement does not follow those after a hop.
- `require_depth(conn, target_id, *, room: int, refuse)`: refuse when `chain_depth(target) > room`. The statement and its tables are not changed.
Room, by writer (2 hops in all, less one for each kind of record that hangs on the new one):
| Writer | room | Why |
|---|---|---|
| `RequestPermit.for_record_id`, `IssueIntakeCode.context_id` | 0 | a gas test hangs on the permit, an item on the code |
| `ApplyIsolation.point_record_id`, `qr` issue and rotate, `PlanInspection` subject, form draft and submit subject | 1 | nothing hangs deeper without its own check |
The class of the root does not matter: a root can be restricted later. A target with an empty subject column is depth 0 and stays allowed.
Any other command that writes a `SUBJECT_LINKS` column: list it with file:line and either prove that its targets cannot be too deep or add the
same check. A link column that a command can change **after** creation can lengthen a chain that was accepted: list each, and where one exists
(for example a model that gets its document later) count that type as if the link were set.
`forms/subject_depth.py` (`chain_hops`) and quality's `require_short_chain` delegate to the core function; their error texts stay.
U2a's `is_long_traveler` guards stay with their texts where a traveler is the target; they run first.
`RecordGasTest` is never refused by this rule: it is a safety act. A gas test on an old, too deep permit is still recorded.

## Texts (422, after the readable check, nothing written; a hidden id still answers `no record with that id`)
permit: "a permit cannot name that record" | isolation: "an isolation cannot name that record" | intake code: "an intake code cannot be issued on that record" |
scan code: "a scan code cannot be issued on that record" | inspection and form: their existing texts.

## Lint
`techreg/tests/test_depth_lint.py` `EDGES` says permits, isolations and intake codes name nothing. Correct every row to what the commands accept
after this piece, so the lint would have failed before it. `core.Constraint` gets a row if the lint can express it; otherwise one test of its own.

## Tests (`tests/confidentiality/test_subject_depth.py`, both databases)
1. Each proof as a test: the chain is refused with its text, for X = punch item, inspection, constraint, viewpoint, scope with its own document.
2. The longest allowed chain of each writer is accepted, and with its root restricted the last record is hidden from a plain user on: by id, list,
   count, search, feed, events, and its module's own routes; compared with a never-made id.
3. A record written before this piece (append the events directly, as the testkit does): `RecordGasTest` still works. Mark it as the known limit.
4. Existing suites of the modules pass. A test, seed or demo that uses a now refused link: do not weaken the rule; report it with file:line, and
   change the test's target to an allowed one only where the link was incidental.
Mutants: sentinel (`require_depth` never refuses) and: room 1 for permits; constraint counted as 0; second document ignored; traveler counted by its subject; qr rotate unguarded.

## Docs
`docs/adr/0016*` gets a dated note (not a new decision): the hop limit is held at write by `subject_chain.require_depth`; what is refused; rows written before stay
readable until the hop engine follows more hops. `docs/build-spec/DEFERRED.md`: a row for that, and one for "permits about a punch item or an inspection
are refused until then". `docs/runbooks/` page of permits: one line. The comment beside `quality.Inspection` and `qr.ScanCode` in `SUBJECT_LINKS` states the rule now.

## Allowed paths
`tl_core/subject_chain.py`, comments only in `tl_core/confidentiality.py`; `{permits,qr,forms,quality}/src/**` (guards and `errors.py`), and `assign`, `route`, `requisitions`,
`scaffold`, `models` command handlers only if a missing check is found there (never the viewer code); the tests of these modules and techreg's lint test;
`tests/confidentiality/`, `tests/services/test_long_traveler_guards.py`; the docs above; `docs/reports/P2-QUAL/U2c.md` (60 lines at most).
## Gates
`just check`; `just gate` for each touched module, `tests/confidentiality`, `tests/services`, `tests/kit`; `just gate-pg` of the new test files. Dev demos are run by the orchestrator.
## Stop (report)
The rule breaks a real flow of a demo or seed; a chain is found that no write check can stop; a schema or `SUBJECT_LINKS` change seems needed.

## Fix round 1 (security review of 2cd1fe04d; proofs in the scratchpad, `u2c-sec2/`)
- **F1 HI** `tl_core/constraints/handlers.py:438`: a constraint on a constraint, and on a model scope or viewpoint with its own document, is readable when the root is restricted.
  After the `OWN_CLASS_TYPES` check: `require_depth(conn, subject_id, room=2, ...)`, `ConstraintRuleError("a constraint cannot name that record")`, 422, after the readable
  check, nothing written. Any other way to raise a constraint (nested, stop-work, requisition, import, agent proposal) goes through the same line or gets it. Tests: the
  three refusals with text and event count; a depth-2 target (gas test, inspection of a punch item, plain viewpoint) accepted, then hidden with its root and equal to a
  never-made id. Mutant: room 4. Correct the ADR-0016 note and the report: they name one open chain, and it is closed now.
- **F2 MD** `quality/handlers/inspection.py:312`: a FAILED answer on an old, too deep inspection is refused while a pass is accepted. A failed result is a safety fact and
  is never refused by this rule. Take the check out there; its test records the failure and the punch item. Known limit beside `RecordGasTest`. The check on
  `ReinspectInspection` stays.
- **F3 MD** False refusals. A chain that ends at a record of a type that **no confidential source classes** (IWP, CWP, a tag) has nothing to hide. `chain_depth` answers 0
  when the last record's type is in no `confidential_sources()` row, read at call time. The constraint, second-document and submission cases stay as they are, and
  so does a chain cut off by the count limit. The line "the class of the root does not matter" now means: the class **value** does not matter, the type does. This holds
  for every writer, forms and inspections too; list each existing test that flips and why nothing can leak there.
  Tests: a permit about a punch item, an inspection and a work order whose root is an IWP, a CWP or a tag is accepted; with a letter as the root it is refused, also while the
  letter is unrestricted. A pin of the types at the end of chains that have no source, with the text "a type that gains a source makes old chains readable: see ADR-0016".
  Correct the DEFERRED row and the runbook line: only a permit whose chain ends at a record that can be restricted is refused.
- **F4 LO** `tests/confidentiality` in full, green, at the new head.
Added allowed paths: `packages/tl-core/src/tl_core/constraints/{handlers,errors}.py` (or where the error lives) and the constraint tests of tl-core.
