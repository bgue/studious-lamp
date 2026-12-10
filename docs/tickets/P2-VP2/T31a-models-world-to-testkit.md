# P2-VP2-T31a — move the Models test world into tl-testkit (done-gate r9, group G, part 1 of 2)

Status: ready (r9, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: S4 merged
Branch: `p2/vp2-t31a-models-world`
Approver: none (test support only)

## Goal
`dev/tests/test_no_cross_dir_sys_path.py` refuses a test that loads a helper from another directory by path: it names `test_api_models.py:40`, `test_web_models_page.py:37`, `test_web_reads_models.py:36` (`spec_from_file_location(... WORLD_FILE)` of `packages/tl-modules/models/tests/models_world.py`). Its own message gives the rule: the helper goes to `packages/tl-testkit` (`tl_testkit.<group>.<module>`) and is imported. This part moves the file and fixes the module's own tests (the same directory, so they only change the import); T31b changes the three cross-directory loaders. This is the fix the test asks for, not a new pin.

## Interfaces (verbatim)
```python
# today, packages/tl-modules/models/tests/models_world.py (178 lines, imports only src packages)
FIXTURES = Path(__file__).resolve().parents[4] / "schema" / "fixtures"
# the module's tests import:
from models_world import World, LOCATOR, ...
# precedent: packages/tl-testkit/src/tl_testkit/qr/{__init__.py,qr_world.py}; imported as tl_testkit.qr.qr_world
```

## Context (read these, nothing else)
- `packages/tl-modules/models/tests/models_world.py`
- `packages/tl-modules/models/tests/conftest.py`
- `packages/tl-testkit/src/tl_testkit/qr/__init__.py` (the empty-package precedent)

## Allowed paths
- `packages/tl-modules/models/tests/models_world.py` (delete, by `git mv`)
- `packages/tl-testkit/src/tl_testkit/models/__init__.py` (create, the same docstring style as `qr/__init__.py`)
- `packages/tl-testkit/src/tl_testkit/models/world.py` (create by `git mv`)
- `packages/tl-modules/models/tests/{conftest.py,test_cli.py,test_commands.py,test_viewpoint.py,test_projectors.py,test_confidentiality.py,test_views.py}` (the import line only)
- `docs/reports/P2-VP2/T31a.md` (create)

## Steps
1. `git mv packages/tl-modules/models/tests/models_world.py packages/tl-testkit/src/tl_testkit/models/world.py`; create the package `__init__.py`.
2. In `world.py` change `FIXTURES` to `Path(__file__).resolve().parents[5] / "schema" / "fixtures"` (the file is one level deeper: tests dir parents[4] was the repo root; `src/tl_testkit/models/` puts it at parents[5]); verify by running the module's tests. Update the module docstring's first line only if it names the old path.
3. In the seven files replace `from models_world import X` by `from tl_testkit.models.world import X` (same names). In `conftest.py` also delete the `sys.path.insert(0, str(Path(__file__).parent))` line and any import (`sys`, `Path`) it leaves unused, and the `# noqa: E402` on the moved import.
4. Do not touch `packages/tl-api/tests`, `packages/tl-web/tests` (T31b) or any other file.

## Acceptance
```
just check
just gate packages/tl-modules/models/tests dev/tests/test_gate_coverage.py
```
Expected: `gate: PASS` (185 tests in the module part). `dev/tests/test_no_cross_dir_sys_path.py` still fails on the three loaders until T31b; say so in the report.

## Tests to add
None (the module's 185 tests exercise the moved file).

## Report requirements
Standard report, at most 30 lines; first line deviations or none.

## Escalation triggers
- Stop if `just check` complains about the `tl_testkit` import in a way an import-boundary rule explains (report the rule name).
- Stop if any other file imports `models_world` (grep the repo, `.venv` excluded; T31b names the only three others).

## Blocked
## Decision
