# HSQL-S2 spike: store what each record is about, once (ADR-0041 option C)

## For the owner: what this is, what I recommend, what you decide
Many records are hidden because of another record: a gas test because of its permit, a permit because of its work. Today one long
database query follows those connections through 22 module tables. It is capped at 20,000 characters and is at 18,783, so one more kind
of record fits and a second does not. In the spike I stored each record's connection in one small table instead. The query fell to
5,825 characters, stays that size when kinds are added, and gave the same answer for every record tested. Lists ran about three times
faster, but room to grow is the reason to do it, not speed. The price is a stored copy: if it is wrong, a hidden record can become
visible (guards in section 6). **I recommend building it, in two steps, and following longer connections in a third.** Please decide:
1. **Build it?** Yes means a new core table, a new line in each module's declaration, and a change to the code that hides records.
2. **If a record's stored connection is missing, hide it from everyone, administrators too?** I recommend yes: the error is then seen.
3. **Follow four connections instead of two, and hide a record if anything on its way is hidden?** I recommend yes, as its own step.
   It would later allow scan codes and assignments on the travelers of quality issues, which ADR-0051 forbids today.
4. **Rebuild every existing demo and test database once when this lands?** Without it, all their records are hidden.

Status: a throwaway prototype was built and measured, and nothing of it is committed. Base `9879e97b9`. No existing test, nor the cap,
was loosened. Terms: a *hop* is one connection followed; a *subject* is the record another one is about.

## 1. What sets each connection today
The 22 rows of `SUBJECT_LINKS`. "Fixed" means that no command changes it after the event shown (by reading code, not by a test).

| Record types | Column | Set by event | Changes later? |
|---|---|---|---|
| four requisition kinds | `for_record_id` | `Requisition.Raised` | fixed; the projector would accept it in `Requisition.Revised`, no command sends it |
| work order | `requisition_id` | `WorkOrder.Opened` | fixed |
| punch item, inspection | `source_id`, `subject_id` | `PunchItem.Raised`, `Inspection.Planned` | fixed |
| form submission | `subject_id` | `Submission.DraftSaved`, `.Submitted` | **yes**: each draft save, and the resubmission of a returned form |
| intake code, intake item | `context_id`, `code_id` | `IntakeCode.Issued`, `IntakeItem.Received` | fixed |
| scan code | `target_id` | `ScanCode.Issued` | fixed |
| scaffold | `for_record_id` | `Scaffold.Registered` (copied from the request) | fixed |
| scaffold inspection | `scaffold_id` | `Scaffold.Inspected`, **an event of the scaffold, not of the inspection** | fixed |
| permit, isolation, gas test | `for_record_id`, `point_record_id`, `permit_id` | `Permit.Requested`, `Isolation.Applied`, `GasTest.Recorded` | fixed |
| model, revision, scope, viewpoint | `document_id`, then `model_id` | `Model.Registered`, `ModelRevision.Added`, `Scope.Added`, `Viewpoint.Recorded` | fixed |
| traveler | `subject_id` | `Traveler.Created`, **after its gate inspections already name it** | fixed |
| assignment | `traveler_id` | `Assignment.Offered` | fixed |

- `core.Constraint` (`subject_id`, `Constraint.Raised`, fixed) is followed before the two hops, so a constraint gets three.
- Second subjects (`ALSO_SUBJECT_LINKS`): scope `document_id` and viewpoint `scope_document_id`, set by the same events, fixed.
- Child sources: thread `governing_item_id`, clock `item_id`; revision, rendition and review `document_id`; derived document
  `source_document_id`; processing job `derived_id`. Each is set by the record's first event (`...Defined`, `ResponseClock.Started`).

**Two traps.** (a) The traveler: gate inspections exist before the traveler's subject is known. Storing only the *direct* subject solves
it, because the chain is still followed at read time. Storing the final record would need a repair of every record behind it.
(b) The scaffold inspection: my first prototype updated only the record an event belongs to, and left the inspection of a restricted
scaffold **visible**. The demo has no scaffold inspection, so the demo comparison missed it; an existing test caught it.

## 2. Where it is stored, by whom, and when it fails
- **A side table** `cur_core_subject (id, subject_id)`, primary key `id`, one row per record. A column on `cur_core_record` is as small
  and as fast (section 3), but a rebuild of the record projector alone empties it, and the lake copies that table, so it would
  carry ids of hidden records. The lake copies tables from a fixed list, and the side table is not on it. No second index is needed.
- **Writer:** one core projector, registered after the module projectors and before the outbox. After an event it copies the
  module's own column for the event's record and for each record the payload names. Module projectors do not change, and no list of
  events is kept by hand: it looks at the event types that projectors of the declaring modules handle.
- **Declaration:** each module names its table and column in `ModuleSpec`; the core list goes. The prototype still reads the list.
- **Missing means hidden.** A record of a declaring type gets its row only when its module's row exists. The traveler is the one
  exception, declared as such: it starts with "no subject", as today.
- **Failure:** the projector runs in the transaction that writes the event. A planted failure refused the write on both databases, and
  event, record and subject counts were unchanged.
- **Rebuild:** rebuilt alone or with everything, the table came out the same on both databases (4,615 rows, 0 differences from the module
  columns). Rebuilding the record, inspection or submission projector alone leaves it untouched. It is therefore stale if a module
  projector's *logic* changes and only that one is rebuilt, so `rebuild --only X` must always include the subject projector.
- **Two subjects** (scope, viewpoint): unchanged in the prototype, about 340 bytes per row. A second column could absorb them later.

## 3. Measurements
Largest statement of the cap test, in bytes; the rows added are fake kinds of record. The variants of ways other than today and the
prototype leave out the "missing means hidden" test (about 47 bytes).

| Way | Hops | Today's rows | +1 | +5 | Whole-ledger form, today's rows |
|---|---|---|---|---|---|
| today | 2 | 18,783 | 19,847 | 24,503 | 14,661 |
| today | 3 | 38,326 | 41,200 | 53,896 | 25,144 |
| **prototype** | 2 | **5,825** | 5,825 | 5,825 | 6,016 |
| prototype | 3 / 4 / 6 | 5,955 / 6,102 / 6,447 | same | same | |
| option B, one joined table per hop | 2 / 3 | 9,132 / 10,939 | 9,286 / 11,170 | 9,902 / 12,094 | 9,311 / 11,135 |
| option B, tables stacked with `UNION ALL` | 2 / 3 | 9,350 / 11,266 | 9,518 / 11,518 | 10,190 / 12,526 | 9,529 / 11,462 |

A new *class source* still costs about 180 bytes and a child source 250 to 460; with 14,175 bytes spare that is dozens.

**Same answers.** Old and new statement, whole-ledger and per-row form, 0 differences in every run:

| World | Database | Records | Viewers | Comparisons |
|---|---|---|---|---|
| full demo | SQLite, rebuilt; Postgres, written live by the first version of the projector, then rebuilt | 4,615 | 6 | 55,380 each |
| equality-test world plus 3,000 random records in random chains | SQLite and Postgres | 3,119 | 8 | 49,904 each |

The demo alone is weak evidence: only 203 of its records are of a declaring type and 40 are hidden from a plain user.

**Speed** of the filter alone, median milliseconds as the client sees it: all records / a page of 1,000 / one record.

| Way | SQLite 4,615 | SQLite 40,119 | Postgres 4,615, sent as today | Postgres 40,119, sent as today | Postgres 40,119, kept prepared |
|---|---|---|---|---|---|
| today | 45 / 43 / 0.4 | 604 / 63 / 0.8 | 130 / 390 / 70 | 580 / 385 / 73 | 512 / 383 / 0.8 |
| **prototype, 2 hops** | 11 / 3 / 0.2 | 143 / 5 / 0.2 | 17 / 153 / 6 | 97 / 157 / 5 | 99 / 151 / 0.2 |
| prototype, 4 hops | 12 / 4 / 0.2 | 175 / 10 / 0.3 | 20 / 170 / 5 | 125 / 176 / 5 | 152 / 159 / 0.2 |
| option B, joined | 32 / 27 / 18 | 744 / 497 / 476 | 104 / 418 / 86 | 299 / 407 / 85 | 296 / 401 / 0.8 |
| option B, stacked | 11 / 4 / 0.5 | 248 / 68 / 38 | 65 / 351 / 52 | **over 15 s** / 5,496 / 70 | not run / 5,974 / 14 |

- The box was shared: read differences under about 30% as noise. A column on the record table was as fast as the side table.
- **PG4** (a planned separate fix that keeps long statements prepared on Postgres) takes the one-record read from about 70 to 0.8 ms without this work. What this
  work still buys after it: the bytes and headroom, further hops, the first call on each connection (74 to 4 ms), whole-ledger lists (about
  five times) and pages (about 2.5 times). Preparing does not help those two forms at 40,119 records, because their time is in the run.
- `EXPLAIN` on both: the per-row form reads the record, constraint and subject tables by key only; the whole-ledger form scans each once per hop.
- List screens, the 28 views of `tests/perf/test_budget.py` for two readers on SQLite: total 1,309 ms to 445 ms, slowest 82 ms to 45 ms,
  none slower, all 56 answers equal. The list screens were not timed on Postgres.
- Writing costs more: a full SQLite rebuild of 18,837 events went from about 10 to 16 s, roughly 0.3 ms per event, not tuned.
- A side finding on Postgres: its just-in-time compiler takes most of the page time (with it off: prototype 16 ms, today 138 ms).
  Turning it off for our connections is a separate, small decision; preparing does not avoid it.

## 4. More than two hops, and `quality.Issue`
- A third hop costs about 130 bytes and a fourth about 150; today a third costs 19,543 bytes and breaks the cap.
- Tested chain: scan code, inspection, traveler, issue (a punch item stood in), restricted document. With 2 hops the inspection, the
  assignment and the scan code read as visible; with 3 only the code does; with 4 all are hidden. Four hops cover ADR-0051 d5 to d7.
- **Following further is not automatically safer.** Today only the *last* record reached decides. In the random world, going from 2
  to 4 hops under that rule hid 703 more reader-record pairs and **showed 32 that were hidden**, because a restricted record in
  the middle no longer decided. With the rule "hidden if anything on the way is hidden", 1,865 more were hidden and none shown.
- That rule costs about 215 bytes more at 4 hops. The whole-ledger form took 197 ms on Postgres (40,119 records), but a page took 1.8 s
  with the just-in-time compiler on and 19 ms with it off, so step 3 needs that compiler decision first. On the demo neither rule changes an answer.
- `quality.Issue` today: 927 bytes for its row and 178 for a class of its own, which gives 19,888 of 20,000. With the prototype: 0
  and 178. The refusals in ADR-0051 d6 and d7 are code and would be lifted by their own piece, not by this one.

## 5. Option B as the fallback
No table and no copy that can go stale, but every added kind still costs bytes. The joined shape reads one record
in 476 ms on a 40,119-record SQLite file (0.8 ms today). The stacked shape was stopped after 30 s on Postgres, and so was the same stack
as a database view. I do not recommend either.

## 6. Risks and guards

| What goes wrong | Effect | Guard in the piece |
|---|---|---|
| no stored row (bug, or no rebuild) | hidden from everyone, seen in the spike (all 4,615 records before the rebuild) | a test that deletes a row, for each reader |
| **stale or wrong subject** | **a hidden record can show** (seen when planted) | the check below; a test that edits a draft's subject; the partial-rebuild rule |
| event of one record writes another's row (scaffold inspection) | shows it, or hides it from all | payload ids are followed; a test that makes one record of *every* declaring type by its real command |
| a module forgets to declare its column | visible, as today | the module kit already refuses this at load; a lint for hand-written modules |
| the subject's class is lowered or raised | none: classes are never copied, only connections | existing class-change tests |
| someone edits the database directly | can show a record; the same is true of the module tables today | the check below |

**The check:** one query per declaring type compares stored and declared connections. It should run after each rebuild, in the tests over
the demo, and on demand. **Existing databases** need the table and one rebuild (seconds on the demo; 66 s on Postgres). No migration code
(ADR-0034).

**Tests with the prototype on:** 2,601 passed, 226 failed and 6 errored in one SQLite run of 15 test paths. The 8 that read the old
statement's private parts must be rewritten. A probe tied all the others to test data written by hand, without the module's event or
past it: the fail-closed rule hides such records. None came from the projector. About 10 test files or helpers need real events; that
is the largest hidden cost. On Postgres 434 passed and 3 were skipped: old-against-new, traveler, register and scaffold tests.

## 7. The real pieces
| Step | Content | Touches | Size |
|---|---|---|---|
| S2a | table, projector, declarations, the check; **nothing reads it yet** | `schema/core/record.yaml` and generated files, `modules.py`, `projection/`, both rebuild functions, `module.py` of 9 modules, readers of `SUBJECT_LINKS` (kit, forms, quality, techreg, testkit, CLI) | L |
| S2b | the statement reads the table; missing means hidden | `confidentiality.py`, about 10 test files or helpers | M |
| S2c | four hops and the "anything on the way" rule | `confidentiality.py`, depth checks of forms, quality and techreg | S to M, separate decision |

S2a is safe to merge alone: the old statement stays in charge while the check proves the copy. Gates for each: owner approval (S2a schema
and core interface; S2b and S2c confidentiality), full review plus security review, equality on both databases, the speed budget, the
five-reader walks, mutants. S2b also needs a size test (a fake kind adds under 100 bytes).

**Not tested:** SQLite 3.54 (`dev/sqlite354.sh` would download an interpreter), the whole suite, the web client, concurrent writers.
Prototype patch, scripts and logs (scratch, not kept): `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/hsql/`.
