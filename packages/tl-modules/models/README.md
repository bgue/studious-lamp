# tl-mod-models (`tl_mod_models`)

Registered 3D models for the viewer (ADR-0033 decisions 3, 4, 9): a model, a scope (a named part of a model) and
a saved view. Part 1 of MOD-1: schema, records, commands, `tl model`, the confidentiality rows. No converter,
no viewer library (ADR-0006); nothing is opened, resolved or served from here.

Storage: `stored` (a file of a document revision; no address on the record) or `external` (one https address of at
most 2 000 characters, no user part, never fetched, proxied, cached or signed). `storage` is fixed at registration.

## Access words
| Word | Table word | Used by |
|---|---|---|
| `models.view` | `read` | the read views, the HTTP reads and the three Models tools |
| `models.register` | `user` | `RegisterModel`, `AddModelRevision`, `AddScope` |
| `models.retire` | `controller` | `RetireModel`, `RetireScope` |
| `models.annotate` | `user` | `CreateFromFragment`, `AttachView`; an agent never holds it; a proposal runs as the person who accepts |

An agent holds `models.view` (an agent action) and reads through the three Models tools (`get_locations`, `list_models`, `get_model`) and files one proposal tool, `propose_create_from_fragment`; no agent holds `models.register` or `models.retire`.

## Surfaces
| Surface | What |
|---|---|
| Commands (`module.py` `COMMANDS`) | seven (`CreateFromFragment`, `AttachView` added by MOD-3; both `models.annotate`, a person only); `Viewpoint` has none (`service.record_viewpoint` is for `CreateFromFragment`) |
| CLI (`cli.py`) | `tl model register, add-revision, retire, list, show`; `tl model scope add, retire, list, show` |
| Read (`views.py`) | `list_models`, `get_model`, `revisions_of`, `list_scopes`, `get_scope`, each with a viewer |
| HTTP read routes | `GET /models` (operation id `models_list`), `GET /models/{model_id}` (`models_get`) |
| Web page | `GET /web/p/{project}/models`, the list of the models the viewer may read (`tl_web.pages.models`) |
| HTTP places route | `GET /records/{record_id}/locations` (operation id `get_record_locations`, `tl_api.routes.locations`) |
| Web open | `POST /web/p/{project}/viewer/open` (`tl_web.viewer_open`); `GET /viewer-bytes/{token}` (`tl_api.routes.viewer_bytes`) |
| Locator | `tl_mod_models.xref_locator` (`TL_LOCATOR=xref`), `locations.locations_for` |
| xref write guard | `tl_mod_models.xref_guard` |
| Resolver and packet | `resolve.py`, `packet.py` (in `tl_mod_models`) |
| Runbook | [`docs/runbooks/models.md`](../../../docs/runbooks/models.md): register, revise, scope, retire, list |
| Places and viewer open | [`docs/runbooks/viewer-locations.md`](../../../docs/runbooks/viewer-locations.md); reference [`docs/reference/locators.md`](../../../docs/reference/locators.md) |

Locator rule: `locator.check_locator`, the one function every command that takes an address uses.
Module page: [`docs/modules/models/README.md`](../../../docs/modules/models/README.md). Rules: `AGENTS.md`.
