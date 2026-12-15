# P2-MOD3 PINFIX2

Deviations: none. Test and data files only; no production code, no new interface, ratchet list untouched.

## Changes
1. `packages/tl-web/tests/test_web_imports.py`: `tl_core.locators.contract` added to the allowed import
   prefixes (comment: two refusal types of the locator contract, pure). Fixes the T9b2 import at
   `viewer_open.py:37` (`BadCursor`, `LocatorUnavailable`).
2. `tests/tools/proposable_exclusions.toml`: `AttachView` added as an exclusion under a P2-MOD3 S1 models
   comment, with the ruled reason (a person attaches from the viewer button; the agent path is create only,
   `propose_create_from_fragment`; an agent attach is not offered). This is the existing mechanism
   (`load_exclusions` in `tests/services/test_module_conformance.py` reads this file); the models
   `ModuleSpec` has no exclusion field, so nothing in `module.py` changed.

## Grep for similar pins
`CreateFromFragment` / `AttachView` appear in `proposable_exclusions.toml` only as a comment (VP2 S4 line),
in the models `module.py` and `test_module_spec.py` (which already asserts `AttachView` is not proposable
and carries `models.annotate`), and in api, mcp, web and core tests that exercise them. No other
conformance table lists a command pin that lacks `AttachView`.

## Gate
- `just check`: pass (after wrapping one over-long comment line).
- `just gate tests/services packages/tl-web/tests/test_web_imports.py packages/tl-modules/models/tests/test_module_spec.py`:
  728 passed, gate PASS.
- `just gate-pg`: skipped, `tests/services/test_module_conformance.py` has no Postgres parametrisation.
