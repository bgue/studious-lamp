# P2-MOD3 S1 (plan id M1) — `models.CreateFromFragment` and `models.AttachView`: one unit of work, all or nothing

Status: ready (r1; dispatch after the plan check answer)
kind: piece
tier: builder
review: full
Labels: core, security, schema-adjacent (one access word)
Depends on: P2-MOD2 merged (S1, S3, S5, S6, S8 are in the tree on `p2/mod2`)
Branch: `p2/mod3-s1-create-from-fragment`
Approver: the repository owner, by the `95` line before MERGE: a new access word `models.annotate` (`schema/settings/access-words.yaml`) and a command that runs another module's command (gate 3 names `CreateFromFragment`). The orchestrator raises `95`.

## Goal
One command, `CreateFromFragment`, runs for a person and is what an agent's proposal holds. It parses and resolves the fragment again as the reader, runs one target command (a closed list) through its own access word, saves a `models.Viewpoint` linked to the new record, and writes the record's `xref`; any refusal rolls all of it back. `AttachView` does the same without a target, on an existing record of the page shown. No snapshot and no photo here (S2 adds the snapshot; photos are the web route's existing hooks, D3).

## Brief references (pasted, abridged; ADR-0033 decision 3 and 6)
"`target_command` is a closed list: `RaiseRequisition` (labour, material, general), `RaisePunchItem`, `RaiseTechnical`, `PlanInspection`. (d) on submit the server parses and resolves again, trusting nothing from the page, and in one unit of work runs the target command through the command door with its own access word, writes the `xref` values (decision 6), saves a `models.Viewpoint` linked to the new record, and attaches the photos; any refusal rolls all of it back. `attach-view` runs the same steps without a target command, on the record of the page shown; the record id comes from the server-rendered page, never from the message. An agent calls the MCP tool `propose_create_from_fragment`, which files a proposal holding the command; agents attach no photo in v1."

## Built facts (read in the tree at `aa5c5dd2f`)
- `service.record_viewpoint(uow, ctx, ViewpointDraft)` exists (no command; "the later CreateFromFragment is the caller"); `ViewpointBody`, `viewpoint_json`, 16 KiB cap, camera and plane checks are there. The Viewpoint is hidden with its model (subject row), so M1 adds no class code.
- `resolve.resolve_fragment` answers the one refusal (`REFUSAL_TEXT`) for every hidden, missing, retired, foreign-project or malformed case. Use it; do not re-derive.
- The `xref` write is `SetPsetValues` through `tl_core.services.psets`; the guard `xref_guard.check_xref` runs on every write path (S6, S8). M1 writes through the service, never around it. Set `viewpoint_id` from the viewpoint M1 just saved (server-owned; the DEFERRED row "viewpoint_id and revision_id are not checked against the model" stays for hand-written writes).
- `module.py`: `offline_drafts={}` with a comment that this piece adds the row; `check_offline` needs the command in `command_words` with table word `user`; `models.Viewpoint` is `draft_only`. Commands carry `meta={"delegation": "excluded:access"}`.
- The seam to run another module's command inside the caller's unit of work is the typed command table: `tl_core.integration.contract.CommandRunner` (`model_of`, `access_of`), used by proposals accept and the inbound delivery. Step zero: find how `accept_proposal` and `inbound/delivery.py` run a stored command in the open `uow` and use that same call. Write *Blocked* if there is none that fits.
- The web create route (`tl_web/create.py`) runs `run_command` with `photo_hooks`, whose `after` attaches photos to `result.stream_id`. So M1 returns the TARGET's `CommandResult` (stream id = the new record), and the photos need no code here (D3).

## Design fixed by the supervisor (change only by *Blocked*)
- `CreateFromFragment(target_command: Literal[closed list], target_args: dict, fragment: str, viewpoint: ViewpointInput | None, idempotency/envelope as every command)`. `ViewpointInput = {title, body: ViewpointBody, guid?}`. No `upload_ids` field (D3; Q1 asks the ADR line be amended). `target_args` is validated as the target's own command model with `extra="forbid"`; `actor`, `scope`, `source`, `intent` and every reserved name are refused (`refuse_reserved` and the model); the actor of the target is the actor of the wrapper.
- The closed list is a table in code: `{"RaiseRequisition": (...), "RaisePunchItem", "RaiseTechnical", "PlanInspection"}` mapped to the command model and handler through the runner; any other name is refused with one fixed text. A requisition `kind` is the target's own field.
- Access: wrapper word `models.annotate` (`user`, new, in `access-words.yaml`); the target's own word is checked as the same person, in the same transaction, BEFORE any write (`access_of`), and a refusal is the target's own `CommandAccessError`. An agent is never a holder of the wrapper word by grant (no agent word of this module); the proposal path runs as the accepting person (ADR-0014 section 8).
- Order inside the unit: (1) parse the fragment and resolve it as the reader (`resolve_fragment`), refuse with `REFUSAL_TEXT` before anything else is read or written; (2) target word; (3) target command; (4) `record_viewpoint` (when `viewpoint` is given; the title defaults to the resolved label); (5) `SetPsetValues` for `xref` on the new record with `kind`, `document_id`, `revision_id`, `scope_id`, `viewpoint_id`, `fragment` (canonical), `location_text` (resolved label, at most 200). A drawing fragment is allowed (`kind: drawing`, page); a stored drawing opens by PDF, so no viewpoint is recorded for it.
- `AttachView(record_id, fragment, viewpoint)`: the record must be readable by the writer and of one of the six `xref` types; the target's own write word is NOT asked (it is an edit of one pset), so the writer needs `models.annotate` and the record's `SetPsetValues` allowance for the type; an existing `xref` is replaced (state this in the report; one place per record in v1).
- `offline_drafts={"models.Viewpoint": frozenset({"CreateFromFragment"})}`; `AttachView` is not a draft. `proposable=(ProposableCommand("propose_create_from_fragment", CreateFromFragment, handle, "user"),)`; the MCP tool itself is T6. Register no allow line (gate 8, the supervisor adds it at T6).
- Refusal texts are fixed and echo nothing of the input; hidden equals missing (resolve), and a refused target never writes a viewpoint (assert the ledger length).

## What to build
Command models (`commands.py`), service function `create_from_fragment` and `attach_view` (new file `create_from_fragment.py`), handlers, `module.py` rows, the word line, tests, the report. No route, no tool, no schema file (S2), no `confidentiality.py` change (*Blocked*).

## Context (read these, nothing else; at most 10)
`docs/adr/0033-viewer-host-and-fragment-contract.md` lines 90 to 113 and 298 to 315; `tl_mod_models/{service.py (viewpoint part), resolve.py, xref_guard.py, module.py, commands.py, errors.py}`; `tl_core/integration/contract.py` (`CommandRunner`) and `tl_core/services/proposals.py` (`accept_proposal`, how it runs the stored command); `schema/settings/access-words.yaml`.

## Allowed paths
`packages/tl-modules/models/src/tl_mod_models/{commands.py,create_from_fragment.py,handlers.py,module.py,names.py}`; `schema/settings/access-words.yaml` (one line); `packages/tl-modules/models/tests/test_create_from_fragment.py` (create), `test_module_spec.py` (pins of the command table); pins that move because a command or word is added (skill rule 12, listed in the report); `docs/reports/P2-MOD3/S1.md` (create). Not allowed: `confidentiality.py`, `schema/modules/**`, `schema/fixtures/**`, any `tl_api`, `tl_web`, `tl_mcp`, `tl_tui` file, `pyproject.toml`, `uv.lock`.

## Tests to add
- All four targets (requisition labour, material, general; punch; RFI via `RaiseTechnical`; inspection): record, `xref` (all promoted columns, canonical fragment, `viewpoint_id` = the saved viewpoint) and viewpoint exist after one call; ledger shows one unit.
- All or nothing: a refusal at each step (resolve, target word, target validation, viewpoint cap 16 KiB, `xref` guard "stricter") leaves no record, no viewpoint, no event; the ledger length is unchanged.
- Twin (Sec1): a hidden model and a missing one give equal refusals (class, message, body, ledger length); a retired model and scope refuse alike.
- Reserved and closed: a `target_command` outside the list, a `target_args` with `actor` or an unknown key, a wrong kind of fragment (drawing with a model-only target is fine; a malformed one is the one refusal); an agent token as actor is refused for the wrapper (no agent word) and a proposal filed by the tool holds the command and runs as the accepting person (test with the proposals service, no MCP).
- Five readers (user, controller, agent, admin, system) against a restricted model: the matrix is a function of what the reader reads (same word, same read; principle 2026-12-11).
- `AttachView`: replaces `xref`; a record the writer cannot read answers as unknown; a record of another project is refused.
- Offline: `capture_allowed("models.Viewpoint", "CreateFromFragment")` is allowed on a site node; `AttachView` is refused `not_drafting`.
- Module spec: the command table row, the word, `offline_drafts` and `proposable` are pinned.

## Mutation cap
Sentinel (make the wrapper skip the resolve: the twin test fails) plus at most 5, 3 lines: (1) target word asked after the target runs; (2) `xref` written before the target (a refused target leaves a pset); (3) viewpoint written outside the unit (a refused `xref` leaves it); (4) `target_args` merged over server fields (an `actor` gets through); (5) `AttachView` skips the readable check.

## Gate
`just check`, then once: `just gate packages/tl-modules/models` plus the test files you touched (at most 6 paths; never whole `tl-api` or `tl-core`), and `just gate-pg packages/tl-modules/models/tests/test_create_from_fragment.py`. Name what you ran in the report; run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD3/S1.md`; first line deviations or none. Name the built signatures of both commands, the seam you used (step zero), the refusal texts, the pins moved, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: no seam runs a command inside the caller's unit of work; a `confidentiality.py`, ledger, hash or event-format change is needed; the target's own word cannot be asked before its write; a second `ModuleSpec` field is needed; two failed gates.

## Blocked
(builder writes here)

## Decision
D3 (supervisor, r1): photos stay with the web route's `photo_hooks`; the command has no `upload_ids`; the ADR line is amended in T7c (Q1). D4: wrapper word `models.annotate` (Q2).
