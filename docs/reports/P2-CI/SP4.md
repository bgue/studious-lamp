# P2-CI-SP4: pypdf and docutils upgrades

## Deviations
- Root `pyproject.toml` gained the override `docutils>=0.23.1` (file not named by the spec). sphinx 9.1, the last
  release for Python 3.12, requires `docutils<0.23`; without the override uv moved `linkml` to 1.9.1 on 3.12.
  sphinx only comes with linkml (via sphinx-click) and nothing here runs it; sphinx itself was not built with.
- Gate is not green: one failure, the owner-held compat baseline (below).

## Versions
`pypdf` 6.21.4 to 7.3.1, `docutils` 0.22.4 to 0.23.1 (one version). No other package moved. pillow unchanged.

## Guards in `pdfinfo.py` on pypdf 7.3.1
Checked against the installed package (diff with 6.21.4), the changelog 7.0.0 to 7.3.1 and the tests.

| Guard | Result |
|---|---|
| Byte scan `check_pdf_bytes` | independent of pypdf; tests pass |
| `_BudgetStream` whole-file refusal (`getbuffer`) | **no longer bound**: 7.3 repair paths use `read(-1)`; 2000 bad xref entries were read. Fixed: `read(-1)` from offset 0 is a repair. Covers `_rebuild_xref_table` too, which 6.21.4 allowed |
| `getbuffer`, `getvalue`, `readlines` | kept (`getbuffer` is used by pypdf 7.2, the floor) |
| Operation budget `MAX_STREAM_OPS` | **no longer bound for hex strings**: 7.3 reads 256 bytes a call; a 30 MB title was read at 157 MiB peak. Fixed: pypdf's chunk size set to 1 (private constant; a test fails if it stops working) |
| Byte budget | holds |
| `strict=True`, `_OutOfBudget` not an `Exception` | tests pass |
| `apply_configuration` limits | all seven names still exist; new limits are on paths not called; brotli is not new and not installed |
| Page count from `/Root/Pages/Count`, dropped logs | tests pass |

No limit raised, no refusal text changed. One test docstring naming 6.21.4 reworded; no assertion changed.
New tests: hex title over budget; oversized `/ToUnicode` map, plain and expanding (read, never decoded).

## Commands
- `just check`: ruff, format, pyright (0 errors), generate check, pin manifest, check-pins ok; `tl_schema.compat`
  fails (`Permit.Requested`, owner-held). By hand: `openapi --check` fails (stale, owner-held), `openapi --compat`
  ok, `check_licences.py`: `licences ok`.
- `just gen`: no diff. `just audit-deps`: 1 finding, pillow 13.0.0 CVE-2026-137940.
- `just gate packages/tl-extract/tests packages/tl-schema/tests`: `part 1: exit 1, 1 failed, 1617 passed in 939.52s`;
  `FAILED packages/tl-schema/tests/test_compat.py::test_committed_baseline_matches_generated_schemas`;
  `gate: FAIL` (also `no memory cap (systemd-run unavailable)`).

## Mutants (`test_pdfinfo.py`, `test_pdf_hostile.py`)
Sentinel (page count +1) killed. 4/4 killed: operation budget, byte budget, hex chunk size, `read(-1)` rule.

## Blocked
Nothing. Owner-held: compat baseline and openapi.json.
