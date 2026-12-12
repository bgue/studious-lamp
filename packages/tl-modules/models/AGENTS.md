# AGENTS.md — tl-mod-models

Read the root `AGENTS.md` first. These rules add to it.

- Tables `cur_models_*` are generated from `schema/modules/models/`; never hand-write DDL (use `ddl_for`).
- Access words: `models.view` (read), `models.register` (user), `models.retire` (controller). An agent may hold `models.view` (an agent action) and reads through the three Models tools (`get_locations`, `list_models`, `get_model`); never add an agent to `models.register` or `models.retire`.
- `check_locator` (`locator.py`) is the only test of an external address; call it, never copy it. The server never
  fetches, resolves, proxies, caches, signs or checks an address. No converter, no viewer library name anywhere (ADR-0006).
- `storage` is fixed at registration: no command changes it.
- Every id a command is given goes through `service._load` (`require_visible` first): hidden, absent, foreign, voided
  and other-typed answer with one fixed text. A read function takes the viewer and defaults to the lowest.
- Hiding: `models.Model` by its document (`SUBJECT_LINKS`) or, external, by its own class; a revision, scope and
  viewpoint by their model. No class is copied. A viewpoint has no command; `service.record_viewpoint` is its writer.
- Events are immutable; a retirement is a `Model.Retired` or `Scope.Retired` event, never an edit.
- Hooks name this package only (`tl_mod_models.*`); do not add `tl-api`, `tl-mcp` or `tl-cli` as dependencies.
- Tests live in `tests/`.
