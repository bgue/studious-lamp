# P2-VP2-T10b — Models reads for the web (`WebReadClient`)

Status: ready (r6; T10 merged at 406b5b13, routes checked against the report: names and parameters match).
Tier: haiku
review: full
Labels: web, tests
Depends on: T10 merged (done)
Branch: `p2/vp2-t10b-models-web-reads`
Approver: none

## Goal
The web reads Models the way it reads requisitions: two methods of `WebReadClient`, `list_models` and `get_model`, that call T10's route functions after the same authorizer checks, so a page can show nothing the JSON route would not. T11 builds the list page on them. `tl-web` also declares the dependency it now imports (the declared-dependency test fails otherwise; the precedent is P2-VP1-T03, `83ec7492`).

## Brief references (pasted, abridged)
- Pattern to copy: `tl_web/reads.py` `_call_requisitions` (lines 621 to 639) and `list_requisitions` (641 to 661): the helper runs `authorizer.authorize(principal, word, path)` and `ctx.authorize(actor, word, path)` for the module's view word, then the route's own `_view_reader(project, ctx, actor, principal)`, then `route(ctx=..., actor=actor, **params)`, all inside `self._request_context.copy().run(...)`.
- T10's routes (`tl_mod_models.routes`): `models_list(ctx, actor, project, status, storage, limit, after) -> list[ModelBody]`, `models_get(ctx, actor, model_id, project) -> ModelDetail`; `VIEW_WORD = "models.view"`; `_view_reader` as in requisitions. Read T10's report for the parameter names as built; they win over this text.
- `MIRRORS` maps a method name to the route's `operation_id`: add `"list_models": "models_list"` and `"get_model": "models_get"`.

## Build
1. `packages/tl-web/pyproject.toml`: add `"tl-mod-models",` to `dependencies`, after `"tl-mod-requisitions",`. `uv.lock`: run `uv lock --offline` (or bare `uv sync`, as S4 did) and commit only the `tl-web` entry change; any other change to `uv.lock` is *Blocked*.
2. `tl_web/reads.py`: import `from tl_mod_models import routes as models_routes`; `_call_models` (a copy of `_call_requisitions` over `models_routes.VIEW_WORD` and `models_routes._view_reader`, with the same pyright ignore); `list_models(project, *, status=None, storage=None, limit=50, after=None)` and `get_model(project, model_id)`, each with a one-line docstring and the return type of the route body; the two `MIRRORS` rows; a section comment `# --- models (P2-VP2) ---`. Add the bodies' names to the `TYPE_CHECKING` block only if pyright asks.
3. `packages/tl-web/tests/test_web_reads_mirror.py`: the count pin 59 becomes 61; the `endpoint.__module__.startswith((...))` tuple gains `"tl_mod_models.routes"`; `cases()` gets `list_models` (`((P,), {}, {"project": P})`) and `get_model` with an unknown id, and `get_model` goes into `ABSENT` (this world holds no model: route and mirror both refuse with the same 404).
4. `packages/tl-web/tests/test_web_reads_models.py` (create, about 100 lines): load the Models world by path as `packages/tl-api/tests/test_api_models.py` (T10) does, then check against a web app: `list_models` equals the JSON route's rows for each reader (`uma` low, `dora` controller, `ada` admin; the agent token `bot` refused; r5 decision: no no-role reader); a hidden model is absent from the list and `get_model` raises the same `RecordNotFoundError` as an unknown id (compare the text); the external model carries the notice; `UnsupportedRead` is still raised for a name that is not a mirror.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/reads.py` (lines 1 to 135 and 621 to 661); `packages/tl-web/tests/test_web_reads_mirror.py`; `packages/tl-web/tests/test_declared_dependencies.py`; `packages/tl-modules/models/src/tl_mod_models/routes.py` (T10); `packages/tl-api/tests/test_api_models.py` (T10: the world loader and seeds); `docs/reports/P2-VP2/T10.md`
may explore: none

## Allowed paths
- `packages/tl-web/pyproject.toml`, `uv.lock` (the one `tl-web` line)
- `packages/tl-web/src/tl_web/reads.py`
- `packages/tl-web/tests/{test_web_reads_mirror.py,test_web_reads_models.py}`
- `docs/reports/P2-VP2/T10b.md` (create)
Not allowed: `routers.py`, any page, `tl_mod_models` (T10's), `tl_api`, any other `pyproject.toml`.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_web_reads_models.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_imports.py
```
Expected: clean, `gate: PASS`. Run each once; paste the last lines. If `test_web_imports.py` fails because `tl_mod_models` is not an allowed import of `tl_web`, add `tl_mod_models` to its allowed prefixes with the smallest change and list it (rule 12).

## Tests to add
As step 4. Report: deviations first, the diff stat, the `uv.lock` diff (it must be 1 to 3 lines).

## Escalation triggers
Stop and report *Blocked* if: T10's routes differ from the above in a way the report does not explain; `uv.lock` changes beyond the `tl-web` entry; the mirror test asks for a read the client lacks.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: split out of T10 by the section 6 check (routes, a dependency edit, two test files and a client in one ticket pass 400 lines and 5 files). D11 changes for this one edit: `pyproject.toml` and `uv.lock` were S4's alone; S4 is merged, and the declared-dependency test forces the `tl-web` line.

r6 supervisor: T10 as built: `models_list(ctx, actor, project, status, storage, limit, after)` limit 1 to 200 default 50; `models_get(ctx, actor, model_id, project)`; `VIEW_WORD = "models.view"`; unknown, hidden, other-project and malformed id all answer 404 `record_not_found` "no such model". Count pin is 59 now (checked). The world for the test is `packages/tl-api/tests/test_api_models.py` (`load_world`, `seed`); retire needs `rob`.
