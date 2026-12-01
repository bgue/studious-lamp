# P2-TOOLS-R3b report: pypdf 6.21.4 and tl-extract
Venv: pypdf 6.21.4 confirmed (`uv sync --all-packages` first). My R3 run used a stale 6.21.0 venv.
Cause: 6.21.4 `_read_standard_xref_table` checks the declared table size against the file with `_utils.get_stream_size`, which calls `stream.getbuffer()`. `_BudgetStream.getbuffer` refused every call (it guards the repair paths that copy the file), so any classic xref table was `damaged_pdf`/"cross-reference table is damaged". No fixture was malformed.
Fix (review F1, F3): `getbuffer` returns `_SizeOnly` (`nbytes`, context manager, `__bytes__` raises `_NeedsRepair`, no buffer protocol): the size is given, a copy is a repair; no frame check, no pypdf-private name. Floor `pypdf>=6.21.4` (tl-extract), lock line only. Hostile test `[getbuffer]` now asserts `bytes(getbuffer())` raises (the old assert, that the call itself raises, is no longer the guarantee).
Test: size view works, `bytes` and `memoryview` refused; mutant `__bytes__` returns b'' killed (3 fail).
Run: tl-extract tests 549 passed; documents renditions + test_api_page1 24 passed; `just audit-deps` clean; `just check` green.
