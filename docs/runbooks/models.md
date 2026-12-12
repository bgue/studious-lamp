# Runbook — Models: register a model, add a revision and a scope, retire, and read the list

Purpose: register a 3D model for a project, either stored in our document store or external (a file that stays in the
owner's storage), add a new address or a scope to it, retire it, and read the list in the web client. Module:
[models](../../packages/tl-modules/models/README.md). Module page: [models](../modules/models/README.md).

## When to use
- A model file is in a document and must be listed for the project.
- A model file stays in the owner's storage and the platform must hold only its https address.
- The owner moves an external file to a new address.
- A model is no longer in use and must stop showing as active.
- You need to see which models a project has.

## Before you start
- Sign in (`tl login <name>`). Every command takes `--project`.
- Words (`schema/settings/access-words.yaml`): `models.view` reads; `models.register` (user) registers, adds a
  revision and adds a scope; `models.retire` (controller) retires a model or a scope. An agent holds `models.view` (an agent action) and reads through the three Models tools; no agent holds a write word.
- The web list needs the web client on (`TL_WEB`).
- An external file is never fetched, proxied, cached or previewed. The platform stores the address only.

## Steps

### 1. Register a stored model
1. The document must exist; use its key.
2. `uv run tl model register "Level 3 deck" --project P123 --document <document key>`
   prints `registered <id>`.

### 2. Register an external model
1. `uv run tl model register "Vendor cad" --project P123 --locator https://files.example.com/deck.ifc --note "v1"`
   prints `registered <id>`.
2. The address must be https, at most 2000 characters, with a host and no user part. Anything else is refused
   before a record is written.
3. An external model is always `internal`. The platform does not enforce access to its file, so a class above
   `internal` is refused: a command that asks for one answers `An external model is always internal.`
   No command in this release takes a class, so an external model is `internal` by default.

### 3. Add a revision (external models only)
1. `uv run tl model add-revision <model id> --project P123 --locator https://files.example.com/deck-v2.ifc --note "v2"`
   prints `revision <id>`.
2. A new address is a new revision. Revisions are numbered from 1 and are never edited.
3. A stored model has no revisions; its document's revisions are its own.

### 4. Add a scope
1. A scope is a named part of a model. A stored scope names a document; an external scope names an address:
   `uv run tl model scope add <model id> "Deck slice" --project P123 --document <document key>`, or
   `--locator https://...`. Add `--link <record key>` to tie the scope to an IWP or a CWA.
   Prints `added <id>`.

### 5. Retire a model or a scope (controller)
1. `uv run tl model retire <model id> --project P123 --reason "superseded"` prints `retired <id>`.
2. A retired model's scopes answer as retired. Nothing is deleted; the record keeps its history.
3. `uv run tl model scope retire <scope id> --project P123 --reason "..."` prints `retired <id>` for one scope.

### 6. Read the list
1. `uv run tl model list --project P123` prints `models: <n>`, then one line per model: id, state, storage,
   revisions, scopes and title.
2. `uv run tl model show <model id> --project P123` prints the model's fields and its revisions.
3. In the web client, open `/web/p/P123/models` (signed in). The page lists the models you may read. A model
   hidden from you is not shown and is not counted. The list is capped at 200 rows.
4. `tl model scope list --project P123 [--model <model id>]` and `tl model scope show <scope id>` read the scopes.

## Verify
- `uv run tl model list --project P123` shows the new model with `active`, `stored` or `external`.
- The web page `/web/p/P123/models` shows the same row. An external row carries the notice
  `external, access not enforced by the platform` in its Storage cell. A stored row carries no notice.
- After a retire, the row reads `retired`.

## Not here yet
- Opening a model from a record: not built (MOD-2).
- The byte route that serves a stored model's file: not built (MOD-3).
- Seeds (demo models): not built (MOD-2 or MOD-3).
- A command that sets a class on a model: none. A stored model is hidden with its document.

## Roll back
- A registration or a revision cannot be deleted; the ledger is append-only. Retire the model (step 5) so it
  stops showing as active.
- A scope is retired the same way (`tl model scope retire`).
- A wrong address is fixed by a new revision (step 3). The old address stays in the history.
