# P2-VP2-T31b — the three cross-directory loaders import the Models world (done-gate r9, group G, part 2 of 2)

Status: ready (r9, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: T31a merged
Branch: `p2/vp2-t31b-models-loaders`
Approver: none (test only)

## Goal
After T31a the Models test world is `tl_testkit.models.world` (same names: `World`, `register`, `stored`, `call`, `scalar`, `ELSEWHERE`, `LOCATOR`, `OTHER_SCOPE`, `PASSWORD`, ...). Three tests still load the old file by path; `dev/tests/test_no_cross_dir_sys_path.py::test_no_test_or_conftest_puts_another_directory_on_sys_path` names them. Replace each loader by an import.

## Interfaces (verbatim, the three loaders, same shape)
```python
WORLD_FILE = ROOT / "packages" / "tl-modules" / "models" / "tests" / "models_world.py"
def load_world() -> ModuleType:
    spec = importlib.util.spec_from_file_location("models_world", WORLD_FILE)
    ...
mw = load_world()        # test_api_models.py; the web tests name it differently, read each file
```

## Context (read these, nothing else)
- `packages/tl-api/tests/test_api_models.py` (lines 1-50)
- `packages/tl-web/tests/test_web_models_page.py` (lines 1-60)
- `packages/tl-web/tests/test_web_reads_models.py` (lines 1-60)

## Allowed paths
- `packages/tl-api/tests/test_api_models.py`
- `packages/tl-web/tests/test_web_models_page.py`
- `packages/tl-web/tests/test_web_reads_models.py`
- `docs/reports/P2-VP2/T31b.md` (create)

## Steps
1. In each file delete `WORLD_FILE`, `load_world` and the assignment that calls it, and add `from tl_testkit.models import world as <the name the file used for the module>` (keep each file's own alias so no other line changes; sort the import into the existing block). Delete imports (`importlib.util`, `ModuleType`, `Path`, `ROOT`) that become unused, and a `ROOT` only if nothing else uses it.
2. Update the docstring lines that name `models_world.py` "loaded by path" to say `tl_testkit.models.world`.
3. Nothing else changes; no assertion is touched.

## Acceptance
```
just check
just gate packages/tl-api/tests/test_api_models.py packages/tl-web/tests/test_web_models_page.py packages/tl-web/tests/test_web_reads_models.py dev/tests/test_no_cross_dir_sys_path.py
```
Expected: `gate: PASS`.

## Tests to add
None.

## Report requirements
Standard report, at most 25 lines; first line deviations or none.

## Escalation triggers
- Stop if T31a is not in your tree (`tl_testkit/models/world.py` missing).

## Blocked
## Decision
