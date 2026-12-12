# P2-MOD2-T10 — a restricted Models record in the generic confidentiality walks (Q19)

Status: ready (r5; S6 and S7 merged)
Tier: haiku
kind: ticket
review: full
Labels: tests
Depends on: S6 (merged), S7 (merged)
Branch: `p2/mod2-t10-walk-model`
Approver: none (tests and test support only; no product code)

## Goal
The two generic confidentiality walks hold one stored model on the walk's restricted document, so the Models routes and tools are walked against a hidden Models record as five readers: the controller and the admin read it; the user, the other user and the agent get exactly what an id that names nothing gets. A leak of the model's id or its title text anywhere in the walk fails it.

## Brief references (pasted, abridged)
- Q19 (plan): "a restricted Models record is seeded into the generic walks of `tl-api` and `tl-mcp`". Q1 A: a restricted model is a stored model on a restricted document; there is no class command; the model is hidden with its document (`SUBJECT_LINKS`). `tl_testkit.models.world.restricted_model(world, title, number)` does this for the Models tests (it needs a `World`, which creates its own accounts: do NOT use it in the walks).
- The walks' cast (`tl_testkit.api.walk.MAY_READ`): `ctl` (document controller) and `boss` (admin) read the restricted document (kind `document`); `bob`, `amy` and `bot` do not. So the model's kind `model` goes into `MAY_READ` for `ctl` and `boss` only. The walk seed holds the restricted document at `seed.ids["document"]` (the MCP walk: `hidden.ids["document"]`).
- Reader results to prove: `GET /models` lists it for `ctl` and `boss`, never for `bob`, `amy`, `bot` (the agent holds `models.view`, an agent action since S5, and reads as the lowest clearance); `GET /models/{id}` is 200 for `ctl` and `boss`, and for the others byte-equal (status and body, apart from the id) to the answer for `FAKE_ID`. MCP: `list_models` and `get_model` for `user:bob` and `agent:triage`.
- D32 (cut, Q10): the walk does NOT write an `xref` to the model and does not turn `TL_LOCATOR` on. The locations route is already walked with the five readers (S5, S7 tests, the twin walk pin) and clause 3 and 9 of the demo (T11) prove the restricted hit. The twin walk is not touched.

## Interfaces (verbatim from repo)
```python
# tl_testkit/api/walk.py (read): MAY_READ: dict[str, set[str]]; Seed(ids, numbers, extra_ids, tokens);
#   hidden_markers(seed_data, reader) -> (tokens, ids)   # loops fixed kinds: ("restricted", ..., "loadrun")
#   candidates(seed_data): "model_id": all_ids  (already walks every seeded id)
# tl_mod_models.commands.RegisterModel(actor, source, scope, title, storage="stored", document_id=...)
# tl_mod_models.handlers.handle_register_model(uow, cmd)  -> result with .stream_id
# World.document in tl_testkit/models/world.py shows the pattern: `with cf.system_view(), open_uow(db) as uow: handle_...(uow, Cmd(...))`
```

## Build
1. New `packages/tl-testkit/src/tl_testkit/models/walk_seed.py`: `MODEL_TOKEN = "MODELWALKTOKEN"` and `seed_restricted_model(db: DbTarget, document_id: str, scope: str = "project:P123") -> str`: inside `cf.system_view()` and `open_uow(db)` call `handle_register_model` with `RegisterModel(actor="user:ctl", source="test", scope=scope, title=f"{MODEL_TOKEN} stored", storage="stored", document_id=document_id)`; return the model id (`str(made.stream_id)`). No access check is run here on purpose (it is seeding, like `World.document`).
2. `tl_testkit/api/walk.py`: `MAY_READ["ctl"]` and `["boss"]` gain `"model"`; `hidden_markers` also treats kind `"model"` (ids from `seed_data.ids`/`extra_ids` as for the others), skips a kind the seed does not hold (`seed_data.ids.get`; other tests call `seed` without a model), and adds `MODEL_TOKEN` to the tokens when `"model"` is not in the reader's set and the seed holds a model. No change to `seed()` (other test files call it) and none to `walk_every_get_route`.
3. `packages/tl-api/tests/test_confidentiality_walk.py`: the `seeded` fixture calls `seed_restricted_model(harness.target or harness.db, seed.ids["document"])` and stores the id in `seed.ids["model"]`. Add `test_the_restricted_model_is_listed_and_read_only_by_those_who_may` (parametrized over `sorted(MAY_READ)`): list and detail as above, and the byte-equality for the readers who may not. The existing walk tests must pass unchanged.
4. `packages/tl-mcp/tests/test_confidentiality_walk.py`: the `world` fixture seeds it after `seed_week`, `hidden.ids["model"] = <id>`; `bad_tokens` gains `MODEL_TOKEN`; `bad_ids` already takes every `hidden.ids` value that does not start with `open` or `transmittal` (check that the new key is included, else add it). Add one test: `list_models` for both walked actors does not name the model, and `get_model` of it equals `get_model` of `FAKE_ID` apart from the id.

## Context (read these, nothing else)
- `packages/tl-testkit/src/tl_testkit/api/walk.py` (lines 30 to 140, 180 to 292), `packages/tl-testkit/src/tl_testkit/models/world.py` (lines 85 to 130 only), `packages/tl-modules/models/src/tl_mod_models/routes.py` (lines 100 to 200), `packages/tl-api/tests/test_confidentiality_walk.py` (lines 40 to 60, 133 to 170), `packages/tl-mcp/tests/test_confidentiality_walk.py` (lines 44 to 86, 125 to 200)
may explore: none

## Allowed paths
- `packages/tl-testkit/src/tl_testkit/models/walk_seed.py` (create), `packages/tl-testkit/src/tl_testkit/api/walk.py`
- `packages/tl-api/tests/test_confidentiality_walk.py`, `packages/tl-mcp/tests/test_confidentiality_walk.py`
- `docs/reports/P2-MOD2/T10.md` (create)
Not allowed: product code, `tests/confidentiality/*` (the twin walk and its pin), any other test that calls `seed`, a new access word or role, `confseed.py`.

## Acceptance
```
just check
just gate packages/tl-api/tests/test_confidentiality_walk.py packages/tl-mcp/tests/test_confidentiality_walk.py tests/confidentiality/test_twin_walk.py
```
Expected: clean; `gate: PASS` and the twin walk pin unchanged (it does not seed a model; if a count moves, stop). The orchestrator runs the Postgres parity of the API walk file detached; do not run it. Run each command once and paste the last lines; name the walk's call counts before and after.

## Report requirements
Deviations first; diff stat; counts; one mutation line: seed the model on the open document instead of the restricted one and the new test fails.

## Escalation triggers
Stop and report *Blocked* as a finding (`F1 HI file:line`, the route or tool, the reader) if any walk or new test shows the model's id or title text to a reader who may not read it. Never fix product code, never weaken a walk or drop a reader. Also stop if `handle_register_model` refuses the seed (say the text), or if another test file starts failing because of the new `MAY_READ` kind (name it).

## Blocked
(implementer writes here)

## Decision
r5 supervisor: D26 asked for a stale `xref` and `TL_LOCATOR=xref` in the walk; cut (D32, Q10 cut order) as a second proof of what S5, S7 and the demo already prove, and because it would pull `without_xref_guard`, a pset and the locator env into a Haiku ticket. The helper uses the handler directly under `system_view()`, as `World.document` does, so no access word or account is needed in the walks.
