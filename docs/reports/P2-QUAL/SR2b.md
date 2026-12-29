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
- F4: `replay` keeps a temporary copy of `cur_core_record` when `core_record` is not selected, and puts it
  back in the same transaction. The closing check lists records whose version differs and exits 1.

## What a second edition meets (by reading; the walk test covers the first three)
- Analyse, submit, publish and adopt accept 1.1.0 and 1.2.0 over 1.0.0; the open NCR keeps its traveler and closes.
- Deprecating or retiring an edition writes no template event: its templates stay Published.
- Unchanged templates keep their id and the `package_version` of the edition that first brought them.

## Tests
- `quality/tests/test_issue_editions.py`: 1.0.0, 1.1.0, 1.2.0 and 1.0.0, 1.2.0 on one ledger; replay equals live.
- `schemareg/tests/test_forms_publish.py`: no template event, five kinds of changed content, retired not revived.
- `quality/tests/test_partial_rebuild.py`, `techreg/tests/test_rebuild_keeps_envelope.py`: the four `--only` cases,
  missing table, damaged ledger. `tests/extypes/test_body_store.py`: stored body.

## Gates (at ec59ce67c)
- `just check`: pass.
- `just gate` forms, schemareg, quality, adapters, five CLI files: 1859 passed. kit 357, dev/tests 474, techreg 527.
- `just gate` tl-core, subject, proposals: 4990 passed, 10 skipped. `just gate-pg` forms, schemareg, quality, adapters: 2908.
- Demo project ledger (4629 records, 18908 events): verify, partial and full rebuild report no difference.

## Mutants (sentinel killed; 5 of 5 killed)
- Sentinel: nothing left as it is. Content comparison always true; envelope restore skipped; retired guard removed;
  envelope kept even when its owner replays.

## Would move
Nothing: no schema, event, command, access word, baseline, pin or snapshot.

## Open points
- An edition that raises a form's version retires the earlier template. An open traveler whose route step names the
  earlier version then cannot fill it anew (read in `tl_mod_route/form_source.py`, not run). Shipped editions do not.

## After the reviews (orchestrator; reviewed)
- `core_record` alone still lost statuses and versions, and `pset_values` alone brought removed values back. A selection that names one of
  them is now a rebuild of all; the runbooks say so.
- Outside the spec: a stored body without an index change left the envelope a version behind, so the record refused every later change.
  `RecordBodyProjector` now moves the version. An older ledger: one full rebuild.
- Gates: `gate-pg` changed tests and `tests/extypes` 461; adapters, core, extypes, property, archive, settings 5920; dev MCP rebuild 8;
  API and CLI files 109; dev/tests 474; `just check` 0.
