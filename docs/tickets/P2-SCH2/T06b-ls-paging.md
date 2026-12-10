# P2-SCH2-T06b — `tl certified ls` pages and says so (no silent cut at 1000)

Status: staged r6 (D22; T06 merged @b936a93, p2/sch @0713afe)
Tier: haiku
Kind: ticket
Review: full
Labels: cli
Depends on: T06 merged
Branch: `p2/sch-t06b-ls-paging`
Worktree: `/home/user/wt/sch/t06b` (from `p2/sch`)

## Goal
`tl certified ls` takes `--limit` and `--offset` like `activities` does, and a page that is not the whole list ends with the same
footer line, so a list longer than the page is never cut silently. No other command changes.

## Rules
- Add to `ls` the two options already defined in the file: `limit: _Limit = certified.DEFAULT_ROWS`, `offset: _Offset = 0`; pass both to
  `certified.certified_list(..., limit=limit, offset=offset)` (it already takes them and returns `total`, `offset`, `next_offset`).
- Footer: the rule of `_table_text` (file lines 129-144) moves into one helper `_footer(total, offset, shown, next_offset) -> str | None`
  that both `_table_text` and `ls` call. Exactly: no footer when the page is the whole (`offset == 0` and `next_offset is None`);
  else `rows a-b of n` (a = offset + 1, b = offset + shown), or `rows 0 of n` when the page is empty but `n > 0`; then
  `, next --offset k` when `next_offset` is not None. `activities` and `relationships` output stays byte-identical (their test
  `test_a_partial_page_ends_with_the_footer_line` is the guard).
- `total == 0` still prints `none` and exits 0 (also with `--offset`).
- `ls` has one format (lines); the footer is its last line. Never printed for a whole list.
- `--limit 5001` is a usage error (exit 2), as for the other commands. Never clamped.
- The line format of a header row is unchanged.

## Interfaces (verbatim)
```python
# certified_cli.py
_Limit = Annotated[int, typer.Option("--limit", min=1, max=certified.MAX_ROWS, help="Rows per page (at most 5000).")]
_Offset = Annotated[int, typer.Option("--offset", min=0, help="Rows to skip.")]
# certified.py
def certified_list(conn, scope, *, schedule=None, kind=None, status="current", as_of=None,
                   limit=DEFAULT_ROWS, offset=0) -> CertifiedList   # .rows .total .offset .limit .next_offset
```

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_cli.py` lines 28-45, 125-146, 214-256
- `packages/tl-cli/tests/test_cli_certified.py` lines 1-135 (helpers `run`, `certify`, `listing_keys`, the cast) and 255-268
- `docs/reports/P2-SCH2/T06.md` (the open question this closes)
may explore: none

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_cli.py` (edit)
- `packages/tl-cli/tests/test_cli_certified.py` (edit: add tests, change none)
- `docs/reports/P2-SCH2/T06b.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
uv run ruff check packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
uv run pyright packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
just gate packages/tl-cli/tests/test_cli_certified.py packages/tl-cli/tests/test_module_cli_groups.py
```

## Tests to add (`test_cli_certified.py`, three certifications of MAIN so `--status all` lists three)
1. `--status all --limit 1` prints one header line then `rows 1-1 of 3, next --offset 1`; `--offset 2 --limit 1` prints the last
   line then `rows 3-3 of 3` (no `next`); pages walked by the printed `next --offset` give the keys of `listing_keys(status="all")`
   in order, each once.
2. `--offset 9` prints `rows 0 of 3` and exits 0; the whole list (default limit) prints no `rows` line; nothing certified prints
   `none` also with `--offset 1`.
3. `--limit 5001` exits 2 and `--limit 0` exits 2.

## Report requirements
Standard report; the footer lines printed in test 1.

## Escalation triggers
- Stop and write *Blocked* if `activities` or `relationships` output changes by one byte.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
