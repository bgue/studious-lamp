# P2-SCH2-T02 — CSV writer and the two column lists

Status: ready (written r1; nothing it needs is unmerged)
Tier: haiku
Kind: ticket
Review: full (a spreadsheet-injection guard)
Labels: core, pure
Depends on: none
Branch: `p2/sch-t02-csv-rows`
Worktree: `/home/user/wt/sch/t02` (from `p2/sch`)

## Goal
`packages/tl-modules/schedule/src/tl_mod_schedule/certified_csv.py` holds the two frozen column lists of the certified
schedule read API and one pure function that writes a page of rows as CSV text. T01, T04, T05 and T06 use these names; the
columns are the contract downstream reports build on, so they are written once here.

## Brief references (pasted)
> Activity columns: `activity_id, name, wbs_id, wbs_path, calendar_id, calendar_name, status, target_start, target_finish,
> early_start, early_finish, actual_start, actual_finish, percent_complete, remaining_duration_days, total_float_days,
> critical`. Relationship columns: `pred_activity_id, succ_activity_id, relationship_type, lag_hours`.
> A CSV page carries a header row. Text cells come from an uploaded file that anyone signed in can supply, so a text cell that
> starts with `=`, `+`, `-`, `@`, a tab or a carriage return is written with a leading apostrophe (ADR-0034 does not relax
> this: it is not legacy, it is injection).

## Interfaces (this ticket creates them)
```python
ACTIVITY_COLUMNS: Final[tuple[str, ...]]        # the 17 names above, in order
RELATIONSHIP_COLUMNS: Final[tuple[str, ...]]    # the 4 names above, in order
ACTIVITY_TEXT_COLUMNS: Final[frozenset[str]]    # activity_id name wbs_id wbs_path calendar_id calendar_name status
RELATIONSHIP_TEXT_COLUMNS: Final[frozenset[str]]  # pred_activity_id succ_activity_id relationship_type

def csv_text(
    columns: Sequence[str],
    rows: Iterable[Mapping[str, object]],
    text_columns: frozenset[str],
) -> str: ...
```
Rules of `csv_text`: header row first; one line per row in the order given; `\r\n` line ends (the `csv` module, `lineterminator`);
`None` is an empty cell; `bool` is `true` or `false`; `float` is written without exponent and without trailing zeros
(`2.5`, `3`, `0.07`; `-2.5` stays `-2.5`); other cells are `str()`. Only cells of `text_columns` get the apostrophe guard;
numbers never do. A row missing a column, or holding a column not in `columns`, is a `ValueError` naming the column.
Dates stay exactly as given (the view already formats them). No file, no network, no clock.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/limits.py` (style of constants), `common.py` (style)
- `packages/tl-modules/schedule/tests/conftest.py` (how tests are laid out)
may explore: (none)

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_csv.py` (create)
- `packages/tl-modules/schedule/tests/test_certified_csv.py` (create)
- `docs/reports/P2-SCH2/T02.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule
uv run ruff check packages/tl-modules/schedule
uv run pyright packages/tl-modules/schedule
just gate packages/tl-modules/schedule/tests/test_certified_csv.py
```
Expected: all pass.

## Tests to add (`test_certified_csv.py`)
1. The two column tuples equal the lists above exactly (order and count 17 and 4); the text sets are subsets of them.
2. Header row, `\r\n` ends, an empty row list gives the header only.
3. `None`, booleans, integers and floats as above (`-2.5`, `0.07`, `3.0` gives `3`).
4. A comma, a quote and a newline inside a text cell round-trip through `csv.reader`.
5. A text cell starting with each of `=`, `+`, `-`, `@`, tab and carriage return gets one leading apostrophe; a cell that
   merely contains them does not; a numeric column holding `-2.5` is untouched.
6. A missing column and an extra column are a `ValueError` naming the column; the output is the same for the same input.

## Report requirements
Standard report (`docs/templates/haiku-report.md`).

## Escalation triggers
- Stop and write *Blocked* if a column would need a value type other than text, number, boolean or null.
- Do not add a dependency.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
