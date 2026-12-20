# tl-core (`tl_core`)

The dialect-neutral platform core: ledger types and hashing, the projector engine, unit-of-work and bus contracts, and the command and query services (§5.1 to §5.4, §16).

## Public interface
| Symbol | Kind | Purpose |
|---|---|---|
| `tl_core.ledger`: `NewEvent`, `Event`, `AppendResult`, `ConcurrencyError`, `Ledger` | models, Protocol | The event envelope and the ledger contract (`append`, `read_stream`, `read_after`, `head_seq`, `stream_version`) |
| `tl_core.ledger`: `canonical_json`, `iso_utc`, `event_hash` | functions | Per-scope hash chain input and output |
| `tl_core.projection`: `Projector`, `ProjectorRegistry`, `InMemoryRegistry` | Protocols, class | Inline read-model builders; unique names; per-event lookup |
| `tl_core.projection.defaults.default_registry()` | function | Built-in projectors (`core_record`, `pset_values`, `links`, `numbering`, `workflow`, `files`, `proposals`, `feed`, then the webhook projectors), in dependency order |
| `tl_core.projection.record.RecordProjector` | class | `Record.*` events to `cur_core_record`; rows are never deleted |
| `tl_core.projection.pset.PsetProjector` | class | `Pset.ValuesSet` and pset-carrying record events to `psets_json`, `cur_pset_values` and promoted columns; `None` values unset |
| `tl_core.projection.promoted.ensure_promoted_columns` | function | Add and backfill `pset__<pset>__<property>` columns for an effective schema |
| `tl_core.schema_provider`: `DirectorySchemaProvider`, `get_provider`, `use_provider` | class, functions | Effective schema per scope from `TL_SCHEMA_DIR`; notices edited files; `reload()` |
| `tl_core.uow.UnitOfWork` | Protocol | One transaction: append plus projectors, then publish on commit |
| `tl_core.bus`: `Bus`, `InProcessBus`, `OrderedPublisher` | Protocol, classes | Change feed with per-subscriber `seq` cursors and commit-order delivery |
| `tl_core.services.commands`: `CreateRecord`, `UpdateRecord`, `VoidRecord`, `CommandResult` | models | Command contracts shared by CLI, TUI, API, MCP |
| `tl_core.services.records`: `handle_create_record`, `handle_update_record`, `handle_void_record` | functions | The only business rules for `core.Record` |
| `tl_core.services.psets`: `SetPsetValues`, `handle_set_pset_values`, `form_metadata`, `conformance` | model, functions | Layer-aware pset writes (`Pset.ValuesSet`), form metadata and conformance for the TUI and CLI |
| `tl_core.services.edit`: `EditRecord`, `PsetEdit`, `handle_edit_record` | model, function | One atomic edit: field changes and pset batches in a single unit of work, one `expected_version`, one correlation id |
| `tl_core.projection.links.LinkProjector`, `numbering.NumberingProjector`, `workflow.WorkflowProjector` | classes | `Link.*` to `cur_links` and `cur_link_counts`; `Numbering.*` to `cur_numbering`; `Workflow.Transitioned` to `cur_workflow_state` and the record's `status` |
| `tl_core.links`: `next_status`, `default_vocabulary`, `default_relation`, `RelationVocabulary`, `missing_expected_links`, `ExpectedLinkRegistry` | functions, classes | Link lifecycle rules (suggested, active, stale, broken, retracted), the relation vocabulary with inverses and per-type defaults, and expected links (`tl:expects_link`) read from `<schema dir>/links/*.yaml` |
| `tl_core.services.links`: `AddLink`, `SuggestLink`, `AcceptLink`, `DeclineLink`, `RepinLink`, `VerifyLink`, `FlagLink`, `RetractLink`, `handle_*_link`, `handle_mark_pins_stale` | models, functions | Link commands; a link is its own stream (`core.Link`), links are never deleted |
| `tl_core.services.link_queries`: `links_of`, `link_counts`, `search_linkable`; `link_trace`: `trace`, `TraceNode` | functions, model | Both directions with labels as read from the record, counts, picker search, and the n-hop trace tree |
| `tl_core.numbering`: `parse_pattern`, `get_numbering`, `allocate_key`, `detect_keys`, `suggest_chips` | functions | Key patterns (`{project}-REC-{seq:4}`), allocation in the creating transaction (gap-free), and key detection in text for suggestion chips |
| `tl_core.workflow`: `WorkflowDefinition`, `load_workflows`, `evaluate_guards`; `tl_core.services.workflow`: `TransitionWorkflow`, `handle_transition_workflow`, `workflow_status`; `tl_core.workflow.roles.workflow_roles` | models, functions | Declarative workflows from `<schema dir>/workflows/*.yaml`; guards (required psets, conformance, required and expected links, roles); a blocked transition names every failing guard. The caller's roles are the `roles=` argument of the handler and of `workflow_status`, never a field of a command: every entry point derives them from the authenticated account with `workflow_roles` (an agent holds none; an admin also holds `document_controller`); the default is none (ADR-0013, addendum P1-SEC1) |
| `tl_core.services.schema_events`: `reload_and_record`, `schema_reload_subscriber` | functions | `Schema.EffectiveChanged` events (stream `schema:<scope>`) and the bus hook |
| `tl_core.services.queries`: `get_record`, `list_records`, `envelope_from_row` | functions | Envelope dictionaries from `cur_core_record` |
| `tl_core.query`: `parse`, `run_query`, `count_query`, `QuerySpec`, `QuerySyntaxError`, `to_text`, `use_clock` | functions, model | The shared filter language (brief 10.2, 7.5): text to AST, AST to allow-listed SQL over `cur_core_record`, `cur_pset_values` and `cur_links`. Reference: `docs/reference/query-language.md` |
| `tl_core.query.ast` | dataclasses | `Compare`, `Text`, `Linked`, `CountLinked`, `MissingLink`, `And`, `Or`, `Not`, `RelativeDate` (frozen contract) |
| `tl_core.changefeed`: `SubscriptionFilter`, `SubscriptionRegistry`, `ChangePoller`, `fetch_changes`, `ChangePage` | classes, function | The change feed (brief 5.3, 18.2): filters by scope, event type glob and record id; one fan-out registry fed by the bus (`registry.attach(bus)`) and by a seq-cursor poller; paged filtered reads for `/events?after=`; at-least-once, resumable from the last `seq` |
| `tl_core.auth` (`types`, `accounts`, `sessions`, `queries`, `provider`, `seed`, `password`, `tokens`, `audit`, `env`) | package | Accounts and access (P1-I0, ADR-0009). `types.py` is a frozen contract (`Principal`, `AccountView`, `IdentityProvider`, `Authorizer`; changed once, by owner request, for the third role `document_controller`, ADR-0013: `ROLES`, `Principal.is_controller`, `CONTROL_ACTION_PREFIX`). `accounts`: create, roles, disable and enable, password change, agent tokens, unlock (events `Account.*`, `AgentToken.*` with metadata only). `sessions`: `authenticate`, `sign_in`, `principal_for_bearer`, lockout. `provider`: `PasswordIdentityProvider`, `RoleAuthorizer` (closed for agents; `admin.*` for admins; `control.*` for admins and the exact `controller_actions` a document controller is given, default none). `seed`: `seed_demo`, `bootstrap_admin`. `password`: scrypt, policy, `prepare_password` (hash before a write transaction), the hash gate |
| `tl_core.auth` operational tables | tables | `auth_credential`, `auth_session`, `auth_token_secret`, `auth_attempt`, `auth_audit`: created by the generated DDL, never in the ledger, archive, lake or webhooks. Account events stay out of the feed (transparent cards), webhooks and default subscriptions; the lake redacts them to `Internal.Redacted` |
| `tl_core.files.types`: `ObjectStore`, `object_key`, `ObjectNotFound` | Protocol, functions | Frozen object-store contract (build spec 03 §7); keys are `sha256/<aa>/<bb>/<digest>` |
| `tl_core.files.service`: `FileService`, `RegisterUpload`, `CompleteUpload`, `AttachFile`, `UploadTicket`, `FileResult` | class, models | Upload flow: server-side hash and size verification, scope-local dedupe, quarantine, `File.*` events with the `cur_files` row in one unit of work; `open_file`, `scan_pending`. Signatures: `docs/tickets/P0-I4/README-B.md` |
| `tl_core.files.queries`: `get_file`, `list_files`, `FileInfo` | functions, model | Read side of `cur_files` (the current file per slot is `available` and not superseded) |
| `tl_core.files.lifecycle`: `next_file_status` | function | The quarantine state machine (`quarantined` to `available` or `rejected`) |
| `tl_core.files.slots`: `FileSlot`, `FileSlotRegistry`, `default_file_slots()` | models, function | `tl:file_slots` declarations from LinkML YAML (`schema/fixtures/files/`) |
| `tl_core.locators.fragment`: `parse_fragment`, `print_fragment`, `FragmentError`, `REASONS`, `ModelFragment`, `DrawingFragment` | module, functions | The `tlf:1` fragment of ADR-0033 decision 1 (P2-VP2 S1): a pure parse and canonical print, one refusal text, strict numbers, frozen at merge. Vectors: `docs/reference/viewer-contract/fragment-vectors.json` |
| `tl_core.files.required`: `missing_required_files` | function | Required slots still empty for a record (a workflow guard) |
| `tl_core.files.reconcile`: `reconcile_objects` | function | Ledger hashes versus the store: missing, corrupt, orphans, staging (read-only) |
| `tl_core.files.scan`: `Scanner`, `PassScanner` | Protocol, class | Malware-scan seam; Phase 0 passes everything |
| `tl_core.projection.files.FileProjector` | class | `File.*` events to `cur_files`; rows are never deleted |
| `tl_core.addable`: `addable_properties`, `AddableProperties`, `AddableProperty`, `AdoptableSet`, `CustomRule` | function, models | What can be added to a record (P1-UX3 round 4): standard properties it lacks, optional company sets the project has not adopted (with whether the viewer may adopt them), each set's custom-section rule. `services.psets`: `custom_name_problem`, `custom_value_problem`, `stored_custom_names` (the one rule for an ad-hoc custom field) |
| `tl_core.feed`: `types` (frozen contract), `tags.parse_tags`, `cards.disposition`, `config` | module, functions | Activity feed (brief 21, P0-I6 WS-A): the `#tag` and `@mention` parser (precedence mention, record, code, signal, topic; unresolved record-like tags stay topics), the pure event-card rules, and the Phase 0 constants for `feed.signal_tags` and `feed.reactions.enabled` |
| `tl_core.projection.feed.FeedProjector` | class (`handles_all`) | Posts, tombstones, reactions and event cards into `cur_feed_items`; tags and card subjects into `cur_feed_tags`; rebuild gives the same rows as the live run |
| `tl_core.services.feed`: `PostToFeed`, `EditPost`, `handle_post`, `handle_edit_post`, `load_post`; `feed_actions`: `RetractPost`, `ReactToPost`, handlers | models, functions | Post to a project feed; a resolved record tag adds a suggested `references` link (post to record) in the same unit of work. Signatures: `docs/tickets/P0-I6/README-A.md` |
| `tl_core.services.feed_queries`: `list_feed`, `get_post`, `FeedPage`; `feed_completion`: `feed_suggestions`, `complete_tags` | functions, models | Feed by project, record (one-hop toggle) or hashtag; the `#hold` suggestion stub; composer completion after `#` and `@` |
| `tl_core.proposals.types` (frozen contract), `tl_core.services.proposals`: `propose`, `submit`, `precheck`, `accept_proposal`, `accept_or_fail`, `reject_proposal`, `fail_proposal`, `list_proposals`, `get_proposal`, `proposals_today`, `daily_budget`, `source_for` | module, functions | The review queue of agent proposals (brief 11.3, P0-I6 WS-B). A proposal is a stream `core.Proposal`; `submit` runs the command in a rolled-back unit of work, then records it; `accept_or_fail` runs it as the accepting person with `source=mcp:<agent>` and the proposal as cause, or records `Proposal.Failed` in a fresh unit of work; at most `TL_AGENT_DAILY_PROPOSALS` (default 500) per agent per UTC day. Decisions B1 to B8: `docs/tickets/P0-I6/README-B.md` |
| `tl_core.projection.proposals.ProposalProjector` | class | `Proposal.*` events into `cur_proposals`; `Proposal.*` is transparent to feed cards |
| `tl_core.services.errors` | exceptions | `ServiceError` and its subclasses (record, pset, link, numbering, workflow, file, lock, feed and proposal refusals) |
| `tl_core.util`: `utcnow`, `new_ulid` | functions | Clock and id helpers |
| `tl_core.util.effective_time(dt)`, `current_effective_time()` | context manager, function | Simulated time (FANOUT D5): the ledger adapters stamp `dt` as `effective_at` on events that do not set their own; `recorded_at` and the hash chain are unchanged |
| `tl_core.jobs`, `tl_core.derivation` (`types`, `registry`, `envelope`, `isolated`, `testing`), `tl_core.services.reserved` | packages | The job queue and runner (leases, compare-and-set settlement, orphans after a restore) and the extractor side of the pipeline (P1-I3, ADR-0014): the frozen contract in `derivation/types.py`, the registry (entry points `throughline.extractors`, fail loud), `run_in_envelope` (a child process with a scrubbed environment, `RLIMIT_AS` and `RLIMIT_CPU`, a wall clock, `SIGKILL`; nothing from the child is unpickled) and `run_isolated`. `reserved` lists the identifiers only the server may set on a command |

## Settings (`tl_core.settings`, P0-I8 workstream A; brief 30)
| Symbol | Kind | Purpose |
|---|---|---|
| `tl_core.settings.definitions()`, `get_definition`, `register_definitions`, `use_definitions` | functions | The setting definitions: the platform file `schema/settings/platform.yaml` plus keys extension packages register as `<namespace>.<snake_case(TypeName)>.<segment>` (D15; secret keys refused; a platform key wins a listing clash) |
| `tl_core.settings.resolve`, `resolve_all`, `value_of(conn, key, project=, user=)`, `history`, `diff` | functions | The effective value (default, company, project, user), its origin, `modified_here`, lock, bounds, scheduled changes and `pending_effect`; time-based, from the `cur_setting*` tables. Use `value_of` inside a transaction |
| `tl_core.settings.set_setting`, `reset_setting`, `lock_setting`, `revert_setting`, `service.change_setting` | functions | Change a layer. Locks and bounds are enforced here and again when resolving; a reason is required for `advanced` and `dangerous` keys and `accept_risk` for `dangerous` ones; secrets are refused; only the latest change at a layer is reverted |
| `tl_core.settings.export_yaml`, `import_yaml` | functions | One layer as a YAML template; import is all or nothing and refuses aliases, non-JSON values and oversized files |
| `tl_core.settings.SettingsReader`, `conn_factory_from` | class, function | A cached snapshot with per-key answers that expire at the next scheduled change; invalidated by the bus, with a `max_age_s` for other processes. No global instance: pass it in |
| `tl_core.settings.views`: `SettingView`, `get_view`, `list_views`, `view_at` | models, functions | A definition next to its effective state, as the CLI, API, MCP and TUI show it |
| `tl_core.settings.checks.check_egress_entry`, `tl_core.settings.effects.mark_applied` | functions | The allow-list entry rules (nothing too wide, no metadata or link-local, no 6to4, Teredo or NAT64 range); the record that a `restart`, `rebuild` or `reindex` effect was carried out (`setting_effect_applied`, never cleared by a rebuild) |
| `tl_core.services.settings.ChangeSetting` | command | A setting change as a command, so an agent can propose it (`PROPOSABLE_TOOLS["propose_setting_change"]`); a proposal never carries `accept_risk` |

## Integration layer (`tl_core.integration`, P1-I7 workstream A)

| Item | Kind | Notes |
|---|---|---|
| `tl_core.integration` (`contract`, `actor_access`, `automation`, `keys`, `registry`, `killswitch`) | package | Actions, rules, inbound endpoints and enrichers (ADR-0017; runbook `docs/runbooks/integration.md`). `contract.py` is frozen (an ADR or an escalation changes it). `actor_access.held_access` says what an actor holds (a person from its roles, a service actor from the row that owns it while its switch, app and owner are on); the command runner enforces it. `automation.plan_command` builds a command from a rule step or a mapping and refuses anything a client could not do; the record version is read when the command runs |
| `tl_core.integration.rules`, `.actions`, `.executors`, `.inbound`, `.enrichers` | packages | The rules worker (cursor, depth, budgets, dry run), the action registry with the `job` and `webhook` executors, the inbound gate, the mapping runtime (a child process under the ADR-0014 envelope) and the worker, and the enrichment pipeline, dispatcher and the first enricher `doc_classifier` |
| `int_secret`, `int_replay`, `int_delivery`, `int_counter`, `rule_cursor`, `rule_firing`, `enrich_cursor` | operational tables | Created by the generated DDL, never cleared by a rebuild, never in an event: secrets, replay window, deliveries, counters, cursors and firings |

## Webhooks (`tl_core.webhooks`, P0-I5 workstream B)
Outbox, signed delivery and the event catalog. Plan and decisions: `docs/tickets/P0-I5/README-B.md`.

| Name | Kind | Purpose |
|---|---|---|
| `outbox.OutboxProjector` | projector (`handles_all`) | One `outbox_events` row per event, in the event's transaction |
| `subscriptions.*` | commands | Create, update, enable, disable, `rotate_secret` (secrets never enter the ledger) |
| `dispatch.Dispatcher` | class | Fan-out to subscriptions; `replay`, `replay_between`, `redrive` |
| `delivery.DeliveryEngine` | class | `claim`, `attempt`, `settle`; per-subject order, retries, DLQ, auto-disable; `send_test` |
| `signing`, `egress`, `transport` | modules | Standard Webhooks signing; SSRF policy with DNS pinning; httpx transport |
| `queries`, `wiring`, `worker` | modules | Read views for the CLI; engine wiring; the worker loop |

A subscription without a usable signing secret (after a restore) is held back: its deliveries stay pending, `tl webhook ls` shows `needs_secret`, and `tl webhook rotate-secret` releases them.

A test send (`tl webhook test`, `send_test`) carries the header `webhook-test: 1`; real deliveries never do. It is refused for a
disabled or expired subscription.

## Ledger archive (`tl_core.archive`, P0-I7 workstream A)
The ledger is sealed into signed, hash-chained segments that do not depend on the database (brief 24.3, 24.4, 24.5). The contract is `archive/types.py` (frozen). Runbooks: `docs/runbooks/ledger-archive-and-verify.md`, `docs/runbooks/restore-from-archive.md`.

| Symbol | Kind | Purpose |
|---|---|---|
| `seal_segment(conn, store, signer, max_events=10000)` | function | Seal the events after the last sealed seq into `segments/<first>-<last>/` (`events.ndjson`, `events.parquet`, `manifest.json`); crash-idempotent (the manifest is the commit marker); refuses a database that diverged from what is sealed |
| `verify_archive(store, public_key=..., conn=None, deep=False, stop_at_first=True, expect_last_seq=None, expect_manifest_sha256=None)` | function | Files, signatures, manifest chain, gap-free seq, event hashes, scope chains, and with `conn` the database; `deep` recomputes database hashes and compares every field. Returns the first divergence as a `VerifyIssue` |
| `verify_ledger(conn)` | function | The database alone: gap-free seq, hashes recomputed from stored fields, per-scope chains |
| `iter_segment_events(store)`, `read_events(conn, first, last)`, `archive_scopes(store)`, `summarize_archive(store)` | functions | Read the archive or the ledger table (portable SQL) |
| `Signer`, `Ed25519Signer`, `generate_signer`, `write_keypair`, `load_signer`, `load_public_key`, `key_id_of`, `public_key_path` | Protocol, class, functions | Ed25519 signing from `cryptography`; the dev key is `dev/data/archive-signing.key` (git-ignored); production custody is a later, human decision |
| `ArchiveError`, `ArchiveExistsError`, `RestoreError` | exceptions | `RestoreError.issue` carries the first divergence when verification caused the refusal |

Restore is not here: it inserts events verbatim through `tl_adapters.<dialect>.admin.restore_events` (`tl_adapters.restore.restore_from_archive`). `events.parquet` uses the ledger `events` column names, so the lake can load a segment directly.

## Extension record types (`tl_core.extypes`, P0-I8 workstream B)
A company adds a record type with a package of files (brief 31, 27.3). Runbook: `docs/runbooks/extension-types.md`. Plan and decisions B1 to B15: `docs/tickets/P0-I8/README-B.md`. `extypes/types.py` is the frozen contract.

| Name | Kind | Purpose |
|---|---|---|
| `validate.validate_package`, `describe_package`, `read_settings` | functions | Check a package (layout, `type.lock`, LinkML lint, compile, examples, settings); never raises, every problem is a `TypeIssue` |
| `compile.compile_type`, `to_package_doc`, `body_schema`, `body_issues` | functions | A package into a `CompiledType` and its pset `PackageDoc`; a body against the compiled class |
| `lock.compute_lock`, `write_lock`, `content_hash`, `names.parse_type_ref`, `pset_name` | functions | `type.lock` (sha256 per file), type refs and the pset name `co_acme_lift_plan` |
| `registry.sync`, `scan`, `list_types`, `get_type`, `current_type`, `list_quarantined`, `deprecate`, `deprecate_type` | functions | Idempotent registration with `TypeRegistration.*` events; an edit to a registered version is a reported conflict |
| `loader.TypeLoader`, `provider.attach`, `LedgerExtensionSource` | classes, function | Verify files against the registered hashes; add registered types to the effective schema (`DirectorySchemaProvider.attach_extensions`); call `attach(factory)` where a process opens its ledger |
| `service.type_detail`, `summarise`, `prepare_create`, `forms.type_form`, `watch.watch` | functions | What the API, MCP and TUI return for a type; the generated form (`form.yaml` groups); a polling directory watcher |
| `body.store_body`, `store_record_body`, `create_extension_record`, `read_body`, `load_body`, `recheck_body`, `list_body_quarantine` | functions | Object-backed bodies (`records/<type>/<id>/<sha256>.json`): validated, written once per hash, hash-verified on every read, damaged ones quarantined in `tl_body_quarantine` |
| `settings_link.refresh`, `refresh_from_ledger`, `clash_issues` | functions | The `settings.yaml` keys of the newest verified version of each usable type, registered in `tl_core.settings.registry` under the type name; a key another owner defines quarantines the package at sync |
| `errors` | exceptions | `UnknownTypeError`, `TypeNotActiveError`, `Body*Error` (all `ServiceError`) |

## Modules (`tl_core.modules`, P1-I1; ADR-0010)
| Symbol | Kind | Purpose |
|---|---|---|
| `ModuleSpec`, `load_modules`, `use_modules` | class, functions | What a module package gives the core: its record types, a factory for its projectors and two optional hooks. Modules are found through the entry point group `throughline.modules`; `use_modules` installs fakes in tests |
| `GENERIC_COMMANDS`, `require_generic_command` | constant, function | The generic commands that reach a record whatever its type, and the check every one of their handlers makes: a module record type allows only the commands its `ModuleSpec.generic_commands` lists (ADR-0010 addendum) |
| `module_projectors`, `module_record_types`, `bound_psets`, `ledger_numbering_patterns` | functions | What the core asks the loaded modules. `default_registry()` registers the module projectors after the core ones and before the outbox |
| `tl_core.services.records.create_module_record` | function | `Record.Created` plus the module's own events in one append, for a record type a module provides |
| `tl_core.numbering.config.numbering_for(conn)` | function | The file patterns plus the numbering patterns modules hold in the ledger; record creation and key detection in posts use it |

## Module roles (`tl_core.auth.module_roles`)
Per-module access for an account: `viewer`, `user` and `superuser` per project and module, derived from the account role or granted as `Account.ModuleRole*` events; the words each role holds are data in `schema/settings/module-roles.yaml`. `effective_roles` is the one resolver. Runbook: `docs/runbooks/accounts-and-access.md`.

## Offline classes (`tl_core.offline`)
Whether a node may capture a command while offline, pure and not yet called (Phase 3 wires it). A type's class comes from `tl:offline`: `full` (edited offline, merged), `draft_only` (drafted offline, issued online) or `none` (online only). `capture_allowed(type, command, node=...)` decides; a `controller`, `admin` or `company` command is never captured. The table is `OFFLINE_CLASSES` (`generated/offline_classes.py`; page `packages/tl-schema/src/tl_schema/generated/docs/offline-classes.md`). Any node kind but `authority` stops start-up (`TL_NODE_KIND`).

## Readiness contract (`tl_core.readiness`)
The frozen types, `load_checks()` (entry-point group `throughline.readiness_checks`, empty today) and `check_readiness_contract`, the read-only harness that tests a check against the contract. Reserved correlation prefixes `ready:`, `rollup:`, `progress:` and source prefix `job:` are in `tl_core.services.reserved`. The evaluation engine is designed, not built.

## Channels (`tl_core.channels`)
The core of the field channel (ADR-0035 to ADR-0038): the adapter contract, the notifier, the inbound door and the relay. The module
that owns the bindings and commands is `tl-mod-channel` (`packages/tl-modules/channel/README.md`). Core imports no module.

| Symbol | Kind | Purpose |
|---|---|---|
| `types` | module | Frozen adapter contract |
| `registry.load_channels` | function | Loads the channel adapters; fakes only with the dev flag `TL_CHANNEL_FAKES=1` |
| `reserved` | module | The reserved source prefix `channel:` |
| `grammar.parse_line` | function | Inbound line grammar |
| `limits` | module | Pure: `segments`, `cap_state`, quiet hours |
| `resolver` | module | Assignee text to account, exact match |
| `act.act_as_person` | function | The one gated path that runs a command as a bound person |
| `service` | module | A thin door over `notify` |
| `notify` | package | The notifier: `templates`, `classes`, `caps`, `meter`, `send`, `reply`, `fanout`, `feed`, `sources`, `worker`. Fixed templates only (key, kind word and link); classes `safety`, `blocking` and `fyi`; per-person and per-record caps; quiet hours; one notice record written and counted before the send; the clock injected. The web feed carries whatever a cap, quiet hours, an opt-out or a failed send stops |
| `inbound` | package | `receive` is the one door; `ReceiveEnv` carries the module's functions in |
| `relay` | package | Option B: thread messages sent as text |
| `stopwork` | package | `HALT`, `Y` or the press; tier A only |

Every channel command that a person sends from a text runs through `act_as_person`. Outbound notices never hold record text.
The module's rules are in `packages/tl-modules/channel/AGENTS.md`.

## Depends on / used by
- Depends on: `tl_schema` (generated DDL, effective schema, conformance), `sqlalchemy` (Core only), `pydantic`, `python-ulid`, `duckdb==1.5.5` (MIT; writes the archive Parquet, imported lazily), `cryptography` (Apache-2.0/BSD; Ed25519).
- Used by: `tl_adapters`, `tl_cli`, `tl_tui` (embedded client), later `tl_api`, `tl_mcp`.

## Commands
```
just test packages/tl-core
just test tests/services
```

## Configuration
| Setting or env var | Default | Notes |
|---|---|---|
| `TL_SCHEMA_DIR` | `schema/fixtures` | Package directory for the default schema provider; also holds `workflows/`, `links/` and `numbering/` (read on first use; tests install their own with `use_workflows`, `use_expected_links`, `use_numbering`) |
| `TL_ARCHIVE_DIR`, `TL_ARCHIVE_KEY`, `TL_ARCHIVE_PUBLIC_KEY` | `./dev/data/archive`, `dev/data/archive-signing.key`, `dev/data/archive-signing.pub` | Read by the `tl archive` and `tl restore` commands |
| `TL_WEBHOOK_ALLOWLIST` | empty | Comma-separated egress allow-list (`webhooks.egress.allowlist`): hosts, `host:port`, IPs or CIDRs that may resolve to private addresses |

Adapters supply connections.

### Record threads (P1-I7 WS-B; ADR-0018)
`tl_core.threads`: a thread per record (`thread:<record id>`, events `Thread.MessagePosted/Edited/Retracted/Dispatched`),
the slash-command parser, `ThreadPlanner` (preview, token), `handle_dispatch_from_thread` (confirm), the targets that map
a verb to existing commands, `build_summary` and the `thread.reminder` job. Settings: `threads.*` (five keys). Read
`docs/runbooks/record-threads.md` to switch it on.

## Rules specific to this package
See `AGENTS.md` in this directory.

## Status
Introduced in P0-I1. Last interface changes: P0-I8 workstream A (settings: the `tl_core.settings` package, `Setting.Changed` and `Setting.Locked`, the `ChangeSetting` command, delivery-engine policy providers and the feed's two settings; `docs/tickets/P0-I8/README-A.md`), P0-I6 workstream B (proposals service, `cur_proposals`; `proposals/types.py` is a frozen contract; `docs/tickets/P0-I6/README-B.md`), P0-I4 workstream A (query language and change feed; `docs/tickets/P0-I4/README-A.md`) and workstream B (`tl_core.files`; `files/types.py` is a frozen contract; `docs/tickets/P0-I4/README-B.md`). Before that: P0-I3 (links, numbering, workflow, atomic edit; decisions D1 to D28 in `docs/tickets/P0-I3/README.md`) and P0-I2 workstream A (pset services; `docs/tickets/P0-I2/README-A.md`). Rebuild all projections together (`docs/runbooks/rebuild-projections.md`). Identity added in P1-I0 workstream A (`tl_core.auth`, `schema/core/auth.yaml`, the `Account` and `AgentToken` projections; `docs/tickets/P1-I0/README-A.md`, `docs/adr/0009-authentication.md`). Known limits: Postgres guard reads need row locks (P0-I5); the workflow roles guard trusts the caller's role list (the account roles `admin` and `user` are separate); voiding a record does not flag its links stale; `reserve_range` is a stub; the idempotency key is ignored. Archive, verifier and signer (`tl_core.archive`) added in P0-I7 workstream A (`docs/tickets/P0-I7/A-PLAN.md`).
