# Module spec: models

Status: part 1 (P2-VP2 S4). Brief: ADR-0033 decisions 3, 4, 9. Class rules, the external notice and the read views are
the next piece.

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

## Open questions
- The drafting command `CreateFromFragment` and the file slot `snapshot` of a viewpoint belong to the next pieces.
