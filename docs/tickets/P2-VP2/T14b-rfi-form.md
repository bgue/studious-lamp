# P2-VP2-T14b — the RFI create form, with photos

Status: ready (r9). T14 is merged (112ddcdb); Q16 answered (a), APPROVALS line 07fc1c53.
Tier: haiku
review: full
Labels: tui, web, tests, schema
Depends on: T14 merged
Branch: `p2/vp2-t14b-rfi-form`
Approver: the owner (Q16 option (a), 2026-12-10; `docs/reports/APPROVALS.md`, line "P2-VP2 Q16 read word for the RFI create form")

## Goal
A person can raise an RFI from the web, with up to 10 photos, at `/web/p/{project}/new/RaiseTechnical` (form value `variant=rfi`): one new row of `CREATE_UI`, its build function, one data line of access-word, and the tests. The route, the uploader, the window and the attach are S9's and are not touched. There is no RFI "New" button on the web log: the demo and the tests open the address.

## Brief references (pasted, abridged)
- Command name: there is no `RaiseRFI`. An RFI is `RaiseTechnical` with `subtype="rfi"` (`tl_mod_correspondence/handlers/technical.py`). It writes a Draft (`Record.Created`, `Correspondence.Defined`, `Technical.Defined`); access `user` (any signed-in person); `to`, `cc` and `references` are later forms and are not in this row. `SubmitTechnical` is what needs a recipient and `required_by`; a Draft needs neither.
- The command model (`extra="forbid"`): `subtype: str 1..128`; `subject: str 1..500` (non-blank); `question: str 1..20000` (non-blank); `proposed_solution: str | None (<= 20000)`; `discipline: str | None (<= 32)`; `required_by: str | None (<= 10, YYYY-MM-DD, today or later else InvalidItemError)`; `potential_cost_impact: "yes"|"no"|"unknown" = "unknown"`; `potential_schedule_impact` the same; `to`, `cc`, `references` default empty.
- What S9 says a live photo row needs (S9 report, "For T14"): add `FormField("photo", "Photos", kind="photo", required=False)` to the row's `fields`; the build function adds no answer for it; the record type has a `photo` slot (S6 declared one on `correspondence.TechnicalItem`; `test_photo_slots.py` pins it); every page includes `tl.js`.
- The 168 hour window: `photo_window.WINDOWED = {RaisePunchItem, RaiseTechnical, RaiseRequisition}`, so an RFI raised with a photo ALREADY gets the 168 hour window (any other command keeps 72). The supervisor's earlier note that the RFI keeps 72 was wrong about the command name; nothing here changes `photo_window`. If the owner wants 72 for RFIs it is a separate ticket on `photo_window.py`; do not touch it.
- The table shape: `tl_tui/create_ui.py` (T14's punch row is the pattern): a build function under a marker comment, a `CreateUi(command, variant, label, page, view_word, fields, build)` row under a marker; `build` gets every field name as a key (an empty optional answer is `""`) and returns the model with `**ENVELOPE`; it never takes a person from the answers.
- The word: `view_word="correspondence.view"` needs its data line (below); `_hidden` in `tl_web/create.py` reads `normalise_word(row.view_word)`, which refuses a word not in the table. Table word `read`: any viewer holds it, no agent does.

## Build
1. `schema/settings/access-words.yaml`: after the `models.*` lines, a one-line comment and one data line `correspondence.view: read` (copy the form of `models.view: read`). Nothing else in `schema/**`. No generated file moves from it (the S4 commit shows generated output moving only for its record types); if `just check` says otherwise, stop.
2. `packages/tl-tui/src/tl_tui/create_ui.py`, under new marker lines `# --- build functions: T14b rfi (marker)` and `# --- rows: T14b rfi (marker)`:
   - `build_rfi(answers) -> RaiseTechnical`: `subtype="rfi"`; `subject`, `question`; `proposed_solution`, `discipline`, `required_by` as `answers[...] or None`; `potential_cost_impact`, `potential_schedule_impact`.
   - the row key `("RaiseTechnical", "rfi")`; `variant="rfi"`; `label="Raise an RFI"`; `page="rfi"`; `view_word="correspondence.view"`; fields in this order: `FormField("subject", "Subject")`, `FormField("question", "Question", kind="text")`, `FormField("proposed_solution", "Proposed solution", kind="text", required=False)`, `FormField("discipline", "Discipline", required=False)`, `FormField("required_by", "Answer needed by", kind="date", required=False)`, `FormField("potential_cost_impact", "Cost impact", kind="choice", choices=("yes", "no", "unknown"), default="unknown")`, `FormField("potential_schedule_impact", "Schedule impact", kind="choice", choices=("yes", "no", "unknown"), default="unknown")`, `FormField("photo", "Photos", kind="photo", required=False)`.
   - Import `RaiseTechnical` from `tl_mod_correspondence.commands` (or the module that exports it); if `tl-tui` does not declare `tl-mod-correspondence`, stop (no dependency may be added).

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py`; `packages/tl-web/tests/test_web_create_punch.py` (copy its helpers and structure; import no other test module); `schema/settings/access-words.yaml`; `packages/tl-core/tests/auth/test_access_words.py`; `docs/reports/P2-VP2/T14.md`
may explore: `packages/tl-web/tests/conftest.py` (which readers hold the words, `world.corr`, the seeded correspondence project `P123`), `packages/tl-modules/correspondence/src/tl_mod_correspondence/handlers/technical.py` (the command), `packages/tl-tui/src/tl_tui/action_ui.py` (`FormField`)

## Allowed paths
- `schema/settings/access-words.yaml` (one comment line and one data line; schema label, approver above)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py` (the marked rows of `EXPECTED_ROWS` and `VALID_ANSWERS`)
- `packages/tl-web/tests/test_web_create_rfi.py` (create)
- consequential pins (rule 12), listed in the report: `packages/tl-core/tests/auth/test_access_words.py` (count 99 to 100, a `CORRESPONDENCE = {"correspondence.view": "read"}` dict beside `MODELS`, in the sum and in the every-word test; rename `test_the_shipped_table_loads_99_words`); `docs/reference/access-words.md` (one table row `| `correspondence.view` | `read` | correspondence |` after the `models.retire` row); any other test under `packages/*/tests` or `tests/` that counts the access words or the rows of `CREATE_UI` or lists the create routes and breaks only because of the new word or row (found by the gate; list each)
- `docs/reports/P2-VP2/T14b.md` (create)
Not allowed: `create.py`, `uploads.py`, `photo_window.py`, `static/**`, `templates/**`, any `tl_core` source file, `routers.py`, any other row or any other `schema/**` line, `schema/settings/module-roles.yaml`.

## Acceptance
```
just check
just gate packages/tl-tui/tests/test_create_ui.py packages/tl-web/tests/test_web_create_rfi.py packages/tl-web/tests/test_web_create_punch.py packages/tl-web/tests/test_web_create_photos.py packages/tl-web/tests/test_web_create.py packages/tl-web/tests/test_web_imports.py packages/tl-core/tests/auth/test_access_words.py tests/settings tests/services/test_module_role_seams.py
```
Run each once (`just check` in the background). Paste the passed counts and the gate line. `just gate-pg` is not needed (no core, ledger or adapter file changes); run it only if a core source file turns out to need a change, and then stop and report *Blocked* instead. Run the whole `packages/tl-web/tests` directory once only if a pin outside the named files fails.

## Tests to add (`test_web_create_rfi.py`, about 160 lines; the real row, nothing patched)
- The form page for a person with `correspondence.view` shows the eight fields in order, the photo input with the upload address, a fresh hidden key per render; a person without the word (take it away from one reader as `vic_has_no_word` does in the punch test, with `correspondence.view`) and a malformed project id get the one 404 page byte for byte. Also a reader who holds the word (a viewer-role reader, if the world has one; else `uma`) sees the form: the word is `read`, so it is not only users.
- A post with no photo raises an RFI (one `Technical.Defined` event, subtype `rfi`, a Draft numbered `...-RFI-nnnn`); with two uploaded photos both are attached to the new item's `photo` slot (`record_id` is the raised event's `stream_id`) and appear on its record; the same key twice writes once.
- Refusals with the form's own text and nothing written: a blank subject, a blank question, `potential_cost_impact="maybe"`, `required_by` yesterday; a posted `to`, `cc`, `references`, `subtype` or `actor` is ignored (the row builds `subtype="rfi"` whatever is posted).
- An eleventh photo id is refused (S9 behaviour, one case); `too_late` past 168 hours for this command and accepted inside it (`photo_window.CLOCK`, as the punch test does): this pins that the RFI has the 168 hour window.
- In `test_create_ui.py`: the row is in `EXPECTED_ROWS`, `VALID_ANSWERS` builds a `RaiseTechnical` with subtype `rfi`, and the existing row-shape tests pass.
- The access-word pin: `test_access_words.py` loads 100 words and `correspondence.view` is `read`; `module_roles.normalise_word("correspondence.view")` returns `read`; no agent role holds it (the table's `agent_roles` are viewer and user; assert the agent kinds of the existing no-agent-word test pattern if one exists in the Models tests, otherwise assert only the table word).

## Report requirements
Standard report, at most 45 lines; deviations first; the row as built (field names); the pins touched, listed; the window statement (RFI is 168 through `WINDOWED`); the test counts.

## Escalation triggers
Stop and report *Blocked* if: the world has no `rfi` subtype for project `P123` or no reader who can run `RaiseTechnical`; `photo` is refused on a technical item; the route refuses a row whose `page` has no log; a generated file or a `tl_core` source file would have to change; a change outside Allowed paths other than a rule 12 pin would be needed; the schema line would need any value other than table word `read`.

## Blocked
(implementer writes here)

## Decision
r9 supervisor: Q16 answered (a) by the owner on 2026-12-10, so the view word is data, not code in `create.py`. Tier haiku: section 6 passes on the point of intent (the one `schema/**` line is a data line with a named approver and an APPROVALS entry, the template's schema-ticket form; no command, access logic or generator is written; about 6 files, one new test; the command and the photo path exist). The command is `RaiseTechnical` (subtype `rfi`), not `RaiseRFI`; hence the 168 hour window applies (see above). Points: 0.3.
