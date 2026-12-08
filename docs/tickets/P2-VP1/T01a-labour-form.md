# P2-VP1-T01a — the labour requisition form (promote the worked row, demo clause 4)

Status: ready
Tier: haiku
kind: ticket
review: full
Labels: tui, web, tests, docs
Depends on: S1 (merged on `p2/vp1` @cf56be7c)
Branch: `p2/vp1-t01a-labour`
Worktree: `/home/user/wt/vp1-t01a`
Runs beside: T01b (material), T01c (general). The three tickets share two files and each writes only under its own marker (see Allowed paths); T01a alone owns the shared test, fixture and demo files.

## Goal
`CREATE_UI` has its first real row, `("RaiseRequisition", "labor")`: the test-only `make_labour_row()` of
`packages/tl-web/tests/conftest.py` is moved into `packages/tl-tui/src/tl_tui/create_ui.py` (using the shared field constants
already there) and deleted from the test tree. The requisition log shows "New Raise a labour requisition". Demo clause 4: uma raises a
labour requisition in the web and sees it in the log.

## Brief references (pasted)
> ADR-0033 decision 8: one row per create command in `CREATE_UI`; the command's own access word is the only gate; a command not in the
> table answers the 404 page. D3 (STATE.md): S1 ships the table empty, the labour row is a test-only worked example, T01a promotes it.
> Review finding F1 (S1): no nav list exists; logs register through `PAGE_MODULES` in `tl_web/routers.py`. Say so in the report; add no nav line.

## Interfaces (verbatim from the repo @cf56be7c plus the staging commit)
`create_ui.py` already holds (do not change): `PRIORITIES`, `PRIORITY_FIELD`, `NEED_BY_FIELD`, `FOR_FIELD`, the marker lines
`# --- build functions: T01a labour (marker)` and `# --- rows: T01a labour (marker)` inside `CREATE_UI = {...}`. The row to promote (abridged from conftest):
```python
def build(answers: dict[str, str]) -> RaiseRequisition:
    body = {"kind": "labor", "subject": answers["subject"], "craft": answers["craft"],
            "headcount": answers["headcount"], "start_date": answers["start_date"],
            "end_date": answers["end_date"], "priority": answers["priority"]}
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None})
CreateUi(command="RaiseRequisition", variant="labor", label="Raise a labour requisition", page="requisitions",
         view_word="requisitions.view",
         fields=(FormField("subject", "Subject"), FormField("craft", "Craft"),
                 FormField("headcount", "Headcount", kind="number"),
                 FormField("start_date", "Start date", kind="date"), FormField("end_date", "End date", kind="date"),
                 PRIORITY_FIELD, FOR_FIELD), build=build)
```
The `labour` fixture (conftest) already isolates the table the routes read to one row, so the real table never changes a test of `test_web_create.py`.

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py`
- `packages/tl-web/tests/conftest.py` (lines ~700-760 only: `make_labour_row`, `labour_row`, `labour`)
- `dev/demos/P2-VP1.sh` (the `run_backend` function; helpers `fetch`, `sign_in`, `event_count`, `has`, `rows`, `csrf_of`)
- `packages/tl-web/README.md` ("Create forms", last bullet); `docs/templates/haiku-report.md`
may explore: (none)

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py`: ONLY (1) the two import lines `from tl_mod_requisitions.commands import RaiseRequisition` (directly after `from tl_core.services.commands import Command`) and `ENVELOPE` added to the existing `from tl_tui.action_ui import ...` line (T01b and T01c add the same two edits, byte for byte), (2) the build function under the T01a build marker, (3) the row under the T01a row marker. Touch no other line.
- `packages/tl-tui/tests/test_create_ui.py`: ONLY the `("RaiseRequisition", "labor")` entries under the two T01a markers (`EXPECTED_ROWS`, `VALID_ANSWERS`).
- `packages/tl-web/tests/conftest.py`: `labour_row` returns the real row (`present.CREATE_UI[("RaiseRequisition", "labor")]`); delete `make_labour_row`, `LABOUR_LABEL`, `LABOUR_PRIORITIES` and every import that becomes unused.
- `packages/tl-web/tests/test_web_create.py`, `test_web_create_walk.py`: only the docstring words that say "test-only row" and any reference to the deleted names.
- `dev/demos/P2-VP1.sh`: clause 4, the header comment lines for clause 4, the final "clauses 1-4 passed" echo. Clauses 1 to 3 stay as they are.
- `packages/tl-web/README.md`: the "Add a form (T01)" bullet names `create_ui.py` as the worked example (labour row) instead of `conftest.py`; the "table is empty" sentence goes.
- `docs/reports/P2-VP1/T01a.md` (create)
Not allowed: `tl_web/**`, `tl_api/**`, any module package, `schema/**`, `pyproject.toml`, `uv.lock`, any other test file, the T01b/T01c markers.

## Steps
1. Promote the row as pasted (one literal `CreateUi`, build function above it). 2. Fill the two T01a entries in `test_create_ui.py`
(`VALID_ANSWERS`: subject, craft, headcount "6", start_date "2026-11-02", end_date "2026-11-13", priority "normal", for_record_id ""). 3. Switch the fixture and delete the copy.
4. Demo clause 4, on both backends, after clause 3: sign in as uma (`sign_in "$workdir/jar-uma" uma`; her password file exists), GET `/web/p/P123/requisitions` for the CSRF token, check the page carries the button text `New Raise a labour requisition`;
POST `/web/p/P123/new/RaiseRequisition/form` (`variant=labor`) and check the field ids `f-subject`, `f-headcount`, `f-for_record_id` are in the body; POST `/web/p/P123/new/RaiseRequisition` with
`variant=labor subject=... craft=Pipefitter headcount=2 start_date=2026-12-01 end_date=2026-12-04 priority=normal for_record_id=$IWP_LOW` and `-d requester=rob` (must be ignored), headers `Origin`, `X-CSRF-Token`:
expect 200, `HX-Refresh: true` in the `.head` file, the body status `Raise a labour requisition: done`; `event_count` rose by exactly 1; the log now lists the subject, and the CLI read the demo already uses (`tl req ls --project P123`; `tl req --help` lists the others) shows it with uma, not rob, as the person who raised it. Then a bad headcount (`0`) answers a `! ` status line and writes nothing.

## Acceptance
```
NODE_OPTIONS=--max-old-space-size=6144 just check
just gate packages/tl-web/tests packages/tl-tui/tests/test_create_ui.py packages/tl-tui/tests/test_action_form.py
bash dev/demos/P2-VP1.sh
```
Expected: `just check` clean, `gate: PASS`, `P2-VP1 demo OK on: sqlite postgres` with `PASS clause 4` twice. Run each once.

## Tests to add
No new test file: the S1 tests (`test_web_create.py`, `test_web_create_walk.py`) now run on the real row; `test_create_ui.py` pins the row and builds it from `VALID_ANSWERS`. If a test outside Allowed paths breaks only because the real row exists, update it, keep a counterpart for the old form where it still exists, and list it (rule 12); otherwise stop.

## Report requirements
`docs/reports/P2-VP1/T01a.md` <= 60 lines, deviations first. Also: the nav note (F1: no nav list, logs register in `PAGE_MODULES`; nothing added), the lines deleted from conftest, the answer to "does the demo clause 4 show requester = uma".

## Escalation triggers
Stop and write *Blocked* if: the promoted row needs a field `create_ui.py` cannot express; a pinned test outside Allowed paths needs more than a one-line change; `view` without `raise` behaves differently from the S1 report; uma cannot sign in on the demo ledger.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
