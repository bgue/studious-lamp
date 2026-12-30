# P2-COMPLETIONS S4b — the subsystem page, the offered acts, the evidence list

## Deviations
- Size: 223 raw lines added in `src` against a stop of 170. Without blank lines, docstrings, comments
  and imports it is about 160 (`sections.py` 128). The caller decides whether that passes.
- Evidence list: about 7 lines of logic in `tl-web`, 14 raw added lines (ruff wraps the signature)
  against a limit of 12. Built.
- `just gate` with the spec's path order fails at collection: `tests/kit` before
  `packages/tl-modules/techreg/tests` makes `tests` the wrong package (16 import errors, no code of
  this piece). Run with the techreg path first.
- `just gate-changed` not run (told not to).
- All edits are in the allowed paths. No pin file, baseline, permission snapshot or TUI snapshot changed.

## What was built
- `kit/offers.py`: an act of a record type without states is offered.
- Completions: `system_actions` (a system is offered none); `sections.py` with `tags`, `before-mc`
  (from `holds.checks_of` only) and `certificate`; the three `offers` exemptions removed.
- `holds.py`: `finished`, `signed_steps` and `LABELS` are public so the page shares them.
- Web: on a `completions.System` traveler the evidence list and the post take only sheets about the
  subsystem or its traveler.
- Docs: one sentence in `module-kit.md`; the page in `docs/modules/completions/README.md`.
- A table with no row is left out (as techreg does). Tag numbers, classes and item keys are made
  plain before they go in a cell.

## Tests
- `test_page.py` (statuses, caps, checks, signature and changes, statement count for 3 and 60
  members, offers on web and terminal, evidence list on a real subsystem).
- `test_holds.py`: over S4a's cases the page says `blocked` exactly when the signature is held.
- `tests/confidentiality/test_completions_page.py`: API, web, `tl`, terminal client as viewer, user,
  document controller, admin and agent (no web session), with a `ConfidentialSource` on tags.
- `test_s3_offers.py`, `test_web_record_evidence.py`.

## Commands
- `just check`: pass (event schema baseline reported stale, not from this piece).
- `just gate` (spec paths, techreg first): 1897 passed, PASS.
- `just gate-pg packages/tl-modules/completions/tests`: 363 passed, PASS.
- `just pins`: 254 passed, PASS; hidden-SQL headroom 13538 bytes.

## Mutants
| Mutant | Result |
|---|---|
| sentinel: no section for any record | killed (16 tests) |
| offer to kind `system` | killed |
| `before-mc` as the reader, every lowest-viewer use in `holds._assess` | killed |
| no class filter on removed names | killed |
| link's `last_seq` for `added` | killed |

Changing only `use_viewer(_LOWEST)` in `holds._assess` survives: `open_category_a` is still asked as
the lowest viewer, and its `complete` flag alone gives the same `readable`. S4a code, left as it is.

## Open questions
- The evidence list is cut to the subsystem after the forms read of 500 rows. With more sheets of
  one form in a project, a sheet of the subsystem could be past the cut and be refused. Not changed.
- Q34 stays open; the default is built.

## Review round 1 (fixed by the orchestrator)
- F1 MD: a signature counts only while the step is confirmed or waived at the attempt that was signed (ADR-0090 d5).
- F2 LO: the names of people are made plain. F3 LO: a manual link is not a member change (test).
- `test_page.py` 38 passed on SQLite and Postgres; each new test fails without its guard (4 of 4).
