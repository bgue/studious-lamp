# P2-VP2-T14 — the punch item create form, with photos

Status: ready (r5). S9 is merged (e3a9007d).
Tier: haiku
review: full
Labels: tui, web, tests
Depends on: S9 merged
Branch: `p2/vp2-t14-punch-form`
Approver: none

## Goal
A person can raise a punch item from the web, with up to 10 photos, at `/web/p/{project}/new/RaisePunchItem`: one new row of `CREATE_UI`, its build function, and the tests. The route, the uploader, the window and the attach are S9's and are not touched. (The RFI form is T14b and the inspection tail T14c; all three edit `create_ui.py`, so they run one after the other. There is no punch log page in the web yet, so no "New" button offers this form: the demo and the tests open the address.)

## Brief references (pasted, abridged)
- What S9 says a live photo row needs (S9 report, "For T14"): add `FormField("photo", "Photos", kind="photo", required=False)` to the row's `fields`; the build function needs no change (a `photo` field adds no answer); the record type has a `photo` slot (punch item: yes); the command is one of `RaisePunchItem`, `RaiseTechnical`, `RaiseRequisition` for the 168 hour window; every page already includes `tl.js`.
- The command (`tl_mod_quality/commands.py` lines 86 to 112): `RaisePunchItem(subject: str 1..MAX_SUBJECT, description: str | None, area: str | None, system: str | None, due_on: str | None (YYYY-MM-DD), assignee: str | None, category: "A"|"B"|"C" = "B", from_record_id: str | None)`, `extra="forbid"`. Each optional text, when given, is non-blank.
- The table shape: `tl_tui/create_ui.py` lines 30 to 164: a build function per form under a marker comment, a `CreateUi(command, variant, label, page, view_word, fields, build)` row under a marker; `build` gets every field name as a key (an empty optional answer is `""`) and returns the model with `**ENVELOPE`; it never takes a person from the answers. `view_word` is a fine access word: `"quality.view"`.

## Build
In `packages/tl-tui/src/tl_tui/create_ui.py`, under new marker lines `# --- build functions: T14 punch (marker)` and `# --- rows: T14 punch (marker)`:
- `build_punch(answers) -> RaisePunchItem`: `subject`; `description`, `area`, `system`, `due_on` as `answers[...] or None`; `category`. No `assignee`, no `from_record_id` (a person pick and a record pick are later forms).
- the row key `("RaisePunchItem", "")`; `label="Raise a punch item"`; `page="punch"`; `view_word="quality.view"`; fields in this order: `FormField("subject", "Subject")`, `FormField("description", "Description", kind="text", required=False)`, `FormField("area", "Area", required=False)`, `FormField("system", "System", required=False)`, `FormField("due_on", "Due on", kind="date", required=False)`, `FormField("category", "Category", kind="choice", choices=("A", "B", "C"), default="B")`, `FormField("photo", "Photos", kind="photo", required=False)`.
- Import `RaisePunchItem` from `tl_mod_quality.commands` (`tl-tui` already declares `tl-mod-quality`).

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py`; `packages/tl-web/tests/test_web_create_photos.py` (the photo flow helpers and its fixtures); `packages/tl-web/tests/test_web_create_general.py` (a form test of a real row, its `send` and `raised` helpers); `docs/reports/P2-VP2/S9.md`
may explore: `packages/tl-web/tests/conftest.py` to find which readers hold `quality.punch.raise` and `quality.view` in the world, and `packages/tl-tui/src/tl_tui/action_ui.py` (`FormField`)

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py` (the marked rows of `EXPECTED_ROWS` and `VALID_ANSWERS`)
- `packages/tl-web/tests/test_web_create_punch.py` (create; copy the helpers, import no other test module)
- a consequential pin under `packages/tl-tui/tests` or `packages/tl-web/tests` that counts the rows of `CREATE_UI` or lists the create routes (rule 12), listed in the report
- `docs/reports/P2-VP2/T14.md` (create)
Not allowed: `create.py`, `uploads.py`, `static/**`, `templates/**`, any `tl_core` file, `routers.py`, any other row.

## Acceptance
```
just check
just gate packages/tl-tui/tests/test_create_ui.py packages/tl-web/tests/test_web_create_punch.py packages/tl-web/tests/test_web_create_photos.py packages/tl-web/tests/test_web_create.py packages/tl-web/tests/test_web_imports.py
```
Run each once (`just check` in the background). Paste the passed counts and the gate line. Run the whole `packages/tl-web/tests` directory once only if a pin outside the named files fails.

## Tests to add (`test_web_create_punch.py`, about 150 lines; the real row, nothing patched)
- The form page for a person with `quality.view` shows the seven fields in order, the photo input with the upload address, a fresh hidden key per render; a person without `quality.view` and an unknown project get the one 404 page byte for byte.
- A post with no photo raises a punch item (event `PunchItem.Raised`, one write); with two uploaded photos both are attached to the new item's `photo` slot and appear on its record (use the upload helper of `test_web_create_photos.py`); the same key twice writes once.
- `category` outside A, B, C and a blank subject refuse with the form's own text and write nothing; a posted `assignee` or `actor` is ignored.
- An eleventh photo id is refused (S9 behaviour, one case: the row, not the route, is under test); `too_late` past 168 hours for this command and accepted inside it (use `photo_window.CLOCK` as `test_web_create_photos.py` does).
- In `test_create_ui.py`: the row is in `EXPECTED_ROWS`, `VALID_ANSWERS` builds a `RaisePunchItem`, and the existing row-shape tests pass.

## Report requirements
Standard report, at most 45 lines; deviations first; the row as built (field names); the pins touched; the test counts.

## Escalation triggers
Stop and report *Blocked* if: a reader in the world cannot hold `quality.punch.raise` or `quality.view`; the route refuses a row whose `page` has no log; `photo` is not accepted on a punch item (the slot is S6's); a change outside Allowed paths other than a rule 12 pin would be needed.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: split from the old T14 (punch, RFI, inspection in one) because the RFI row has no fine read word for its `view_word` (correspondence reads use `guard("correspondence.read")`, not a word of `access-words.yaml`; `normalise_word` would refuse it): that is Q16, T14b waits for the answer. The inspection tail (T14c) waits for T14b and a choice of command (plan or record the result). Points: T14 0.4, T14b 0.3, T14c 0.2.
