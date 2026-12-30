# S4b the subsystem page, the offered acts, and the evidence list

kind: piece | review: full (new record text on read surfaces) | Branch: `p2/register-comp-s4b` | Depends on: S4a merged |
Stop: 170 production lines
Gates: owner class G3 (words of the screens); one line of the kit (`tl_core/kit/offers.py`). Pending; do not record approval.
Contract: ADR-0090 d7, d9; README "Re-plan r1". Lines are at `7ad10cb9b`. Load the `tui-layout` skill before the tables.

## 1. Offers of a record type without states
Today `AssignMembers`, `RemoveMembers` and `GenerateItrs` are on no web or terminal page: `offers.py:49` asks
`state in command.states`; a system has no workflow, so its state is `""` and `states` is empty.
**Change, one expression:** `state in (command.states or ("",))`. The conformance suite already expects exactly this
(`tl_testkit/kit/conformance.py:707`). An act without `states` on a type WITH a workflow stays unoffered: its state is never `""`.
What else it changes, from every compiled kit today:
| Kit | Commands with empty `states` | Effect |
|---|---|---|
| completions | `CreateSystem` (no target); `AssignMembers`, `RemoveMembers`, `GenerateItrs` | the three become offered |
| quality | `RaiseIssue`, `RegisterInstrument` (no target); `EditIssue`, `VoidIssue`, `RecordIssueStep`, `SignIssueStep`, `RefuseIssueStep`, `ReopenIssueStep`, `WaiveIssueStep` | none: issues are offered by quality's own `issue_actions` (`quality/module.py:263`), never by `actions_hook` |
| scaffold | `RegisterScaffold` (create) | none; `ScaffoldInspection` has no states and no act |
| techreg | `CreateItem`, `ApplyRegisterImport`, `CreateTravelers` (no target) | none |
- `testing.py`: delete the three `"<Command> offers"` exemptions and `_NO_STATE` (the suite fails while they stay).
- They act on a subsystem only, and the kit offers by type. In `module.py` pass `actions={SYSTEM: system_actions}`: the kit's
  offers, dropped for a record of kind `system` (precedent `quality/actions.py:149` `instrument_actions`). An offer is never
  a permission: each command still asks its word, `GenerateItrs` also the route word.
- `docs/build-spec/module-kit.md`: one sentence, an act of a record type without states is offered always.
- Tests: `tests/kit/test_s3_offers.py` (a stateless kit offers its act; a workflow record with an act that names no states
  does not; voided, other type and a missing word offer nothing); the three on a subsystem for a holder of the word, none on
  a system, none for a viewer or an agent; the web page of a subsystem shows the three forms, and `AssignMembers` posted
  from it assigns; the terminal record page lists them.

## 2. Three tables on the record page
`sections.py` `system_sections(conn, scope, row)`, named in `module_spec(..., detail_sections={SYSTEM: ...})`. The kit calls it
after the record passed the filter, inside `use_viewer` of the reader (`kit/reads.py:488`), and shows each `KitSection` on the
web page, in the terminal and in `tl completions show`. MCP does not return sections (`tl_mcp/kit_tools.py:101`). A `system`
has no table. Precedent `techreg/sections.py`.
| Section | Columns | Rows |
|---|---|---|
| `tags` "Tags" | Tag, Class, ITR steps, Status | `plan_itrs` as the reader. Steps `2 of 2` (confirmed or waived of all) or empty. Status: `complete`, `in progress`, `ITRs not generated` (`due`), `no ITR for this class`, `no class`, `on another route`, `more than one ITR route`, `replaced or deleted` |
| `before-mc` "Before mechanical completion" | Check, State, Count, Items | `holds.checks_of` of S4a, in its order. State `ok` or `blocked`. Count `3 of 7`, a number, or `n/a`. Items: the first 20 keys, then `and 4 more` |
| `certificate` "Certificate" | Step, Fact, Value | per step with `sign`: Recorded by, Signed by (or Waived by), Signed on, Changed since signing, Open now |
- `checks_of` has no entry for a subsystem the lowest viewer does not read: then show the one row `readable` as `blocked`.
- `before-mc` is never computed again here: the page and the hold cannot disagree. It is read at the lowest class for every
  reader; when `readable` does not hold, every count is `n/a` and no item is named (ADR-0090 d9). The `readable` row is shown
  only when it is blocked.
- Tags: the first 200 by number, with the note `the first 200 tags`. A tag hidden from the reader is left out and nothing says so.
- Certificate: before a signature the values are empty except `Open now`. The signature is the newest `Step.Confirmed` or
  `Step.Waived` event of the step in the ledger of the live traveler the reader reads (`subject_reads.live_step_states`, then
  its stream), with its `seq`; names through `quality.handlers.issue_shown.name_of`. Recorded by: every recorder of the attempt.
- **Changed since signing** (Q7): `no change`, or `added: A, B; removed: C` (20 names each, then `and n more`). Compare ledger
  order, never clocks. Added: the `Link.Added` event of a live member link (stream = link id, version 1) has a `seq` above the
  signature's. Removed: the link was added before the signature, is `retracted`, and its `last_seq` (nothing follows a
  retraction) is above it. A tag taken out and put back shows under both. Names pass the class filter (`not_hidden_for` on
  `l.from_id`) in the same statement.
- **Open now**: the number of open category A items from the same checks (`n/a` as above), signed or not. A punch raised after the
  signature shows here and does not touch the signature.
- Dates print as the other computed tables print them. No id, title, description or answer text in any cell.
- Statement count fixed for 3 and 60 members (test). The list page and the side panel compute no table.
- Q34 is open: a reader with `completions.view` and no quality or route word sees item keys and step counts. Build the default.
Tests: each status and check word; the page after a signature with one tag added and one removed, both named; `Open now` after a
late punch; over the cases of S4a's test table, `holds.blockers` is empty exactly when no row says `blocked`; the walking test
of AGENTS.md: the page through the API, web and `tl` as five kinds of reader (read-only person, user, document controller,
admin, agent token where the door is open) with one member tag restricted by a real `ConfidentialSource`: no lower reader
finds its number, on any surface, and what the `readable` row says is the same for all of them.

## 3. Web evidence list
On a turnover traveler the record form lists every walkdown of the project, those about this subsystem first
(`tl_web/pages/travelers.py:80` `evidence_options`; the same in `steps.py:91`), and a wrong pick is refused on save
(`route/handlers/step.py` `_names_subject`). Cheap, so build it: `evidence_options(..., only: bool = False)` drops rows whose
`subject_id` is not in `about`. Pass `only=True` in both callers when the subject's type is `completions.System` (a string, as
`"quality.Issue"` is there; no new import in tl-web). In `steps.py` read the type through `client.get_record_by_id`, as the
page does. Travelers of other subjects do not change. Test in `test_web_record_evidence.py`: another subsystem's sheet is not
listed, and posting its key answers `MSG_EVIDENCE`. If this passes 12 lines, leave it out and say so (DEFERRED row in T3).

## Mutants
One sentinel and at most 4: offer to kind `system`; compute `before-mc` as the reader; drop the filter on removed names; use the
link's `last_seq` for `added`.

## Gate paths
`just gen`; `just check`; `just gate packages/tl-modules/completions/tests tests/kit packages/tl-modules/quality/tests
packages/tl-modules/techreg/tests packages/tl-modules/scaffold/tests packages/tl-web/tests/test_web_record_evidence.py
packages/tl-web/tests/test_web_record_step.py packages/tl-web/tests/test_register_sections.py tests/confidentiality/test_completions_page.py`;
`just gate-pg packages/tl-modules/completions/tests`; `just gate-changed`; `just pins`.

## Allowed paths
`packages/tl-modules/completions/**`, `packages/tl-core/src/tl_core/kit/offers.py`, `tests/kit/test_s3_offers.py`,
`tests/confidentiality/test_completions_page.py` (create), `packages/tl-web/src/tl_web/pages/{travelers,steps}.py`,
`packages/tl-web/tests/test_web_record_evidence.py`, `docs/build-spec/module-kit.md`, `docs/modules/completions/**`, pin and
snapshot files that change only because the acts or tables now show (list them), `docs/reports/P2-COMPLETIONS/S4b.md`.
Do not touch the model or drawing viewers or `packages/tl-web/tests/test_web_imports.py`.

## Stop
Past 170 lines; if any other module's offers change; if a table needs a kit or `KitSection` change; or if a permission or
confidentiality question comes up that this spec does not answer.
