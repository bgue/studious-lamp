# P2-TOOLS-R3b report: pypdf 6.21.4 and tl-extract
Venv: pypdf 6.21.4 confirmed (`uv sync --all-packages` first). My R3 run used a stale 6.21.0 venv.
Cause: 6.21.4 `_read_standard_xref_table` checks the declared table size against the file with `_utils.get_stream_size`, which calls `stream.getbuffer()`. `_BudgetStream.getbuffer` refused every call (it guards the repair paths that copy the file), so any classic xref table was `damaged_pdf`/"cross-reference table is damaged". No fixture was malformed.
Fix: `getbuffer` returns the view (no copy) only when called from `get_stream_size`; any other caller (`get_stream_data`, the repair paths) still raises `_NeedsRepair`, and an unknown caller fails closed. Work budget, refusals and logger isolation untouched; no hostile test changed.
Test: `test_the_budget_stream_gives_a_size_view_but_never_a_copy_of_the_file`; mutant "allow every caller" killed (3 hostile tests fail).
Run: tl-extract tests 549 passed; documents renditions + test_api_page1 24 passed; `just audit-deps` clean; `just check` green.
Note: the guard names a pypdf-internal function; a pypdf bump that renames it fails closed (damaged_pdf), and the tests show it.
