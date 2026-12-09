# P2-VP2 S4 (MOD-1, part 1) — the Models module: schema, records, commands, CLI, subject rows

Status: ready (r2). Part 2 is `S5-models-class-rules.md`, built after this merges.
kind: piece
tier: builder
review: full
Labels: schema, core, security
Depends on: nothing (base 482abb68 on `p2/vp2`; main 611f9fbf merged)
Branch: `p2/vp2-s4-models` (the harness gives its own worktree path)
Approver: owner, human gate 3 (ADR-0033 decision 13): the Models schema. **Build now; do NOT merge until the owner's own APPROVALS line exists** (the supervisor raises `95`). The builder's report carries the schema diff summary the owner reads before he writes that line (see Report).

## Goal
A new module `models` exists with four record types, the commands and CLI that register and retire models and scopes, and the
subject rows that make them hidden-equals-missing. No converter, no viewer code, no xeokit or web-ifc name anywhere (ADR-0006).
Nothing is opened, resolved or served from here: `viewer/open`, the byte route, the locators group, the `xref` property set
and `CreateFromFragment` itself are MOD-2 and MOD-3. The class rules, the external notice and the read views are S5.

## Brief references (pasted, ADR-0033 decisions 3, 4, 9, 7a(f), abridged)
- **Two storage modes, per Models record (`storage`).** `stored` (enforced): the model is a file of a document revision in our
  store; the Models record holds no URL. `external` (not enforced): the file stays in the owner's storage; the record holds one
  `https` locator (at most 2 000 characters, no user or password part) and no bytes. "Our server never fetches, proxies, caches,
  signs or checks it." "A revision of an external file is the locator recorded on it; a new locator is a new revision."
  "An external model or scope record is class `internal` and a stricter class is refused while it is external" (S5 enforces).
- **Records.** A model; a scope (a mini-model: a named part of a model, such as an IWP slice or a CWA; "both with `storage` and the
  external locator"); a saved view (`models.Viewpoint`).
- **`models.Viewpoint`** follows the BCF viewpoint fields: `guid` (the viewer's, optional), `perspective_camera` or
  `orthogonal_camera` (view point, direction, up vector, field of view or view-to-world scale), `clipping_planes` (at most 6,
  location and direction), `components.selection` (at most 200 GlobalIds), `fragment` (canonical `tlf:1` string, at most 6 000
  characters), model, pinned revision, scope, `title` (at most 120 characters), the snapshot in its own file slot `snapshot`; the
  viewpoint JSON is capped at 16 KiB. "A viewpoint takes the class of its model document, so the snapshot is hidden with the model;
  it is never a file of the target record." It is `tl:offline: draft_only` with the drafting command `CreateFromFragment` (7a(f)).
- Tranche line (MOD-1): "model, scope, viewpoint records, commands, CLI, subject rows". MCP read tools and the workflow
  are MOD-2. The module must be a normal module (ADR-0029 hooks `commands`, `cli_groups`, `read_routers`; `docs/runbooks/new-module.md`).

## What to build
1. **Schema** `schema/modules/models/`: classes `Model` (title at most 120, `storage`, `document_id` required when stored and absent
   when external, status active or retired), `ModelRevision` (external only: `model_id`, `locator`, a sequence number, an optional
   note; immutable once recorded; a stored model's revisions are the document's own), `Scope` (`model_id`, title, `storage` and
   `document_id` or `locator` as for a model, an optional `link_id` naming the record, such as an IWP or CWA, the scope stands
   for; status), `Viewpoint` (fields above). Names and field types are yours inside these rules; add a field only when a rule
   here needs it. `storage` is fixed at registration. Run `just gen`; commit the generated output.
2. **Locator rule**, one function `check_locator(text)` used by every command that takes one: `https` only, at most 2 000 characters,
   no user or password part, no whitespace or control character, no fragment longer than the limit, nothing fetched or resolved.
   One refusal text: "An external location must be an https address of at most 2 000 characters with no user or password."
3. **Commands** (access-worded; follow how `qr` or `quality` declare and register theirs): `RegisterModel`, `AddModelRevision`
   (external only), `RetireModel` (retires its scopes' use too: a retired model's scopes answer as retired), `AddScope`,
   `RetireScope`. Access words `models.view`, `models.register` (register, revise, add scope), `models.retire`, with roles
   granted the way the other modules' words are; no word is allowed to agents (authorization is closed for agents). A `stored`
   registration names a document the actor can read; it is refused as an unknown document otherwise (the same text as a missing one).
   `Viewpoint` has its schema, its event and a writer function that runs inside a unit of work and takes its class from its model;
   it has **no command in the door** (MOD-3's `CreateFromFragment` is the only caller). If module conformance demands a command
   for every record type, add the smallest one and say so in the report. If `tl:offline: draft_only` needs the named drafting
   command to exist, declare the annotation only if the validator accepts a name that MOD-3 adds later; else leave it out and
   write *Blocked* with the exact text (do not invent a stub command).
4. **CLI** `tl model register|add-revision|retire|list|show` and `tl model scope add|retire|list|show`, over the commands and
   the module's read function, plain `property: value` output (skill `tui-layout` applies to any screen, not here), a hidden
   record answers as an unknown one. If the CLI alone is over about 250 diff lines, stop after the commands and write *Blocked*:
   the supervisor cuts it into a ticket.
5. **Subject rows** in `packages/tl-core/src/tl_core/confidentiality.py` (this piece is the wave's only owner of that file):
   a row each for `Model`, `ModelRevision` and `Scope` (their own class) and for `Viewpoint` (the class of its model, by join). Read
   how an existing module registers its rows and do the same; a hidden record answers as one that never existed (status, text,
   counts). The viewer defaults to the lowest clearance.
6. **Package**: `packages/tl-modules/models/` (`tl_mod_models`: `pyproject.toml`, `README.md` of at most 30 lines, `AGENTS.md`,
   `src`, `tests`), registered as the other modules are (entry point, workspace member). **This piece is the sole owner of
   `pyproject.toml` and `uv.lock` in the wave**: run bare `uv sync` after the pyproject edit and commit the lock change.

## Context (read these, nothing else)
- `docs/runbooks/new-module.md`; the `qr` module as the shape of a small module (`packages/tl-modules/qr/pyproject.toml`, `module.py`, `commands.py`, `cli.py`, `names.py`)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` decisions 3 and 4 only; `docs/adr/0016-confidentiality-enforcement.md` (the class model and subject rows)
- `packages/tl-core/src/tl_core/confidentiality.py` (the rows of one existing module)
- `packages/tl-core/tests/access-words.yaml`, `module-roles.yaml` (the pins the new words extend)
may explore: `packages/tl-modules/quality/` for a module that has records, handlers, CLI and rows; `docs/modules/` for the page style

## Allowed paths
- `packages/tl-modules/models/**` (create); `schema/modules/models/**` (create) and the generated output of `just gen`
- `packages/tl-core/src/tl_core/confidentiality.py` (the four rows only); the pins `packages/tl-core/tests/access-words.yaml`, `module-roles.yaml`
- `pyproject.toml` (workspace member or dependency line), `uv.lock`; the module registration points the new-module runbook names
- `docs/modules/models/` (one short page, only if `tl new module` convention requires it), `docs/reports/P2-VP2/S4.md` (create)
Not allowed: any other module, `tl-web`, `routers.py`, `tl-api` routes, MCP tools, `docs/reference/openapi*.json` (the orchestrator regenerates openapi at the merge), seeds or fixtures (MOD-2), `schema/fixtures/packages` (`tl.spatial` is MOD-2), the ledger, any other schema file, `CreateFromFragment`.
A consequential pin outside these paths (rule 12: a module count, a command table, an access-word list) is updated and listed in the report.

## Tests to add (under `packages/tl-modules/models/tests/`)
Registration of a stored and an external model; `check_locator` table (accept one https address; refuse http, `javascript:`,
`user:pw@`, 2 001 characters, a space, a newline, an empty text, a `data:` address); `storage` cannot change; a new locator is a
new revision and the old one stays readable; retire; scopes of a retired model; hidden-equals-missing for every record type as
five readers (user, controller, agent, admin, system) with a twin test (hidden against never existed: same status, text and
counts); a viewpoint takes its model's class; the CLI for each verb; the schema round-trips (`just gen` clean); the module
conformance tests that already run for every module pass for this one. Events are never updated or deleted.

## Mutation cap
Sentinel (make `check_locator` accept everything: the table must fail) plus at most 5 targeted mutants, 3 lines in the report:
(1) accept `http`; (2) allow a user part; (3) drop the viewer filter from the read function; (4) make the Viewpoint row ignore
its model's class; (5) let `AddModelRevision` run on a stored model.

## Gate
`just check`, then once each: `just gate packages/tl-modules/models packages/tl-core/tests packages/tl-schema packages/tl-cli/tests` and `just gate-pg packages/tl-modules/models`. Nothing else (no whole suite, no demo).

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-VP2/S4.md`; first line deviations or none. **Schema diff summary (at most 30 lines, for the owner's gate 3 line):** each record type with its fields and meaning in plain words, `storage` and the external locator rule, the offline class of `Viewpoint` and its drafting command name, the events added, the access words and who holds them, the four subject rows, and "no ledger, hash or event-format change". Then the mutation result and any pin updated. Commit `P2-VP2-S4: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: a record needs a ledger column, a hash or an event-format change; `tl:offline: draft_only` cannot be declared without a command that does not exist; the subject-row mechanism cannot express "the class of its model" without a core interface change; a conformance test needs a change outside Allowed paths; the CLI passes about 250 lines; the module cannot be registered without editing a file outside Allowed paths.

## Blocked
(builder writes here)

## Decision
(supervisor or orchestrator writes here)
