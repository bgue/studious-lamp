# S2 the completions module on the kit: systems, subsystems and the turnover traveler

kind: piece | review: full | Branch: `p2/register-comp-s2` | Depends on: nothing (runs beside S1) | Stop: 350
production lines (hand-written; YAML declarations and the package file are not counted)
Gates: owner class (schema, record type, access words, new package, proposal tool). Pending; do not record approval.
Plan: `README.md`, "Re-plan r1". Contract: ADR-0090 d1, d10, d11. Read `docs/build-spec/module-kit.md` first.

## Goal
`tl completions` creates a system and its subsystems; a subsystem gets its turnover traveler with the one signed step
`mc`; systems are listed and read on API, CLI, terminal, web and MCP from the kit declaration.

## Build
1. `uv run tl new module completions --kit`, then make it this (delete the sample record, workflow and commands).
2. Record `completions.System` (`schema/modules/completions/`): `kind` (`system`, `subsystem`), `key` (the client's
   number, typed, never allocated), `title`, `parent_id`. Offline class `none`. `hidden: {open: ...}` (ADR-0090 d9: always
   the lowest class, names no subject). `agent_read: true`. No stored count, stage or traveler id. Columns: key, title,
   kind, parent (`ref_key`). Filters: kind, parent.
3. One command, `CreateSystem` (kit `custom`, hand handler; precedent `techreg` `CreateItem`, which passes `key` to
   `create_module_record`): inputs kind, key, title, parent (record `completions.System`). Word `completions.system.edit`,
   `delegation: eligible`, `propose_tool: propose_system`. Event `System.Created` (kind, key, parent_id, title).
4. For `kind: subsystem` the same unit of work then creates the turnover traveler: call
   `tl_mod_route.handlers.create.create_traveler` with a `CreateTraveler` built here (precedent `techreg`
   `handlers/travelers.py`, but no route-word check: ADR-0090 d10, only the completions word is asked). Append
   `System.Created` first: the traveler reads the row. Route: id `subsystem-turnover`, highest version, of the one package
   in force that has it (as quality `handlers/issue.py` `adopted_route`). A `system` gets no traveler.
5. Traveler subject `tl_mod_completions.traveler_subject:SYSTEM_SUBJECT`: `record_type` `completions.System`,
   `subtype_field="kind"`, `values` returns kind, `reserved=("kind",)`. No blocker (S4 adds it).
6. Access words in `schema/settings/access-words.yaml`: `completions.view` read, `completions.system.edit` user,
   `completions.cert.sign` controller. Add the other lines `tl new module` prints, and the module access files.
7. Package `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`, `kind: company`: form `mc-walkdown` v1
   (`format_version: 3`, `channels: [web]`; `boundary_checked` yes_no_na required, fails on `no`; `notes` text, not
   required), and route `subsystem-turnover` v1, `applies_to: {record_type: completions.System, subtype: subsystem}`,
   `dial: controlled`, one step `{key: mc, name: Mechanical completion, evidence: {form: mc-walkdown, version: 1},
   sign: completions.cert.sign}`. It must pass publish lint, including R008. Model the YAML on
   `schema/fixtures/packages/co.acme.quality-routes@1.2.0.yaml`.

## Refusals (exact words)
| Case | Words |
|---|---|
| subsystem without a parent, or whose parent is not of kind system | `a subsystem needs a system as its parent` |
| system with a parent | `a system has no parent` |
| subsystem, and no package in force has the route | `no turnover route is in force for this project` |
| hidden, missing or other-project parent | the kit's missing-record text |
| key already used in the project, or an agent | the core's own refusal, unchanged |
Nothing is written on any refusal (record, traveler, events).

## Tests, on SQLite and Postgres
- `packages/tl-modules/completions/tests/test_conformance.py`: `kit_tests(CASE)` with `testing.py`.
- `test_create_system.py`: the two kinds; every refusal above with its words and no event; a subsystem has exactly one
  traveler on `mc`, state ready; a system has none; a person with `completions.system.edit` and no route word can create;
  a person without it cannot.
- `test_sign_mc.py`, through the route commands: walkdown recorded with the form; the recorder's confirm refused with
  `MSG_DOER`; a person with `route.step.confirm` and no sign word refused with `this step needs a sign-off word you do
  not hold`; a person with both signs and the traveler is Complete.
- Publish test: the package file publishes and is adopted.
- The generic record commands (create, update, void, merge) refuse a `completions.System`, as for the other kit records.
- One sentinel mutant and at most 4: parent kind check, no-traveler-for-system, the in-force check, the event order.

## Gate paths
`uv lock && uv sync --all-packages`; `just gen`; `just check`; `just gate packages/tl-modules/completions/tests
packages/tl-modules/route/tests`; `just gate-changed`; `just pins`; `just gate-pg packages/tl-modules/completions/tests`.
`openapi.json` is regenerated and committed; `openapi.baseline.json` and `just compat-update` are the owner's.

## Allowed paths
`packages/tl-modules/completions/**`, `schema/modules/completions/**`, `docs/modules/completions/**`, the reviewed lists
`tl new module` names, `schema/settings/access-words.yaml`, the module access files, the package file of point 7,
generated files, `pyproject.toml`, `uv.lock`, `docs/reference/openapi.json`, pin files the new module moves,
`docs/reports/P2-COMPLETIONS/S2.md`.
Do not add `SUBJECT_LINKS` rows or a confidentiality source. Do not edit route, engineering or core link code (S1 owns
them). Do not touch the model or drawing viewers (tl-core viewer code, `packages/tl-modules/models`,
`docs/reference/viewer-contract`, the PDF pane, viewer pages of tl-web).

## Stop
Stop and report if the kit cannot express the record or the create, if a kit or route source file would need a change,
if the traveler screens cannot show a System subject, or past 350 production lines.
