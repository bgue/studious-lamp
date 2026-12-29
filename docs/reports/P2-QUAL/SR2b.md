# P2-QUAL SR2b: route editions follow each other; a partial rebuild keeps the envelope

## Deviations
- `test_a_later_version_must_follow_the_version_held` published the same forms at the same versions and expected a
  refusal, which the spec now accepts. It now changes each title and still expects the refusal.
- The version check is in the function `tl ledger verify` shares with the rebuild, so `verify` reports it too.
- The check leaves out records of absent modules.

## What changed
- F1: the forms loader leaves a form alone when the newest, Published template of the same package has its version and
  content (format, fields, title, channels, numbering code, answer class, bound type; forms carry no kind data).
  A retired template that matches is refused by name. Changed content, a lower version, another origin: as before.
- F4: `replay` keeps a temporary copy of `cur_core_record` when `core_record` is not in the selection, and puts it
  back inside the same transaction. The closing check lists records whose version differs and exits 1.
- Runbook `docs/runbooks/record-subjects.md`: what `--only` keeps, and that a full rebuild repairs a damaged ledger.

## What a second edition meets (by reading; the walk test covers the first three)
- Analyse, submit, publish and adopt accept 1.1.0 and 1.2.0 over 1.0.0; the open NCR keeps its traveler and closes.
- Permit kinds and register item types loaders write nothing. No package loader for checklists.
- Deprecating or retiring an edition writes no template event: its templates stay Published.
- Unchanged templates keep `package_version` of the edition that first brought them.
- Drafts in `submission.py` pin their template id; an unchanged one stays the same id.

## Tests
- `quality/tests/test_issue_editions.py`: 1.0.0, 1.1.0, 1.2.0 and 1.0.0, 1.2.0 on one ledger; replay equals live.
- `schemareg/tests/test_forms_publish.py`: no template event, five kinds of changed content, retired not revived.
- `quality/tests/test_partial_rebuild.py`, `techreg/tests/test_rebuild_keeps_envelope.py`: the four `--only` cases,
  missing table, damaged ledger, stored body.

## Gates (at ec59ce67c)
- `just check`: pass.
- `just gate` forms, schemareg, quality, adapters, five CLI files: 1859 passed. kit 357, dev/tests 474, techreg 527.
- `just gate` tl-core tests, subject and proposal tests: 4990 passed, 10 skipped.
- `just gate-pg` forms, schemareg, quality, adapters: 2908 passed.
- Demo project ledger (4629 records, 18908 events): verify, partial and full rebuild report no difference.

## Mutants (sentinel killed; 5 of 5 killed)
- Sentinel: nothing left as it is. Content comparison always true; envelope restore skipped; retired guard removed;
  envelope kept even when its owner replays; stored body counted.

## Would move
Nothing: no schema, event, command, access word, baseline, pin or snapshot.

## Open points
- An edition that raises a form's version retires the earlier template. An open traveler whose route step names the
  earlier version then cannot fill it anew (read in `tl_mod_route/form_source.py`, not run). Shipped editions do not.

## After the review (orchestrator)
- F1 MD: naming `core_record` alone still lost statuses and versions. A selection that names it is now a rebuild of all; the runbook and
  the `just` example say so.
- F2 LO: `bound_record_type` joins the refused contents in the test.
- The stored body point was real (probe: the second body change without an index field was refused for good).
  `RecordBodyProjector` now moves the envelope's version; the version check counts the event. An older ledger: one full rebuild.
- Gates: `gate-pg` on the changed tests and `tests/extypes` 461; adapters, core, extypes, property, archive, settings 5920;
  dev MCP rebuild 8; API and CLI files 109; dev/tests 474; `just check` 0.
