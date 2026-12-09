# P2-VP2 S5 (MOD-1, part 2) — Models class rules, the external notice and the read views

Status: ready (r3: rewritten against the merged S4; dispatch in b2)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S4 merged (done, 2ec3ccae). Read the S4 diff of `packages/tl-modules/models/` only: `git diff 3ea8c31e..2ec3ccae -- packages/tl-modules/models`
Branch: `p2/vp2-s5-models-rules` (the harness gives its own worktree path)
Approver: none beyond ADR-0033 (accepted in full) and the gate 3 line (on main). No schema change here; if one is needed, stop.

## Goal
The rules that keep external models safe to hold, and the one read path every surface uses, all inside `tl_mod_models`, no route, no web code (T10 and T11 are tickets over these views): (1) two pure rule functions; (2) the one external notice; (3) the read views completed (notice, viewpoint, filters, paging); (4) the five-reader and twin tests.

## What S4 built, and what changes (r3 decisions, supervisor)
- **There is no class-change path to hook.** No command of the module takes a class, and the `confidentiality` column of `cur_models_model` has no writer (S4 report: "forced in tests only"). So an external record is `internal` today by absence, and the S5 rule is a pure function `check_model_class` that any future class writer must call, plus a pin test that fails the day a command of the module gains a class field (see Tests). Do not add a command, a field or an event.
- **`views.py` exists** (S4: `ModelRow`, `RevisionRow`, `ScopeRow`, `list_models`, `get_model`, `revisions_of`, `list_scopes`, `get_scope`, each `(conn, scope, ..., *, viewer=LOWEST)`, hidden is absent or `None`, the filter is in the WHERE before the SQL `LIMIT 200`). Extend it; keep every S4 signature working (the CLI and S4 tests call them). The result stays `None` for hidden and missing (not an exception): T10 maps `None` to the one 404.
- **Child counts stay** (`revisions`, `scopes` on `ModelRow`: the scope count already leaves out hidden scopes; reviewed in S4). What must not exist is a *total* of models or a count taken before the filter.

## Brief references (pasted, ADR-0033 decision 4 and Sec rows S7, S10; abridged)
"An external model or scope record is class `internal` and a stricter class is refused while it is external; a `restricted` or `privileged` record may not carry an `xref` to it and a Viewpoint of it is always `internal`, so it cannot link to such a record; the record screens, the pane header, the hit list and the TUI list show **external, access not enforced by the platform** beside it." S10: "class rules refuse restricted and privileged references; the notice shows on every surface; our record still answers hidden like missing (walk and twin tests)." S7: "write refused when the model is stricter than the record; known limit: a model reclassified later leaves ids in `xref`."

## What to build
1. `rules.py` (pure, no database): the provided test pins both signatures.
   `xref_allowed(storage, model_class, record_class) -> bool`: `model_class` None means internal; false for any word outside `stored|external` and the three classes; false when the model is external and (its class is not internal or the record's class is not `internal`); false when the model's class is stricter than the record's; else true. MOD-2 calls it from the `xref` write.
   `check_model_class(storage, requested) -> str`: returns the class to store (`internal` for None); external with `restricted` or `privileged` raises `ModelsRuleError` with `MSG_EXTERNAL_CLASS = "An external model is always internal."` (new constant in `errors.py`); a word outside the three classes raises `ModelsRuleError`.
2. `notice.py`: `EXTERNAL_NOTICE = "external, access not enforced by the platform"`, `notice_for(storage) -> str | None`.
3. `views.py`: a read-only property `notice` on `ModelRow`, `ScopeRow`, `RevisionRow` (and the new row) from `notice_for(storage)` (a property, not a field, so `repr` stays comparable); `list_models(..., status=None, storage=None, limit=LIMIT, after=None)` and `list_scopes(..., limit, after)`: `status` is the lifecycle, `limit` is at most 200, `after` is the id of the last row of the previous page (keyset on `created_at, id`; an `after` that is hidden, unknown or from another project answers an empty page, the same for all three). New `ViewpointRow` (id, model_id, revision_id, model_scope_id, guid, fragment, viewpoint text, title, storage of its model, recorded_by) and `get_viewpoint(conn, scope, viewpoint_id, *, viewer=LOWEST) -> ViewpointRow | None` through the same filter (the S4 rows already hide a viewpoint with its model, its model's document and its scope's own document). A stored model and scope carry no locator; an external one carries its current address as text for display only, and nothing here fetches or links it.

## Context (read these, nothing else)
- The S4 diff above, `packages/tl-modules/models/src/tl_mod_models/{views,errors,commands}.py` and `tests/models_world.py` (the world fixtures)
- `docs/tickets/P2-VP2/provided/test_models_rules.py` (copy to `packages/tl-modules/models/tests/test_rules.py`, byte for byte, format only if the check asks)
- `packages/tl-core/src/tl_core/confidentiality.py` (the `not_hidden` family only) and `packages/tl-api/tests/test_confidentiality_walk.py` (the five-reader style; one reading only)

## Allowed paths
- `packages/tl-modules/models/src/tl_mod_models/{rules.py,notice.py}` (create), `views.py` and `errors.py` (extend)
- `packages/tl-modules/models/tests/` (create or extend), `docs/reports/P2-VP2/S5.md` (create)
Not allowed: commands, handlers, projectors, `service.py` (S4's; a gap there is *Blocked*), `schema/**`, `confidentiality.py` (S4 owns the rows), `pyproject.toml`, `uv.lock`, any other package, routes, web, MCP tools, `docs/reference/openapi*.json`.

## Tests to add
- Provided `test_rules.py` (25 cases) passes.
- Pin: no command model of the module has a field named like a class (`confidentiality`, `class`, `classification`); the failure text names this spec.
- Views as five readers (user, controller, agent, admin, system) for every view including `get_viewpoint`, each with a twin: a hidden id and a never-existing id answer the same (`None`, or the same empty page), byte for byte on `repr`; the viewpoint of a model, of a scope with a hidden own document, of an external model.
- The filter runs before the limit: a page of 2 with 3 hidden rows first still returns the next visible ones; `after` paging visits every visible row once.
- The notice is on every row of an external model, scope, revision and viewpoint and absent on a stored one; no `total` or `count` attribute on any page or list type; no network import in `views.py` (assert the module's imports).
- A stored model's rows carry no locator; an external locator is returned only to a reader who can read the model.

## Mutation cap
Sentinel (make `xref_allowed` always true: the table fails) plus at most 5 targeted mutants, 3 lines: (1) allow `restricted` records on an external model; (2) apply `LIMIT` before the filter; (3) drop the notice from `get_model`; (4) let `get_viewpoint` skip the viewer filter; (5) let an unknown `after` return the first page.

## Gate
`just check`, then once each: `just gate packages/tl-modules/models` and `just gate-pg packages/tl-modules/models/tests/test_views.py packages/tl-modules/models/tests/test_rules.py` (use the file names you create for the view tests; parity once). The whole of `packages/tl-core/tests` is not run: nothing here touches it.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-VP2/S5.md`; first line deviations or none. Name the view and rule signatures as built (T10 reads them), the paging rule, the mutation result. Commit `P2-VP2-S5: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: a view needs a schema or subject-row change; a hidden scope or viewpoint answers differently from a missing one and the cause is in `confidentiality.py` or `service.py`; the keyset needs a column that is not on the current-state table; a rule seems to need more than the values it is given.

## Blocked
(builder writes here)

## Decision
r3 supervisor: no class writer exists, so the hook is a pure function and a pin (above). When a class writer arrives (MOD-2 or a classification command), that item calls `check_model_class` and `xref_allowed`; this is noted in the report and in STATE.
