# P2-VP2-T26 — give ModelsRuleError and ModelsStateError their own rows in the API error table (done-gate r9, group C)

Status: ready (r9, supervisor)
Tier: haiku
review: full
Labels: api
Depends on: S4, T10 merged
Branch: `p2/vp2-t26-models-error-rows`
Approver: none (a dependency line named below; precedent P2-VP2-T10b)

## Goal
`test_error_table.py::test_every_service_error_has_its_own_row` requires every `ServiceError` subclass to have a row in `tl_api/errors.py`. S4 wrote `tl_mod_models/errors.py` on the assumption that a subclass answers through its parent's row ("no registry line is added"); the test says otherwise (the failure names `ModelsStateError` and `ModelsRuleError`). Add the two rows with the statuses their parents answer today, so no answer changes status; the codes become `models_rule` and `models_state`.

## Interfaces (verbatim)
```python
# packages/tl-modules/models/src/tl_mod_models/errors.py
class ModelsRuleError(UnsupportedFieldError): ...   # parent row: unsupported_field 422
class ModelsStateError(InvalidStateError): ...      # parent row: invalid_state 409
# packages/tl-api/src/tl_api/errors.py (pattern)
s(scf.ScaffoldRuleError, "scaffold_rule", 422),
s(scf.ScaffoldStateError, "scaffold_state", 409),
```

## Context (read these, nothing else)
- `packages/tl-api/src/tl_api/errors.py` (imports lines 20-50; the scaffold block near line 413)
- `packages/tl-modules/models/src/tl_mod_models/errors.py`
- `packages/tl-api/pyproject.toml` (dependencies, lines 1-35)
- `packages/tl-api/tests/test_error_table.py`

## Allowed paths
- `packages/tl-api/src/tl_api/errors.py`
- `packages/tl-api/pyproject.toml` (one dependency line, named here: `"tl-mod-models",` after `"tl-mod-materials",`... keep the list's order of the neighbours)
- `uv.lock` (only what `uv lock --offline` rewrites for the tl-api entry; precedent T10b)
- `docs/reports/P2-VP2/T26.md` (create)

## Steps
1. In `errors.py` add `from tl_mod_models import errors as mdl` in the import block in alphabetical place (after `tl_mod_materials`, before `tl_mod_permits`).
2. After the scaffold block add `# --- models module (P2-VP2): the registered 3D models ---` and `s(mdl.ModelsRuleError, "models_rule", 422),` and `s(mdl.ModelsStateError, "models_state", 409),`.
3. Add `"tl-mod-models",` to the tl-api dependencies; run `uv lock --offline` then `uv sync --frozen --all-packages` (a stale metadata failure right after the edit is not a code fault, TRAPS).
4. Do not touch `docs/reference/openapi.baseline.json` (the orchestrator renews it at DONE); say in the report whether `test_openapi_baseline.py` passes.

## Acceptance
```
just check
just gate packages/tl-api/tests/test_error_table.py packages/tl-api/tests/test_api_models.py packages/tl-api/tests/test_openapi.py packages/tl-api/tests/test_openapi_baseline.py packages/tl-api/tests/test_declared_dependencies.py packages/tl-api/tests/test_import.py packages/tl-modules/models/tests
```
Expected: `gate: PASS`.

## Tests to add
None (`test_every_service_error_has_its_own_row` is the test; paste its pass line).

## Report requirements
Standard report, at most 40 lines; first line deviations or none; the `git diff --stat` of `uv.lock` (only the tl-api entry may change).

## Escalation triggers
- Stop if the lock rewrite touches any entry other than tl-api.
- Stop if `tl_api.errors` importing `tl_mod_models.errors` makes an import cycle (report the traceback tail).

## Blocked
## Decision
