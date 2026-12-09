# P2-VP2 S5 (MOD-1, part 2) — Models class rules, the external notice and the read views

Status: staged (r2); dispatch after S4 is merged. Same brief as S4 (one Models brief, two specs).
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S4 merged (read the S4 diff only: `git diff <base before S4>..<S4 merge>` of the module package and the four rows; do not read the rest of the repository)
Branch: `p2/vp2-s5-models-rules` (the harness gives its own worktree path)
Approver: none beyond ADR-0033 (accepted in full) and the owner's gate 3 line for S4. No schema change here; if one is needed, stop.

## Goal
The rules that make external models safe to hold, and the one read path every surface uses, all inside `tl_mod_models`:
(1) class rules for external records and viewpoints (Sec10, Sec7); (2) the one external notice text and a function that
attaches it; (3) read views `list` and `get` through the viewer filter, so the CLI, the web read routes (T10) and later MCP
tools show the same thing; (4) the five-reader and twin tests. No route, no web code, no template (T10 and T11 are tickets over
these views).

## Brief references (pasted, ADR-0033 decisions 4 and 3, abridged)
"Rules: no separate setting (owner 2026-12-08: external mode is available wherever the pane is); an external model or scope
record is class `internal` and a stricter class is refused while it is external; a `restricted` or `privileged` record may not
carry an `xref` to it and a Viewpoint of it is always `internal`, so it cannot link to such a record (ordinary refusals: the actor
reads both ends); the record screens, the pane header, the hit list and the TUI list show **"external, access not enforced by
the platform"** beside it; a snapshot of it is still re-encoded and stored by us." "A viewpoint takes the class of its model
document." Sec rows: S10 "class rules refuse restricted and privileged references; the notice shows on every surface; our
record still answers hidden like missing (walk and twin tests)"; S7 "write refused when the model is stricter than the record;
known limit: a model reclassified later leaves ids in `xref` (the locations read hides the hit)".

## What to build
1. **Class rules** in the commands of S4 and wherever a record's class is changed (read how ADR-0016 changes a class; hook the
   rule where every class change passes; if there is no single place, stop and say where). Registering or revising an external
   model, revision or scope with a class above `internal`, and raising the class of an external one, are refused with one text:
   "An external model is always internal." A stored model may take any class. A Viewpoint of an external model is always
   `internal`; of a stored model it takes the model's class (S4's writer; add the external case).
2. **`xref_allowed(model, record_class) -> bool`** (pure, in `rules.py`): false when the model is external and the record's class
   is `restricted` or `privileged`; false when the model's class is stricter than the record's class. MOD-2 calls it from the
   `xref` write; test it here as a table over the five classes and both modes. It reads no record: callers pass what they read.
3. **The notice**: `EXTERNAL_NOTICE = "external, access not enforced by the platform"` and `notice_for(record) -> str | None`
   (the text for an external model, revision, scope or viewpoint of one; `None` otherwise). Every view result carries it.
4. **Read views** in `views.py`: `list_models(viewer, project, *, status, storage, limit, cursor)`, `get_model(viewer, id)`,
   `list_scopes(viewer, model_id, ...)`, `get_scope`, `get_viewpoint`. Each runs the viewer filter before `LIMIT` and before any
   count; there is no total and no count anywhere; a hidden record and a missing one answer the same (the same exception class,
   text and, for a list, the same page). Results are plain frozen dataclasses with the notice, the storage mode, the title,
   status and ids; a stored model carries no URL, an external one carries its current locator only for a reader who can read it
   (it is text for display, never fetched, never turned into a link by this module).

## Context (read these, nothing else)
- The S4 diff (above)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` decision 4 (the rules paragraph) and Sec rows S7 and S10
- `packages/tl-core/src/tl_core/confidentiality.py` (the viewer, the filter entry points, the four new rows)
- `packages/tl-api/tests/test_confidentiality_walk.py` (the walking test style: five readers, twin test; one reading only)

## Allowed paths
- `packages/tl-modules/models/src/tl_mod_models/{rules.py,views.py,notice.py}` (create), the S4 command and handler files (the class hooks only)
- `packages/tl-modules/models/tests/` (create or extend), `docs/reports/P2-VP2/S5.md` (create)
Not allowed: `schema/**`, `confidentiality.py` (S4 owns the rows; a wrong row is *Blocked*), `pyproject.toml`, `uv.lock`, any other package, routes, web, MCP tools, `docs/reference/openapi*.json`.

## Tests to add
Class-rule table (stored and external, each class, register and reclass); the viewpoint class for both modes; `xref_allowed` over all
cases; the notice is present on every view result of an external record and absent on a stored one; views as five readers with a
twin test for each view (hidden against never existed, byte for byte on the dataclass `repr` and the exception text); no count or
total field exists on any result type; the filter runs before LIMIT (a page of 2 with 3 hidden rows first still returns the next
visible ones); a stored model result holds no URL; an external locator is never fetched (assert no network import in `views.py`).

## Mutation cap
Sentinel (make `xref_allowed` always true: the table must fail) plus at most 5 targeted mutants, 3 lines: (1) allow `restricted`
on an external model; (2) count rows before the filter; (3) drop the notice from `get_model`; (4) let a Viewpoint of an external
model take the model's class; (5) skip the class hook on reclass.

## Gate
`just check`, then once each: `just gate packages/tl-modules/models packages/tl-core/tests` and `just gate-pg packages/tl-modules/models`. Nothing else.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-VP2/S5.md`; first line deviations or none. Name where the class hook sits, the function and view signatures as built (T10 and T11 read them), mutation result. Commit `P2-VP2-S5: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: a class change has no single place to hook; a view needs a schema or subject-row change; the external rule would change an existing module's behaviour; a rule seems to need more than the records it is given.

## Blocked
(builder writes here)

## Decision
(supervisor or orchestrator writes here)
