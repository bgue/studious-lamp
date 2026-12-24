# AO1 the API description does not depend on load order   kind: piece   review: full   base: p2/register

Seen: `just gate packages/tl-modules/techreg/tests packages/tl-api/tests/test_openapi*.py` in one process: 4 failures, `TraceNode.direction: anyOf alternative
removed or changed`. Alone they pass. Cause: `typing` keeps a bounded cache in which `Literal["in", "out"] | None` equals `Literal["out", "in"] | None`; the first
one made wins until it is dropped. So the committed `openapi.json` holds `["in", "out"]` for `Movement` and `["out", "in"]` for `TraceNode` by luck of the import order.

1. One order per set of values wherever a model field, route parameter or command field uses it: `("out", "in")` in `materials/handlers/movements.py:98` and
   `correspondence/domains.py:110`; look at `("both", "out", "in")` in `tl_tui/trace_text.py:15` and the `("admin", "controller", "user")` lists of four modules
   (change them only if they reach the document). `tl_mod_models/tools.py` is not touched (viewers).
2. `tl_api/openapi.py` `--compat`: the order of an `enum` list is not a change, at any depth, inside `anyOf` alternatives too. A removed or added value is judged as before.
3. Test in `dev/tests` or `tests/contract`: no two `Literal[...]` in `packages/*/src` hold the same values in a different order, but for a short named list with a reason.
4. `openapi.json` and the baseline: regenerate, and report the exact lines (expected: the order in `Movement` only). The orchestrator commits the baseline.

Tests: the mixed run above; compat with a reordered enum passes, with a removed and an added value as before (nested too). Mutants: sentinel, plus 1 on item 2.
Gate: `just check`; `just gate` on the mixed run, tests/contract, the materials and correspondence command tests.
