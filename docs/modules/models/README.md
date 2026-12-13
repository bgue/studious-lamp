# Module spec: models

Status: records, rules, read views, places and viewer open built (P2-VP2, P2-MOD2). Brief: ADR-0023, ADR-0033 decisions
3, 4, 6, 9. The Models workflow and create-from-fragment are not built (see Open questions).

## Purpose
Registers 3D models for the viewer, in two storage modes: `stored` (a file of a document revision in our store) and
`external` (one https address; the file stays in the owner's storage and the server never fetches it).

## Record types
| Type | Purpose | Hidden with |
|---|---|---|
| `models.Model` | One registered model; `storage` fixed at registration | its document, or its own class when external |
| `models.ModelRevision` | One address of an external model; a new address is a new revision | its model |
| `models.Scope` | A named part of a model (an IWP slice, a CWA) | its model |
| `models.Viewpoint` | A saved view (BCF fields, offline class `draft_only`) | its model (its document on the second hop) |

## Events
| Event type | Payload | Projector |
|---|---|---|
| `Model.Registered`, `Model.Retired` | storage, document; reason | `ModelProjector` |
| `ModelRevision.Added` | model, seq, address, note | `RevisionProjector` |
| `Scope.Added`, `Scope.Retired` | model, storage, document or address, link; reason | `ScopeProjector` |
| `Viewpoint.Recorded` | model, revision, scope, guid, fragment, viewpoint JSON | `ViewpointProjector` |

## Web list
`GET /web/p/{project}/models` shows the models the signed-in viewer may read: title, storage, state, revision and
scope counts. A model the viewer may not read is not shown and not counted. An external model's row carries the
notice `external, access not enforced by the platform`. The page takes `status` and `storage` filters and is capped
at 200 rows. How to register and retire models: [the runbook](../../runbooks/models.md).

## Places of a record (P2-MOD2)
| Part | What | Where |
|---|---|---|
| `xref` pset | `tl.spatial@1.0.0`: six record types carry `xref` (kind, document, revision, scope, viewpoint, page, fragment, location text); six promoted columns | `schema/fixtures/tl.spatial@1.0.0.yaml` |
| Write guard | `check_xref` runs on every write path of a guarded pset, fails closed, and a hidden target is refused like a missing one | `tl_mod_models/xref_guard.py`, `ModuleSpec.pset_guards` |
| Locator | the built-in `xref` locator answers only for the six types; `TL_LOCATOR` picks `none`, `fake` or `xref` | `tl_mod_models/xref_locator.py`, `locations.py` |
| Open | the resolver reads as the signed-in reader and gives one refusal; the packet holds at most 20 signed sources | `resolve.py`, `packet.py` |
| Reads | `GET /records/{id}/locations` and the Models MCP tools `get_locations`, `list_models`, `get_model` need `models.view`; an agent reads what a person with the same word reads | `tl_api/routes/locations.py` |

Hidden is absent everywhere: a model, a document or a hit the reader may not read is not named, not counted and gives
the same bytes as a missing one. Details: [reference](../../reference/locators.md); operator steps:
[runbook](../../runbooks/viewer-locations.md); demo: `just demo P2-MOD2` (`dev/demos/P2-MOD2.sh`, ten clauses, sqlite and postgres).

## Open questions
- The Models workflow, the drafting command `CreateFromFragment` and the file slot `snapshot` of a viewpoint are not built; the
  rest is in `docs/build-spec/DEFERRED.md` (P2-MOD2 follow-ups).
- Five modules of this package have no module doc yet: `errors`, `handlers`, `names`, `notice`, `projectors`.
