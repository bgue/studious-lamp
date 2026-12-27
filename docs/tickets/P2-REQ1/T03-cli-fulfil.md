# P2-REQ1-T03: `tl req fulfil`
Status: ready · Tier: implementer · Labels: none · Depends on: P2-REQ1-T02 (merged) · Branch: `p2/register-req1-t03`
review: full

## Goal
A person fulfils a material requisition from the terminal: `tl req fulfil <key> --project P123 [--line N[:QTY]]... [--at ISO]`.

## Brief references
§9 M9. Design `docs/build-spec/module-designs/req-1-stock-fulfilment.md` §7 (CLI row).

## Interfaces (verbatim)
```python
# tl_mod_requisitions.commands
class FulfilLine(BaseModel):            # line: int (1..200); qty: str | None (pattern QTY_PATTERN, same module)
class FulfilRequisition(_Strict):       # requisition: str; expected_version: int; lines: list[FulfilLine] | None; at: datetime | None
# tl_mod_requisitions.views  (from T02)
def quantity_text(value: str | Decimal) -> str
def shortage_key(conn, scope: str, requisition_id: str, *, viewer: Viewer = LOWEST) -> str | None
# tl_cli.req_write (existing): _record, _expected, _when, _execute, _line, acting, fail, scope_of
# tl_cli.session: session_viewer(db) -> Viewer
# CommandResult(stream_id, key, version, events); events[-1].payload["lines"] of "Requisition.Fulfilled":
#   {"line", "uom", "issued_qty", "fulfilled_qty", "short_qty", ...}; find the event by event_type == REQUISITION_FULFILLED (names.py)
```

## Context
- The handler checks both access words and writes every refusal text; the CLI only parses, calls and prints.
- `_record` answers an unknown and a hidden key with `no requisition <key>`. Do not add another lookup.
- `tests/test_start_subject_check.py` `CLASSES` fails for a new command: append `fulfil` to the line `        req: raise-labor raise-material raise-general raise-scaffold edit approve reject cancel` of the `(NO_JUDGING, "writes to the ledger: ...")` block. Not guarded: it writes to the ledger; every later read judges it.
- **No `ACTION_UI` row** (STATE D17): do not touch `action_ui.py`.

## Allowed paths
`packages/tl-cli/src/tl_cli/req_write.py`, `packages/tl-cli/tests/test_req_write.py`, `packages/tl-cli/tests/test_start_subject_check.py`, `docs/reports/P2-REQ1/T03.md`.

## Steps
1. `req_write.py`: a parser for one `--line` value: `N` or `N:QTY`, `N` digits 1..200, `QTY` matching `QTY_PATTERN` and above zero; else `fail(f"--line {value}: expected N or N:QTY")`. A repeated `N`: `fail(f"line {n}: the line is named twice")`. Both before any database call.
2. Verb `fulfil(ctx, number, project, line, at, expected_version, actor)`, registered as `"fulfil"` in `requisition_verbs` of `register`. Build as `_requisition_verb` does, with `lines=None` when no `--line`; keep the `CommandResult`.
3. Print `_line("fulfil", number, result)`; then per payload line `line <n>  issued <q>  fulfilled <q>  short <q> <uom>` (quantities through `quantity_text`); then, in a read-only unit of work, `shortage <key>` when `shortage_key(..., viewer=session_viewer(db))` is not `None`.
4. Module docstring: drop "No fulfil verb (roadmap 3c)". The start-check class row (Context).
5. Tests. Stock: in the test, build a new ledger in `tmp_path` (`create_schema`, `World(target).people()`, `.editions()`, `tl_testkit.requisitions.fulfil_world.Yard(world, tmp_path / "objects")`, `yard.lot("4")`, `rid = yard.approved((FLANGE, "10"))`); the key is `cur_core_record.key` of `rid`. Not `seed_path`: its item has no project item row.

## Acceptance
`just check`; `just gate packages/tl-cli/tests` prints `gate: PASS`.

## Tests to add (`test_req_write.py`)
- `test_fulfil_prints_each_line_and_the_shortage_key`: stock 4, asked 10: `line 1  issued 4  fulfilled 4  short 6 EA`, one `shortage ` line.
- `test_fulfil_with_line_and_quantity_issues_only_that`: `--line 1:1`.
- `test_a_full_fulfil_prints_no_shortage_line`
- `test_a_repeated_or_zero_line_is_refused_before_the_ledger`: `--line 1 --line 1`, `--line 1:0`, `--line x`: exit 1, event count unchanged.
- `test_fulfil_of_an_unknown_key_says_no_requisition`
- `test_a_viewer_may_not_fulfil`: an account without the word (`world.person("val", ("user",), grant="viewer")`): exit 1, `forbidden`, no event.

## Report requirements
Deviations first; the two command outputs, at most 5 lines each.

## Escalation triggers
`Yard` cannot be used from the CLI tests; the payload lacks a named field; a test outside Allowed paths fails for the new verb.

## Blocked

## Decision
