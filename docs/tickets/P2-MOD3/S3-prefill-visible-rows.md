# P2-MOD3 S3 (plan id M3) — prefill from rows the reader can read (Sec6)

Status: ready (r2 2026-12-13, plan check applied; independent of S1 and S4; wave A, dispatched last)
kind: piece
tier: builder
review: full
Labels: security
Depends on: P2-MOD2 merged (S5: `views`, `resolve`)
Branch: `p2/mod3-s3-prefill-visible-rows`
Approver: none beyond the human PR approval line the orchestrator raises for confidentiality paths (a reader of hidden rows is the risk; no core interface changes).

## Goal
One pure-ish function says what a create form may be filled with when a person hands over a fragment: a short location text from the titles of the model and scope, and the record a scope stands for (an IWP or a CWA), each only if the reader can read the source row. A value that would come from a hidden row is empty with no note, and the page that carries it is byte-identical to the page for a model that does not exist.

## Brief references (pasted, abridged)
ADR-0033 decision 3: "Prefill comes only from rows the reader can read: the model and scope titles as location text, and the record a visible link ties to the scope (an IWP or CWA) as `for_record_id`. A value that would come from a hidden row is simply empty, with no note." Sec row S6: "Prefill reads through the reader's filter; a hidden source gives an empty field and the same page bytes otherwise." Plan check F2: hidden and missing identically after the syntax check; five-reader walk on prefill.

## Built facts (tree `aa5c5dd2f`)
- `resolve.resolve_fragment(...)` returns a `Resolved` (model, scope, revision, label via `_label`/`clean_label`) or `None`, the one refusal. The label is already cleaned (`clean_label` drops control and bidi characters; at most `MAX_TITLE`).
- A scope's `link_id` (schema `scope.yaml`: "the record (an IWP, a CWA) the scope stands for") is a record id with no check that the reader can read it. Reading it back must go through the class filter (`tl_core.services.queries.get_record` as the viewer: a hidden record raises the not-found error).
- `create_ui.py` rows: `for_record_id` is a `record` field over `awp.IWP`, `awp.CWP` (requisitions); punch has `area`, `from_record_id`; RFI and inspection differ. The mapping of the answer onto each form's fields is T4a to T4d, NOT this piece.

## Design fixed by the supervisor (change only by *Blocked*)
- New file `tl_mod_models/prefill.py`: `prefill_for_fragment(uow, viewer, project, fragment_text) -> Prefill`; `Prefill` is a frozen dataclass `{location_text: str, link_record_id: str | None, link_type: str | None, link_label: str | None}`. Never raises for a refusal: every refusal (unparseable, hidden, missing, retired, foreign project) returns `EMPTY` (the same object value, all empty). No exception text carries input.
- `location_text` is `"<model title>"` or `"<model title> / <scope title>"`, at most 200 characters (cut at a character boundary, no ellipsis added), one line, only from Models rows read through `views` as the viewer. A scope the viewer cannot read gives the model title alone; a model the viewer cannot read gives `EMPTY` (the whole fragment is refused by `resolve`).
- `link_record_id` is the scope's `link_id` only when (a) the record exists and the viewer can read it through the filter (`tl_core.services.queries.get_record_by_id` as the viewer; a hidden id and a missing id are the same), (b) its type is one of `awp.IWP`, `awp.CWP`, `awp.CWA` (the three exist; the requisition field takes IWP or CWP only, so T4a drops a CWA link: this function returns `link_type` and leaves the choice to the form), and (c) it is in the same project. Otherwise `None`. `link_label` is the record's key as the viewer reads it. `Prefill` is `{location_text, link_record_id, link_type, link_label}`.
- Equality of work: hidden and missing take the same code path and the same number of reads up to the filter (no early return before the viewer filter is applied for the link); the report states how many reads each path costs.
- A drawing fragment yields `location_text` from its document title only if the reader can read the document (use the existing class helper the `xref_guard` uses); no link.
- No route, no template, no setting. The web caller is T4a.

## What to build
`prefill.py`, tests, report. Nothing else.

## Context (read these, nothing else)
ADR-0033 lines 90 to 113 and the S6 row of the Sec table; `tl_mod_models/{resolve.py, views.py, xref_guard.py (the readable-document helper), module.py}`; `schema/modules/models/scope.yaml`; `packages/tl-tui/src/tl_tui/create_ui.py` lines 50 to 62 (the `record` field).

## Allowed paths
`packages/tl-modules/models/src/tl_mod_models/prefill.py` (create); `packages/tl-modules/models/tests/test_prefill.py` (create); `docs/reports/P2-MOD3/S3.md` (create). Not allowed: everything else, including `confidentiality.py`, any other `tl_mod_models` file (a missing helper is *Blocked*).

## Pins (F10)
None move: a new file, no route, no tool, no command, no word. Say in the report that the twin walk `_FULL` (api 1281, mcp 834) and `docs/reference/openapi.json` are unchanged.

## Tests to add
- Public model with scope linked to a readable IWP: location text with both titles, link and label present.
- Five readers (user, controller, agent, admin, system) against a model on a restricted document, against a restricted scope, and against a restricted linked IWP: each gets exactly what that reader reads, nothing more; the three hidden cases give an `EMPTY` or a partial answer with no marker.
- Twin: `Prefill` for a hidden model equals `Prefill` for a missing model id of the same shape (equal values), and the count of reads before the first filter is the same (patch the read function and count).
- Bounds: a 300-character title cuts at 200; a title with a newline or a bidi control is one clean line; a link to a record of another project is `None`; a link to a punch item is `None`; a CWA link is returned with its `link_type`.
- Retired model and retired scope give `EMPTY` and the scope-less title respectively (state which in the report after reading `resolve`).
- Fake locator, `n_a` plugin: nothing here reads the locator; assert it is never built (patch `build_locator` to raise).

## Mutation cap
Sentinel (return the model title without the filter: the restricted-reader test fails) plus at most 5, 3 lines: (1) link read without the filter; (2) hidden scope title leaks via the location text; (3) type check dropped; (4) project check dropped; (5) hidden returns a different value than missing.

## Gate
`just check`, then once: `just gate packages/tl-modules/models/tests/test_prefill.py packages/tl-modules/models/tests/test_resolve.py`, and `just gate-pg packages/tl-modules/models/tests/test_prefill.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD3/S3.md`; first line deviations or none. Name the signature, the read counts of the hidden and missing paths, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: a hidden record's existence can be told from a missing one through any value this function returns; the helper to read a record as the viewer is not importable from the module; two failed gates.

## Blocked
(builder writes here)

## Decision
(none)
