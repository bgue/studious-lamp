# T3: a null character in a path is refused, not a 500

Status: ready | Tier: haiku | review: full | Labels: api, mcp, tests | Depends on: none | Branch: `p2/ready-t3`

## Goal
Any API or web request whose decoded path holds `\x00` answers 422; the MCP tools refuse it in their parts.

## Context (read these, nothing else)
- `packages/tl-api/src/tl_api/app.py` (`create_app`, where middleware is added)
- `packages/tl-mcp/src/tl_mcp/errors.py` (`guarded`, `check_parts`)
- `packages/tl-mcp/tests/test_kit_tools.py` (world to reuse)
- `packages/tl-modules/route/tests/test_agent_reads.py` lines 100 to 125 (pins a path NUL as 404 today)

## Steps
1. New `packages/tl-api/src/tl_api/nul_guard.py`: a plain ASGI middleware. For `http` scopes, if `scope["path"]` holds
   `\x00`, answer 422 with
   JSON `{"error": "invalid_argument", "message": "the request must not hold a null character"}`. Nothing is echoed.
   Query values stay as they are: three tests pin their answers (an unknown filter or cursor matches nothing).
2. In `create_app` add it before the `AuthenticationMiddleware` line, so that it runs after authentication.
3. In `guarded`: if `"%00" in resource`, raise `ValueError("a name must not hold a null character")` before
   `ctx.authorize`.

## Allowed paths
`nul_guard.py` (create), `app.py`, `tl_mcp/errors.py`, `packages/tl-api/tests/test_api_nul.py` (create),
`packages/tl-mcp/tests/test_mcp_nul.py` (create), `packages/tl-modules/route/tests/test_agent_reads.py` (only the path case,
to 422), `docs/reports/P2-READY/T3.md`.

## Tests to add
- `test_api_nul.py`: `%00` in the project of `/projects/{p}/travelers`, `assignments`, `registers/{name}`, answers 422 with that body; the same unsigned answers 401; a literal `%2500` is not refused.
- `test_mcp_nul.py`: `list_register` and `get_register_record` with a NUL in the project give a `ToolError` with that text.

## Acceptance
```
just check
just gate packages/tl-api/tests
just gate packages/tl-mcp/tests
just gate packages/tl-modules/route/tests
just gate-pg packages/tl-api/tests
```
Expected: `gate: PASS`, no drift (OpenAPI unchanged).
