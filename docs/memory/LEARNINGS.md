# Throughline build learnings

Project memory for the agents building Throughline. It holds facts that are too small for an ADR but
expensive to rediscover: environment quirks, tool gotchas, conventions that emerged, mistakes not to repeat.
It lives in git so every worktree and every future session sees the same memory, and humans can review it.

**Who reads it:** the orchestrator and supervisors, at the start of every session. Implementers do not read it;
a supervisor pastes a relevant entry into a ticket's *Brief references* when it matters.

**Who writes it:** any supervisor or the orchestrator, by appending entries at the end of the *Active* list in
the same commit as the work that taught the lesson. Implementers propose entries in their report under
*Learnings*; the supervisor decides. The file uses `merge=union`, so parallel appends merge cleanly.
Load the `throughline-docs` skill for the full rules.

**Entry format** (one entry per bullet block, IDs unique per increment):

```
- **L-<increment-id>-<n>** · <yyyy-mm-dd> · tags: <env|tooling|schema|ledger|tui|api|mcp|sync|tests|process>
  <one or two sentences: the fact, stated so it can be acted on>
  Evidence: <ticket, report, command output, or file:line>. Status: active
```

**Status values:** `active`; `superseded by L-…`; `promoted to <ADR-nnnn | AGENTS.md | skill | build-spec file>`; `archived (phase <n>, still true)` for a fact that holds but only mattered to finished work.
Entries are never deleted. At each phase exit the orchestrator marks superseded and promoted entries and moves
them to `docs/memory/archive/<phase>.md`, keeping the *Active* list under about 150 lines.
Archived entries keep their IDs: `grep -rn -A6 "<id>" docs/memory/archive/` finds one (`phase-0.md`, `phase-1.md`).

**Not for:** decisions that change a contract or interface (write an ADR), secrets or credentials, anything a
test or a generated artefact already enforces, or narrative history (that belongs in reports).

## Active

### env: Environment and dependencies: container limits, drivers, licences, worktree setup.

- **L-P0-SETUP-1** · 2026-10-09 · tags: env
  The build container has the Docker CLI but no Docker daemon. Anything that needs MinIO, Postgres, or other
  services must run natively or be mocked; `docker compose` is documentation only.
  Evidence: `docker ps` fails on `/var/run/docker.sock`; ADR-0002. Status: active

- **L-P0-SETUP-5** · 2026-10-09 · tags: env, tests
  Native PostgreSQL 16 starts with `sudo pg_ctlcluster 16 main start`; parity tests use
  `TL_PG_URL=postgresql://postgres:postgres@localhost:5432/tl_test`, which the SessionStart hook exports.
  Evidence: hook validation run. Status: active

- **L-P0-I6A-1** · 2026-10-09 · tags: env, process
  A new worktree has an empty `.venv`: run `uv sync --all-packages` once (plain `uv sync` installs no workspace package, and `just check`
  then reports 1790 pyright errors about unresolved imports). After a trunk merge that adds a dependency (pg8000), run it again.
  Evidence: first `just check` in `/home/user/wt/p0-i6a`; `ModuleNotFoundError: pg8000` after the P0-I5 merge. Status: active

- **L-P0-I5-O1** · 2026-10-09 · tags: dependencies, gates
  Check the licence of every new dependency and its transitive tree before adding it. psycopg 3 is LGPL-3.0, and
  linkml's hard `jsonschema[format]` pulls rfc3987 (GPL-3.0+). Both are copyleft, which is a human gate. Use pg8000 for
  Postgres, and keep the root `override-dependencies` that swaps in `jsonschema[format-nongpl]`. Name the licence in
  the relay NOTE and in APPROVALS.md. Policy and allow-list: ADR-0006.
  Evidence: orchestrator licence scan during P0-I5. Status: active

- **L-P0-I6C-8** · 2026-10-10 · tags: env, tooling
  Two implementer reports found shell traps in the Bash tool: `pkill -f <pattern>` matches the shell that runs it when the pattern is in the command line (exit 144), and a
  multi-line `cat > file <<'EOF'` inside a `&&` chain once hung until the 120 s timeout while the Write tool created the file at once. Use `pgrep` and a PID, and write files with
  the Write tool.
  Evidence: `docs/reports/P0-I6/P0-I6-T41.md`. Status: active

#### L-P1-I8-5 (env) Never clean `/tmp/pytest-of-root`: it is shared by every agent
The standing instruction to remove folders older than an hour from `/tmp/pytest-of-root` between runs is wrong when other supervisors run suites at the same time (it caused 767 errors in another run). Give each heavy run its own base temp (`--basetemp=/tmp/pt-p1i8-<name>`), read its exit code, and then remove that one directory. Evidence: coordinator correction of 2026-10-20; one age-based clean-up was run at the start of P1-I8 before the correction.

#### L-P1-I8-8 (env) One pytest session over several large packages is killed by the memory limit
`pytest packages/tl-core packages/tl-api packages/tl-mcp tests/...` in one process grew to 7 GB and was OOM-killed at 67 % (exit 137) with no failure before it. Run the packages one per process (`tl-api` alone takes 13 minutes, `tl-core` 36 seconds, `tl-mcp` 6 minutes, the root `tests/` shards under 2 minutes). Evidence: kernel `oom-kill` line for `pytest`, P1-I8 S6.

### tooling: Tool gotchas: pyright strict, ruff, Textual, shell and Bash traps.

- **L-P0-I5-A8** · 2026-10-09 · tags: tooling, ledger
  pg8000 differences that the adapter hides: it ignores libpq `options` (the schema goes in as the startup parameter `search_path`);
  it raises `IntegrityError` only for SQLSTATE 23505, so `engine.py` re-raises every class-23 error as `IntegrityError` (the append-only
  trigger, NOT NULL); it has no blocking wait for `LISTEN`, so `NotifyListener` runs `SELECT 1` every 50 ms and drains
  `conn.notifications`; result coercions are `register_in_adapter(oid, fn)` with fn taking the text value. The loader behaviour that
  `tl_core` relies on (canonical JSON text, ISO UTC timestamps, 0/1 booleans, int sums) is the same under both drivers.
  Evidence: `postgres/engine.py`, `postgres/notify.py`; 150 adapter tests pass on both adapters. Status: active

- **L-P0-I5-B1** · 2026-10-09 · tags: tooling, process
  Never name a module `types.py` (or `enum.py`, `json.py`) inside a package: a script or `python -` run from that directory puts
  it first on `sys.path` and the standard library's own imports break (`cannot import name 'MethodType' from 'types'`). The webhook
  package uses `base.py`.
  Evidence: `packages/tl-core/src/tl_core/webhooks/base.py` (renamed from `types.py` after the first ad-hoc script failed). Status: active

- **L-P0-I3-7** · 2026-10-09 · tags: tui, tooling
  Textual `OptionList` prompts and `DataTable` cells that are plain `str` are parsed as Rich markup, so `[x]` vanished from a
  row (`▶ [x] KEY` rendered as `▶  KEY`). Wrap row text in `rich.text.Text(...)`. `query_one("#id", Select[str])` raises
  `TypeError` at run time (subscripted generic): query `Select` and annotate the variable `Select[str]`. A screen method named
  `action_toggle` overrides `DOMNode.action_toggle` and fails pyright; use `action_toggle_select`. Textual's own command palette
  owns Ctrl+P: set `ENABLE_COMMAND_PALETTE = False` on the app before binding it.
  Evidence: `widgets/link_picker.py`, `app.py`, first pilot runs of `test_link_picker`. Status: active

- **L-P0-I8A-10** · 2026-10-10 · tags: tui, tests
  `pytest --snapshot-update` rewrites the tracked `snapshot_report.html` at the repository root as well as the `.raw` files: restore it with `git checkout snapshot_report.html` before committing. A new palette command or key map entry changes the palette snapshot (`test_snapshots_links.py::test_command_palette`) and the key map context list in `test_keymap.py`.
  Evidence: P0-I8-S19 (`git status` after the update). Status: active

- **L-P0-I8A-9** · 2026-10-10 · tags: tooling, security
  Hostile numbers and nesting raise errors other than the ones a parser documents: `yaml.safe_load` raises `RecursionError` (50,000 nested levels) and `ValueError` (integers over 4300 digits); `float(huge_int)` raises `OverflowError`; `json.dumps` of such an integer raises `ValueError`. Wrap the parse, the float conversion and the message formatting, and turn each into the domain error.
  Evidence: `tests/settings/test_exchange.py::test_a_file_that_breaks_the_yaml_reader_is_a_document_error`, `packages/tl-core/tests/test_settings_values.py::test_a_number_too_large_for_a_float_is_out_of_range_not_an_error`. Status: active

#### L-P1-I4-15 (tui) Two Textual name traps, and a table refill raises RowHighlighted after you have placed the cursor
`self.offset` (a widget's DOM offset) and `self._id` (Textual's own) cannot be attributes or methods of a screen: the first raised `TypeError` in `__init__`, the second `'NoneType' object is not callable` in the first reload; the screens use `first` and `_current_id`. Filling a `DataTable` (`clear`, `add_row`) posts `RowHighlighted` after the fill has returned, so a handler that reloads a dependent table (a schedule's snapshots) must do nothing when the highlighted row is the one already loaded, or every reload puts the dependent cursor back on row 0. The provided test `test_moving_between_schedules_loads_their_snapshots_and_a_reload_keeps_the_place` pins it. Evidence: `tl_tui/widgets/schedule_screen.py`, `activity_screen.py`.

### tests: Test conventions that no test enforces.

- **L-P0-I8A-7** · 2026-10-10 · tags: tests, process
  Adding a command to the API table, a tool to `PROPOSABLE_TOOLS` or an event type to the catalog breaks tests that assert literal counts or lists elsewhere: `len(COMMANDS) == 17` and the agent-refusal count of 13 in `tl-api`, `PROPOSE_TOOLS` and `PROPOSING` in `tl-mcp`, `register_write_tools`' assertion on the tool modes, the table lists of `test_generate.py` and `test_ddl.py`, and the webhook scenario. Run `just test` once after the contract amendment and fix all of them in the same commit.
  Evidence: the first full `just test` of P0-I8-A (3 failures, then 1 more in `tl-api`). Status: active

- **L-P1-I1-4** · 2026-10-12 · tags: tests, process, database
  Two defects of the supervisor's base blocked a ticket that was otherwise right. (1) SQL ordering: SQLite sorts NULL first and Postgres last, so a report that says "no class first" needs `ORDER BY (col IS NULL) DESC, col`, and a test that checks the order must run on Postgres before the ticket goes out. (2) A provided test that builds a command with `**more` from a dict literal of mixed values is typed `dict[str, str]` by pyright and fails strict checks in the implementer's tree: give the dict an explicit `dict[str, Any]`. Before a batch goes out: pyright and ruff on every provided test in its target path, and the Postgres variant of every test that touches ordering.
  Evidence: T11 review (`_SUMMARY_SQL`, `test_cli_tag_report.py`); fixed in `reports.py` and the provided test. Status: active

#### L-P1-I3-7 (tests) A CLI test that is about having no session needs AUTO_SIGN_IN = False
`packages/tl-cli/tests/conftest.py` signs an admin in before every command on Postgres. A test of "nobody is signed in" sets `AUTO_SIGN_IN = False` at module level and accepts either `needs the admin role` or `not signed in` (Postgres refuses earlier than SQLite). Evidence: `packages/tl-cli/tests/test_cli_proposal_access.py`.

#### L-P1-I3-11 (tests) A test that loops over what it found must first assert that it found something
The first version of the walking test read `app.routes`, which in this FastAPI holds `_IncludedRouter` objects and no route paths, found nothing, and passed. Assert the count (and a few known members) of what a walk finds before the loop, and run a new walker once against code that lacks the guard. Evidence: `test_the_walk_finds_the_command_routes_and_the_upload_routes`.

- **L-P1-I7A-14** · 2026-10-19 · tags: tests, tooling
  A test that provokes a constraint violation inside a unit of work must wrap it in a savepoint (`conn.begin_nested()`): Postgres aborts the whole transaction on the error and the unit of work's own commit then fails with "in failed transaction block", where SQLite carries on.
  Evidence: `tests/integration/test_int_runner_access.py::test_a_service_actor_is_unique_in_its_table`. Status: active

- **L-P1-I5-1** · 2026-10-17 · tags: database, tests
  Postgres cannot infer the type of a bare parameter in `CASE WHEN :p IS NOT NULL AND :p > col ...` (`could not determine data type of parameter $1`); SQLite accepts it, so a SQLite-only run passes. Choose the value in Python (read the row, compare, write) or `CAST(:p AS text)`. A slot named `to_json` with `tl:json` gets the column `to_json_json`: name JSON slots without the suffix (`to_parties` gives `to_parties_json`).
  Evidence: `projectors/thread.py` (first version failed `test_a_thread_counts_its_items_and_keeps_the_newest_date[postgres]`); `schema/modules/correspondence/correspondence.yaml`. Status: active

#### L-P1-I8-4 (tests) A module that joins every ledger breaks the pinned lists of other packages
Installing `tl-mod-schemareg` made seven tests fail at once (three DDL file lists, the view list, the webhook scenario that must produce every catalog event, the entry-point list): `pytest packages/tl-schema tests/contract tests/services/test_modules.py tests/webhooks` finds them in six minutes (L-P1-I2-6, again). A script rewrote the file lists. The scenario also needs one stream per new record type (`MODULE_STREAMS`).

#### L-P1-I8-13 (tests) A keymap or palette addition makes a TUI snapshot stale: put it in the ticket's tests
Adding `Ctrl+O` and its palette entry left `part 2` of the DONE gate red (the command-palette snapshot) although every ticket gate was green, because no ticket ran the snapshot test. A ticket that adds a binding, a keymap line or a palette command names `packages/tl-tui/tests` snapshot and keymap tests in its gate and regenerates the snapshot. Evidence: fix 4e1bba8.

#### L-P1-I8-15 (tests) `app.pop_screen()` does not run a `push_screen` callback; `screen.dismiss(None)` does
A modal that opens another (workbench to review) and must re-read when it closes only gets its callback from `dismiss`. A test that closes it with `pop_screen()` passes while the real `Esc` path is untested. Also: a `ruff: noqa` stub header sits in lines 1-2, so `sed 1s` clobbers it. Evidence: `schema_screen.py` `action_review`, T04a/T04b reports.

### process: Process rules: relays, workers, tickets, gates, concurrency and recovery.

#### L-P1-I7B-9 (process) Before a DISPATCH, grep every command and function a provided test calls
Third Depends miss in one workstream (T10d needed T10a's `/link`; T09b's tests call `tl thread show` and `tl thread post` of T09a). Procedure before each DISPATCH: for each provided test, list every CLI command, API route, tool and imported function it uses (`grep -n '"thread"\|^from tl_'`), and check that each is on the base or is named in the ticket's Depends. A ticket that depends on an unmerged ticket goes in a later batch. Also check the test count the ticket states against `grep -c '^def test'` of the file (T09a said 10, the file has 11; T09b said 9, it has 10).

#### L-P1-I8-3 (process) A reference-first ticket needs the provided test to fail on the stub and to be mutated against the reference before it goes out
T03 and T08: the stub fails 24 of 28 and 22 of 22 cases; 22 mutants of the impact reference and 29 of the mart references were killed except three that needed a test or are equivalent (a date cast that DuckDB does the same with or without `SUBSTR`; a `sorted()` on a set that only a hash seed can tell, covered with more paths; a table-presence test, then covered). Two survivors were missing tests (a table-presence check with only some silver tables; a one-decimal average that every fixture made whole). Evidence: `docs/tickets/P1-I8/provided/`.

#### L-P1-I8-14 (process) The whole-suite DONE gate exceeds the two-hour background limit: run it as separate background runs per part
`just gate` (4 parts, about 2 h with the parity of touched directories) was stopped by the background limit. The orchestrator starts each part (`dev/gate.sh` part k) and `gate-pg` as its own background run and reads each summary; a rerun after a fix covers the touched directories only. `test_int_inbound_worker` (live secrets = 112) failed in part 3 and passes alone: record it as flaky (112), not as a failure.

### security: Domain: security rules for services that take client input.

- **L-P1-I0A-7** · 2026-10-11 · tags: security, api
  A security review found three classes of mistake worth checking in any credential code: (1) a slow hash (or any slow step) inside a write transaction holds the global writer lock, so a flood of sign-ins stalled all writes for 17 s: hash first (`prepare_password`), write after; (2) a lock or message that differs by account kind or history is an oracle for which names exist, so every lock is the same 15 minutes; (3) a token, session or stream that is checked once stays valid after revocation, so long-lived streams re-check on a timer.
  Evidence: D6 review of P1-I0 S2b and S2c; `tests/auth/test_review_fixes.py`, `packages/tl-api/tests/test_auth_review.py`. Status: active

- **L-P1-I0A-20** · 2026-10-11 · tags: security, cli
  An option default that is only used when the flag is left out does not protect anything: `--actor user:root` bypassed the session check that the default went through. Put the check on the value (a click callback runs on defaults and explicit values alike), and let the target decide how much a stated identity is worth: a file you own, versus a shared database.
  Evidence: `tl_cli/actor_hook.py`, `session.check_actor`; `test_cli_session.py::test_outside_dev_no_actor_can_be_used_without_a_sign_in_not_even_a_named_one`. Status: active

- **L-P1-I1-8** · 2026-10-12 · tags: security, architecture
  When a module adds record types, check every generic command that can reach `cur_core_record`: they load a record by id and check only its scope, so they treated a module record like a core one. A tag class or a code list could be retitled by any signed-in person with `UpdateRecord`; the review found it, no test did. A module record type now allows no generic command unless its spec lists it, and the check lives in `tl_core` (`require_generic_command`), so the API, CLI, MCP and proposals all inherit it. Related: a field that records where something came from (`origin`) must not be client input, and a flag that turns off a check (`pattern_policy`) is a separate, role-gated command.
  Evidence: ADR-0010 addendum; `tests/services/test_modules.py`, `packages/tl-modules/engineering/tests/test_generic_commands.py`, `packages/tl-api/tests/test_api_engineering.py`. Status: active

- **L-P1-I2-17** · 2026-10-13 · tags: security, postgres, core
  A NUL (`\x00`) in any text sent to Postgres raises a driver error that carries the SQL statement and its values, and on SQLite it is stored without complaint, so a SQLite-only test never sees it. Refuse it where input enters: the core `Command` base class rejects a NUL in any string, nested or not, as a validation error (`contains_nul`), and a file reader treats any other control character as a problem of its row so a preview shows it and `--skip-invalid` can leave it out. When a hardening applies to every command, put it on the base class and test it on both adapters instead of fixing one command at a time (the first probe found `RegisterDocument` crashing on number, title, description and originator alike).
  Evidence: a0d5a83; `tests/services/test_command_text.py`, `test_imports_limits.py`, `test_cli_tag_import.py`. Status: active

- **L-P1-I3B-7** · 2026-10-17 · tags: security, tooling
  A library's read-only or lazy mode is not a bound. openpyxl `read_only` still builds a whole row (a cell at column XFD makes 16 384 cells) and the whole shared-strings table before a cap can look at it (99 KB of XLSX: 99 s, 7.7 GB), and pypdf `len(reader.pages)` decodes object streams (1.2 MB of PDF: 113 s, 1.3 GB). The fixes that held: stream the XML with `iterparse` and count elements, depth, strings, cells and characters as they come, removing each row from its parent; for pypdf, read `/Root/Pages/Count` only, read strict, lower its decompression limits per call with `pypdf.apply_configuration`, and scan the bytes first with linear C-speed passes (object streams, `/Length` past the end of the file, strings over a megabyte). A bound is proved by a crafted file of a few hundred kilobytes that finishes in well under a second, or by a limit patched down to a few units; never by a test that spends seconds. Measured with the fixes: the largest legal CSV (41 MB, 1 million cells) 2.7 s and 124 MB over the interpreter; the largest legal XLSX (20 000 x 50 cells) 8 s and 34 MB over.
  Evidence: `tests/test_xlsx_hostile.py`, `tests/test_pdf_hostile.py`; security review of b1c4e60 (H1, H2, H3). Status: active

#### L-P1-I3-10 (security) Put a rule that every body must obey in the body's model, and prove it by walking the published API
`refuse_reserved` was applied in the generic `/commands/*` endpoint and forgotten on the two upload routes, which build their commands from the same `request_model` bodies. A check in each route is a check a new route can forget. It now sits in the model validator `request_model` adds (mode `before`, so it runs on a body that is otherwise incomplete), and a test walks `app.openapi()` and posts a reserved value to every route whose body is one of those models, and fails if any route with a `source` field is not one. Evidence: `packages/tl-api/tests/test_api_reserved_identifiers.py`; security re-review of b5f5d41.

#### L-P1-I7B-3 (security) A preview token must hash the plan, not the viewer or the clock
Hashing `permitted`, `access`, the dry run's findings or a resolved `+2h` would make the token differ between the agent that proposed and the person that accepted (and between a preview and its confirmation a second later), so every proposal would fail as stale. The token is the SHA-256 of the record id and version, the command line and the planned commands' type and fields; a relative reminder time stays as typed and is resolved when it runs. The confirmation still plans again with the caller's own `holds` and refuses what they may not run. Evidence: `token_of` in `tl_core/threads/planner.py`; `test_the_token_names_the_plan_and_not_who_may_run_it`.

- **L-P1-I7A-15** · 2026-10-20 · tags: security, process
  Every new reader of records that arrives after a confidentiality rule exists (a worker, a dispatcher, a registry list, a thread route, a key or mention resolver) is a leak until it reads as a viewer. Automation has no session, so it needs a viewer of its own: `viewer_of(conn, actor)` gives every service actor the lowest viewer (what it may run and what it may read are separate questions) and never a person's clearance. Three places leak that the record reads do not show: the event log (a stream id of a record's thread, an enrichment value or an invocation names its target), the error text of a lookup (a hidden record must answer exactly as a missing one, down to the message) and a "no such account" answer (an account that cannot read the record is an unknown account). Test each surface with one restricted and one privileged record and compare the hidden answer with the missing one.
  Evidence: `tl_core/integration/actor_access.py` `viewer_of`, `confidentiality.hidden_event_streams`, `threads/visibility.py`, `packages/tl-api/tests/test_integration_confidentiality.py`. Status: active

- **L-P1-I7A-17** · 2026-10-20 · tags: security, process
  The job runner wraps every job in `system_view`, so any shared parser or resolver a job kind calls (`post_message` tag detection, `handle_post`, key lookups) resolves as the system and leaks ids to the thread's readers. A `JobKind` that writes text a person supplied must run that call under `use_viewer(viewer_of(conn, <the person or service actor it acts for>))`. Audit each new JobKind for it, and test with a plain user and a restricted record. A tag that names a record the poster may not read is a leak in the other direction too: readers of a thread must not be given the ids a message tags (`read_thread` drops them; the event is hidden by the payload scan of `core.Thread`).
  Evidence: `threads/reminders.py` `settle`, `integration/actions/jobs.py` `_complete`, `test_integration_confidentiality.py::test_a_reminder_tags_only_what_the_person_who_set_it_may_read`. Status: active

- **L-P1-I5-2** · 2026-10-18 · tags: security, tests
  The viewer defaults to the lowest clearance (ADR-0016), so a test helper that reads a record *after* the test raised its class reads nothing and fails with "not found". Run such a read inside `use_viewer(<a controller>)`; a test that sets a class and then asserts on the record owns the viewer for the whole body. The same default makes every code path that forgets to set a viewer fail closed, which is the point: do not "fix" a red test by widening the default. Evidence: `packages/tl-modules/documents/tests/test_document_commands.py::test_confidentiality_changes_only_through_its_own_command`.
  Status: active

- **L-P1-I5-3** · 2026-10-18 · tags: security, tests
  A child record (a thread, a clock, a revision) is readable only when its parent row is, and a child whose parent row cannot be found is hidden from everyone. A scenario that appends module events raw must therefore point each child at the stream it made for the parent (`PARENTS` in `tests/webhooks/scenario.py`), and must not use a sample payload that changes the class of a record the subscription owner reads. Evidence: the webhook catalog contract failed with the 40 events of the child types until the scenario was fixed.
  Status: active

#### L-P1-I4-20 (security) A mark the module relies on must be a value a client cannot set, and checked in two fields
The module told its own flags from a person's by the event source `svc:schedule`; the API's source pattern accepted that string, so a person could flag a link with it and have the module restore it. `svc:` is now a reserved source prefix (`tl_core.services.reserved`, with the API walk test), and the module also requires the actor of the flag event to be the service. When a module keys behaviour on a field of an event, grep every route that lets a client write that field, and test the forgery (a flag with the module's source and a person's actor stays flagged). Evidence: `tests/test_publish.py`, `test_api_reserved_identifiers.py`.

- **L-P1-SEC1-1** · 2026-10-17 · tags: security, tests
  A value that grants rights must not be a field of the shared command model: `TransitionWorkflow.actor_roles` was "trusted input" by comment only, and every entry point that builds a command from outside data (HTTP body, accept body, a CLI option, a TUI menu, the sim client) could fill it. Make it an argument of the handler that only the entry point's authenticated code can pass (the pattern of `by_module`), with "none" as the default. When a review finds one such hole, grep for every reader of the field and every writer of a similar one (here: `actor_roles`, the accept body `roles`, `?role=`, `--role`) before fixing only the route reported.
  Evidence: `tl_core/workflow/roles.py`, `test_api_workflow_roles.py::test_the_walk_finds_the_bodies_and_none_takes_workflow_roles`, ADR-0013 addendum. Status: active

#### L-P1-I8-2 (security) Counts in a stored report are data for every reader
The impact report of a package is stored in an event the whole company can read, so its record counts are taken as the lowest reader (`confidentiality.LOWEST`), never as the analyst. A count that includes a restricted record tells every reader that one exists. Evidence: `tl_mod_schemareg/analysis.py` `gather_facts`.

#### L-P1-I8-6 (security) A reclassified parent leaves its children in the lake unless the sync looks for them
`last_seq` moves for the document that is reclassified, not for its revisions, so "replace the rows whose `last_seq` changed" left the revisions (and their core records and values) of a newly restricted document in silver, and never copied them back after a declassification. The sync now deletes every silver row with a hidden record at an end and copies the readable records of the confidential families that the lake lacks. Storing the hidden ids in the lake to compare with was wrong: it put the ids of restricted records into a table every reader can query (`test_confidential_rows` caught it). Evidence: `tl_lake/sync.py` `_purge_hidden`, `_visible_again`; `packages/tl-lake/tests/test_document_silver.py`.

#### L-P1-I8-10 (security) Reserve the source and correlation prefixes of a new bulk writer in the same commit
`tl_core.services.reserved` lists the source prefixes (`svc:`, `compensation:`, ...) and correlation prefixes (`derive:`, ...) that no client command may carry. The loaders write as `legacy:<system>` with a `load:<ulid>` correlation id, so both were added there; compensation still reverses the ids the run recorded, not the events that carry the correlation id. Evidence: `reserved.py`; `LoadRun.Loaded.record_ids`.

- **L-P1-I6-6** · 2026-10-20 · tags: security, ledger
  A feed card made by the generic rules is hidden only through the records it is tagged with, so an event that names no record in its payload makes a card that nobody can hide: the correspondence events (`Correspondence.Defined`, `ClearanceGranted`) and `File.Processed` (it carries the file, not the record) leaked "ctl defined a commercial" and "svc:scanner processed 2 files". Tag a confidential stream's events with the stream, look the record of a file event up in `cur_files`, and test per reader by comparing counts with a reader who may read nothing: a summary holds no token to search for. Cards projected earlier need `just rebuild-projections feed`.
  Evidence: `tl_core/feed/cards.py` (`subjects_of`), `tl_core/projection/feed.py` (`_subjects`), `test_the_feed_cards_do_not_tell_a_reader_what_happened_to_what_they_may_not_read`. Status: active

- **L-P1-UX-1** · 2026-10-21 · tags: process
  Narrow Allowed paths plus a consequential pin cost the most time in P1-UX: a test or snapshot outside the paths broke only because the screen now showed the intended words, and each one cost a block, decide, respawn, regate, review loop of 20-50 minutes. Skill rule 12 now lets the author update such a pin, keep a technical-mode counterpart and list it in the report; size work by coherence (a builder piece per area), not many tickets with narrow paths.
  Evidence: T05, T08c, T09b, T10 reports; `5a05125`. Status: active

- **L-P1-UX-2** · 2026-10-21 · tags: tui, tooling
  Never name a Textual `App` attribute `display`: it is a CSS property, so the display mode lives on `app.display_mode` and `mode_of` takes the app (or any object with `display_mode`), never a widget; a widget gives plain mode silently. A `DataTable` consumes Enter, so a register opens records on `RowSelected`, not a priority Enter binding. A widget whose text depends on the mode defines `refresh_for_display_mode()`.
  Evidence: D10, D22; `tl_tui/display.py`; S2 and T00 reports. Status: active

- **L-P1-UX-3** · 2026-10-21 · tags: tests
  A fixed-date fake world needs a pinned today: tests that read the wall clock broke on trunk in October 2026 (domain_screen, fixed in `2e8285c`) and the same class will break again. Pass a clock or pin `today` in the world builder instead of reading the system date. Seed a fake with the shape the screen needs (`add_stored_record`, `metadata_by_type`, a labelled `Labels`), or a plain-word test passes for the wrong reason.
  Evidence: STATE TRAPS; T01, T05, T08c reports. Status: active

- **L-P1-UX-4** · 2026-10-21 · tags: process
  Verify every gate path exists before dispatch: `just gate` with a missing test path exits 4 and reads red (T10 named `test_help_screen.py`, which did not exist). A tl-tui ticket is always `review: full`: `reviewer-lite` excludes tl-tui, and T05 and T09e merged as lite before this was learned (D32).
  Evidence: T10 Q1; D32. Status: active

- **L-P1-UX2-1** · 2026-10-22 · tags: process, licences
  Read a dependency's licence from its installed metadata (`importlib.metadata`, `dev/tools/check_licences.py`) before an owner decision is framed as "permissive": textual-image was approved on that word and is LGPL-3.0-or-later, so S4 stopped on its first attempt and a replacement (rich-pixels 3.0.1, MIT) needed a second decision. A wheel with no licence field and only a LICENSE file needs a named allow-list entry, not a looser rule.
  Evidence: S4 report, STATE D9, `dev/tools/check_licences.py` (`MIT_FILE_ONLY`), `caf2a9a`. Status: active

- **L-P1-UX2-2** · 2026-10-22 · tags: process, tooling
  A container restart ends every running workflow run and agent; the work on disk survives. Resume a lost run by its run id, from its last commit, instead of dispatching the piece again, and check `git status` in the worktree before anything is re-run. P1-UX2 lost work to four restarts this way.
  Evidence: `docs/reports/P1-UX2.md` (Deviations), STATE TRAPS. Status: active

- **L-P1-UX2-3** · 2026-10-22 · tags: tui, standards
  The columns of a company standard hold codes (`STR`, `ISO`, `PIP`, `47`). A screen shows plain words only if the standard's code lists are read: `list_code_lists(scope)` gives `{list: {code: label}}` and `labels_load` keys each list by its column and by its list name. A new log that shows a standards column needs one test with a code in the cell (plain shows the label, technical keeps the code).
  Evidence: S3 report (D10), `labels_load.py`, `test_standard_code_labels.py`. Status: active

- **L-P2-I1-1** · 2026-11-05 · tags: process, schema
  Check whether a "target-level" fix is possible before writing a Haiku ticket: retire keeps the key taken and no event revives a node, so a loader reload could not be fixed in the loader. It needed a new event and command (S7), a piece with a human gate.
  Evidence: D58, `docs/reports/P2-I1/S7.md`. Status: active

- **L-P2-I1-2** · 2026-11-05 · tags: tooling, gate
  A seven-package `just gate` in one pytest session is OOM-killed when other builders run pyright beside it. Gate per package with the same paths and keep one summary per package.
  Evidence: `docs/reports/P2-I1/T11.md` deviation 2. Status: active

- **L-P2-I1-3** · 2026-11-05 · tags: process, review
  Review a demo or a report only against the final run: a reviewer read the stale report from the failed first run and returned changes requested. Refresh the report before review.
  Evidence: T08 review, `docs/reports/P2-I1/T08.md`. Status: active
- **L-P2-WEB1-1** · 2026-11-04 · tags: process, tests
  A page that is a twin of a terminal screen is only a Haiku ticket when the terminal logic is already a Textual-free module (01-tiers 6 item 2). S4's first checklist run failed for the record screen and the awp and M4 screens; one builder piece that moves the logic (S6) made the tabs and twins cheap. Run the checklist after the interface is in the tree, and split twins one page each.
  Evidence: D16, D19, D25, D34, D39. Status: active

- **L-P2-WEB1-2** · 2026-11-04 · tags: web, security
  A server-rendered POST needs the origin check even when it carries no token: sign-in had none, which made login CSRF possible (F1). Fail closed for the guard (`run_command(guard=True)` default; the JSON endpoint opts out), and count a refused origin as no failure in the rate limiter.
  Evidence: SECFIX report, F1 to F3, `b817341`. Status: active

- **L-P2-WEB1-3** · 2026-11-04 · tags: web, tests
  Test seeds that attach files or hold hidden records may only work on SQLite: `seed_hidden_world` fails on Postgres, so `gate-pg` on a new package errors at baseline. Check the seed on both adapters when the first page test is written, and name the unknown-project answer (empty 200 versus 404) in the spec.
  Evidence: Q4, T20 orchestrator decision. Status: active
- **L-P2-I3-1** · 2026-11-07 · tags: tests, process
  Ported acceptance scripts live as `acc_*.py` helpers inside the module's own tests dir and are imported by test files of other packages (tl-api, tl-mcp, tl-tui, tl-cli). That cross-package import is accepted: the Worlds and check functions stay in one place. The seed ledger takes about 1 s to build in a test; the 2 m 15 s of `S3.py --keep` was the checks.
  Evidence: T11 report Deviations, review F4. Status: superseded (P2-UX2-TH1: the helpers moved to `packages/tl-testkit`; tests import `tl_testkit.*`; a guard test refuses a cross-directory `sys.path` insert)

- **L-P2-I3-2** · 2026-11-07 · tags: tests, env
  The 4-part whole-suite gate OOMs on 16 GB once a module has this many tests. Run `just gate` per folder (one part per package directory) on the integrated branch, and name the touched test files for a ticket gate.
  Evidence: orchestrator r13 note; T11 gate ran touched files, not whole directories. Status: active

- **L-P2-I3-3** · 2026-11-07 · tags: cli, process
  A CLI option that takes a record id is unusable when no read command prints ids: `tl mat move --for-line` needs an id but `mto show` and `mto list` print keys. Make write options take the key a read prints, and check every id-taking option against the read output in the ticket.
  Evidence: T10 report Learnings; follow-up 1 of `docs/reports/P2-I3.md`. Status: active

- **L-P2-I4B-1** · 2026-11-15 · tags: tests, process
  A provided test must be lint-clean (ruff, format, pyright) at the path where it lands. T06's provided test had a 104-character line and broke `just check` for S1 and later tickets; the supervisor now formats it at its landing path before commit.
  Evidence: S1 and T06 reports, S1-F2. Status: active

- **L-P2-I4B-2** · 2026-11-15 · tags: tests, ledger
  The SQLite adapter's `_on_begin` runs `BEGIN DEFERRED` through `exec_driver_sql`, so `before_cursor_execute` sees it and one read counts as two. Statement-count tests filter `BEGIN`, `COMMIT`, `ROLLBACK` (or count writes only, as `tl_core.readiness.harness` does).
  Evidence: T05a and T05b reports. Status: active

- **L-P2-I4B-3** · 2026-11-15 · tags: tests, process
  A new readiness check that blocks by default breaks every seed or script that expects "ready": `labour_requested` blocks when hours are set and no labour requisition exists. In the same ticket, seed approved labour requisitions in demo, accept and tour data, and list the affected scripts.
  Evidence: D10, Q3, T05b amendment 2. Status: active

- **L-P2-I4B-4** · 2026-11-15 · tags: api, tests
  Module role `derive` gives every `user` account the `user` word per module unless an explicit grant exists; an explicit module grant replaces the derived roles. A viewer grant therefore removes `register`, which is the easy way to build a person with no word.
  Evidence: T09a report. Status: active
- **L-P2-X2-1** · 2026-11-15 · tags: api, tests
  An agent's right to file comes from an explicit grant (`GrantModuleRole`), never from a role derived from its account. Any fixture, demo or script that files as an agent must grant it first, and a missing grant reads as a missing scope (404).
  Evidence: D2, D7; T08 to T11 grant fallout. Status: active

- **L-P2-X2-2** · 2026-11-15 · tags: env, tests
  The whole-suite DONE gate on a 16 GB box is OOM-killed when run as one session. Run `just gate` per test directory and keep one summary each.
  Evidence: P2-X2 DONE round; same cause as L-P2-I3-2. Status: active

- **L-P2-X2-3** · 2026-11-15 · tags: tests, process
  A provided test is linted where it lands, not where it was written. Stub-style or long lines that pass in the spec directory fail `just check` in the target package; run lint on the copy when staging it.
  Evidence: S1 seam docstring E501 wrapped by the orchestrator; T07 to T11 pins. Status: active

- **L-P2-X2-4** · 2026-11-15 · tags: tests, api
  Admin-only streams (`Agent.*`) never reach webhooks. A webhook contract or scenario test must exclude them, or it fails on the stream and not on the code under test.
  Evidence: T07 report; `docs/reports/P2-X2/T07.md`. Status: active

- **L-P2-VP1-1** · 2026-12-08 · tags: process, tests
  When several tickets add to one module, give each a per-ticket function name (`build_labour`, `build_material`) and its own marker comment in the shared file and in the shared pin test. A bare `build` binds to the last definition, and the markers let the three branches merge with no conflict.
  Evidence: T01a, T01b, T01c reports; clean merge of the three. Status: active

- **L-P2-VP1-2** · 2026-12-08 · tags: process, tests
  A ticket that expects "event count +1" must name the event type: a create with `--for` writes the record, `Requisition.Raised` and a `requires` link (four events, not one). Count the named event in demos.
  Evidence: T01a deviation 1 (298 to 302). Status: active

- **L-P2-VP1-3** · 2026-12-08 · tags: tooling, tests
  The server lower-cases response header names. A demo or test that greps a header uses a case-insensitive match (`grep -i`).
  Evidence: T01a deviation 3 (`HX-Refresh`). Status: active

- **L-P2-VP1-4** · 2026-12-08 · tags: tests, process
  A demo negative check must reach the check it names. `variant=nosuch` hit the missing-row 404 and never the unknown-project check; send a valid variant. Make a helper that prints nothing on success echo the passed check, so the expected line in a ticket can be seen.
  Evidence: security review F1, T04 report. Status: active

- **L-P2-VP1-5** · 2026-12-08 · tags: tooling, env
  `ruff format` puts two blank lines before a comment that sits directly above a top-level `def`, which shows as a whitespace-only difference in a shared marker region. Also `just check` takes longer than the 120 s foreground limit: run it in the background from the start. Ticket headers should not hardcode a worktree path; the harness gives its own.
  Evidence: T01a, T01b, T03 reports. Status: active

- **L-P2-VP2-1** · 2026-12-10 · tags: process, tests
  A change that adds a module, route, error class, access word, setting row or screen row also updates every pin and snapshot that counts or lists them (command table, error table, access-word count, openapi, route order, viewer rows, TUI snapshots), in the same ticket. Tickets that skipped this left 22 tests red at the DONE gate (7 groups, A to G) plus 2 snapshots, each fixed by a late ticket (T25 to T32). Name the pin directories in the ticket's gate.
  Evidence: STATE D59 to D62; T25 to T32 reports. Status: active

- **L-P2-VP2-2** · 2026-12-10 · tags: tests, tooling
  A write below a company lock is refused by the service, so a lock test sets the personal value first. Settings history is cumulative: count writes from a baseline, not from zero.
  Evidence: S3 report, T07 report. Status: active

- **L-P2-VP2-3** · 2026-12-10 · tags: tooling, env
  `test_declared_dependencies` reads installed metadata: run `uv sync` first, then `uv lock --offline` rewrites only the one package entry. The `tl_web` import allowlist rejects `tl_core.services.errors`: re-export the class from the allowed core module with the import-as form.
  Evidence: T10b report; T07 report (`SettingLockedError` from `tl_core.viewer.pane`). Status: active

- **L-P2-VP2-4** · 2026-12-10 · tags: tests, api
  The CSP header names the viewer origin on every web answer, so a "no viewer text on this page" check reads the body only. A reader or setting read once per app (viewer origin) adds statements to the first recorded call: serve the app once before a statement-count walk.
  Evidence: T08 report; T30 (intent walk, 8 cases). Status: active

- **L-P2-VP2-5** · 2026-12-10 · tags: process, tests
  A whole-suite part that runs close to an hour shows load flakes (5 s waits around a real server restart). Triage by running the file alone on the head and on trunk: passes alone is a flake, fails alone on the head only is a regression. A loosened wait is not a fix.
  Evidence: D62 (live_remote banner test passes alone 4/4). Status: active

- **L-P2-SCH2-1** · 2026-12-10 · tags: process, tooling
  `just gate | tee .gate/summary.txt` fails when `.gate/` is missing, because `gate.sh` creates it only after `tee` opens the file: run `mkdir -p .gate` first. A long-lived branch must take its base branch's fixes before its DONE gate; P2-SCH2 ran red parts that the merged P2-VP2 triage fixes (T25 to T32) cleared.
  Evidence: T09 report (deviation 3, gate note); merge 3dac73f5b. Status: active

- **L-P2-SCH2-2** · 2026-12-10 · tags: tests, api
  An `admin` account holds every module word (`effective_roles` step 2), and every shipped non-admin role derives `schedule.view`. A ticket rule that an admin is refused must say so explicitly, and a "no word" reader needs a one-holder patch of the derived words (or a per-project `viewer` module grant).
  Evidence: T07 report, D25; T04 report (deviation 2). Status: active

- **L-P2-SCH2-3** · 2026-12-10 · tags: tests
  Default `status=current` returns the baseline plus the latest update, so `total` does not grow when a new update is certified: use `status=all` for counts. The same XER bytes cannot make two snapshots of one schedule (`DuplicateSnapshotError`): change the file for each snapshot.
  Evidence: T07 report (learnings). Status: active

- **L-P2-SCH2-4** · 2026-12-10 · tags: tooling, process
  A CLI group's name comes from its attribute (`certified_app` gives `certified`, `tl_cli.main._group_name`): copy it from `tl <group> --help`, never from a staged note. Trace each docs claim to a report or test before writing it.
  Evidence: T09 report (deviation 1, review fixes). Status: active

- **L-P2-MOD2-1** · 2026-12-13 · tags: process, tests
  A change that adds routes, settings rows or stored-file readers moves the pins that name them in the same piece. S4 left three stale (route set, file-read callers, seven viewer rows) and the whole-suite gate found them hours later. Put `test_module_hooks_api`, `test_file_read_callers` and `test_viewer_origin` in that piece's gate paths.
  Evidence: PINFIX report; `.gate/summary-done.txt` (3 FAILED). Status: active

- **L-P2-MOD2-2** · 2026-12-13 · tags: tests, ledger
  A pset guard must cover every write path, not only `SetPsetValues`: the generic `psets` of `Record.Created` and `Record.Updated` skip pset validation, so the `xref` guard was bypassed on `core.Record` (Sec review F1 MD). List the doors (create, update, module update, reader type filter) in the piece spec.
  Evidence: S8 report (Learnings), `psets.py` `guard_pset_write`. Status: active

- **L-P2-MOD2-3** · 2026-12-13 · tags: process, tooling
  A docs-only ticket needs explicit gate paths in the workflow: an empty list runs the whole suite, and a gate with no summary file reads as red. Name one cheap test path, or mark the ticket `gate: none`.
  Evidence: T16 report (Gate fix, second pass). Status: active

- **L-P2-MOD2-4** · 2026-12-13 · tags: tests, schema
  A document number's type segment must be a `DocumentType` code (`MDL` is not one, use `GA`), and a pinned demo number must be checked against what the same generator already creates. The demo models use the 0901+ range, which the P200 generator's counters (up to about 36) never reach.
  Evidence: T11a report (deviation 1, learnings). Status: active

- **L-P2-MOD2-5** · 2026-12-13 · tags: tests, env
  Demo and driver SQL must run on both backends: a boolean column is `AND NOT voided`, never `voided = 0`. Run a new driver on postgres before review; the generator alone takes about 560 s there (40 s on sqlite).
  Evidence: T11b report (review F1), T11b run times. Status: active

- **L-P2-MOD2-6** · 2026-12-13 · tags: process, env
  The whole-suite `just gate` takes about 7 hours on this box (the confidentiality walks print no counts). Start it detached as soon as the last piece merges, not at DONE, and read `.gate/summary*.txt` once.
  Evidence: T10 report (gate part 1, 13 to 16 min); `.gate/summary-done.txt`. Status: active

- **L-P2-MOD2-7** · 2026-12-13 · tags: tests
  A reader-side test that needs a value its module's write guard refuses writes it with the guard's module absent (`tl_testkit.models.world.without_xref_guard`), never by loosening the guard. A pin that says "X is not an agent action" moves with the allow line that flips it.
  Evidence: FXGUARD report (Cause, Fix). Status: active

- **L-P2-MOD2-8** · 2026-12-13 · tags: tests, tooling
  `tl_web` may import only the `tl_core` prefixes in `tests/test_web_imports.py`: a ticket cannot catch a `tl_core` class by name from `tl_web` unless an own ticket adds the prefix. A mutation test for a template guard swaps the guard for `true`; deleting it can pass when the server already answers `open.kind none`.
  Evidence: T06a report (deviation 1), T06b report (deviation 1). Status: active

- **L-P2-MOD2-9** · 2026-12-13 · tags: tests
  An account cannot be made with no role (`InvalidAccountError`), so a "no access word" test patches `module_roles._derived`. On the SQLite dev ledger an account-less actor holds `dev:user:<name>`: turn `dev_ledger` off to reach the empty-id path.
  Evidence: T02a report (deviations 2, 3). Status: active

- **L-P2-MOD2-10** · 2026-12-13 · tags: tui, tests
  `FakeClient.locations` is keyed by the record id (`REC...`), not the key (`FV-1001`); a wrong key shows no section and fails silently. `FakeClient.get_setting` cannot return a platform-scoped value (`api.public_base_url`): use a test subclass.
  Evidence: T08 report (deviation 1, learnings). Status: active

- **L-P2-MOD2-11** · 2026-12-13 · tags: schema, tests
  Models records carry no key (`RegisterModel` writes None), so fake locator hits keyed `MDL-0001` never resolve; model hits in a demo come from `xref`. `tl_tui` reads locations through `tl_api` body types, with no dependency on `tl-mod-models`.
  Evidence: STATE D38, D24. Status: active

- **L-P2-MOD2-12** · 2026-12-13 · tags: mcp, tests
  MCP sets the viewer to the lowest clearance on every call for every actor (ADR-0016 section 3, `guarded`), so a demo or walk check of "a controller sees the restricted record" is true over the API and false over MCP. Write the expectation per surface.
  Evidence: T11d report (ticket expectation corrected). Status: active

- **L-P2-MOD2-13** · 2026-12-13 · tags: tooling, env
  `just check` and a named `just gate` run past the 120 s foreground limit in a fresh worktree: start them with `run_in_background` once and wait for the exit, never a second copy. A `| tail` after `just` hides its exit status.
  Evidence: T02b, T14, T15, T16 reports (learnings). Status: active

- **L-P2-MOD3-1** · 2026-12-15 · tags: tests, process
  A piece gate that names only its own paths leaves stale pins in other directories: S1 (offline drafts set, command counts), S2 (held-upload callers), S4 (route set in `test_module_hooks_api`), the error table, command counts. Only the whole-suite gate found them (PINFIX). A piece spec's "Pins" section must grep `tests/` for route lists, error-class tables, command counts, file-reader lists and drafting sets, and the gate names those files.
  Evidence: docs/reports/P2-MOD3/PINFIX.md. Status: active

- **L-P2-MOD3-2** · 2026-12-15 · tags: process, env
  A workflow's worktree id must not collide with another job's: the S1 gate ran in `/home/user/wt/s1`, which held the MCPREAD branch, and answered `exit 4, no tests ran`. Prefix the id with the increment (`p2-mod3-s1`) and run `git -C <wt> branch --show-current` before reading a red gate as code.
  Evidence: docs/reports/P2-MOD3/S1.md (gate fix). Status: active

- **L-P2-MOD3-3** · 2026-12-15 · tags: process, tests
  A demo-driver implementer that cannot run the demo can ship a call to a function that does not exist (T7b2 `world.found`, fixed by running the modes). Run every driver mode once on sqlite before review; a demo driver ticket is not reviewable from the diff alone.
  Evidence: docs/reports/P2-MOD3/T7b2.md (F3 "fixed by running"). Status: active

- **L-P2-MOD3-4** · 2026-12-15 · tags: schema, api
  Scope-versus-record class gap: `xref` copies a label (the scope title) from a row the guard had not classified, so a scope stricter than the record leaked its title. A guard on a copied text must classify every row the text comes from, and every read of it must re-check the row for the reader, because a later reclassification keeps the old text (guard stops only new writes).
  Evidence: docs/reports/P2-MOD3/SEC-F1.md; DEFERRED row on reclassified labels. Status: active

- **L-P2-MOD3-5** · 2026-12-15 · tags: tests
  Non-deterministic values in a parametrised test id (`os.urandom` bytes in `test_snapshot_reencode`) make xdist workers collect different ids ("Different tests were collected"). Seed the bytes (`random.Random(n).randbytes`); never put bytes, set order or environment in an id.
  Evidence: docs/reports/P2-MOD3/PINFIX.md (tl-api-8). Status: active

- **L-P2-MOD3-6** · 2026-12-15 · tags: env, tooling
  A container restart (signal 15) kills a detached gate and loses the part. Rerun the same command: the ok-key resume skips parts that already passed. Do not read the kill as a test failure and do not start a second copy beside a live one.
  Evidence: S1 report (gate-pg killed by signal 15, rerun once); orchestrator DONE gate. Status: active

- **L-P2-MOD3-7** · 2026-12-15 · tags: process, docs
  A docs ticket must not name files owned by tickets not yet merged: T7c's `AGENTS.md` row named the two demo drivers (T7b1, T7b2) and the implementer stopped, correctly. Run the "named paths exist" check against the merge order when writing the ticket, or order the docs ticket last.
  Evidence: docs/reports/P2-MOD3/M3T7C.md (Blocked). Status: active

- **L-P2-RT1-1** · 2026-12-19 · tags: env, tooling
  The gate-runner agent is cut at 10 minutes, and a whole-suite or multi-part gate runs 30 minutes or more. Run a long gate detached (background, read `.gate/summary.txt` after exit); a killed `dev/gate.sh` leaves that file empty, read `.gate/summary-live.txt`. An outer `timeout 900` kills `just gate <paths>` at 15 minutes.
  Evidence: S4, T1a, T1b reports; S8 (one run, 30 min 29 s). Status: active

- **L-P2-RT1-2** · 2026-12-19 · tags: tests, process
  A new module, command, event or `SUBJECT_LINKS` row moves pinned tests outside its ticket: the agent command count (`test_api_proposals.py`, +11), CI shard timing rows (`durations-baseline.txt`), the module roles log snapshot, the webhook scenario rows (`MODULE_STREAMS`), the hidden-SQL size cap. Run `just pins` once it exists and name these paths in the gate line; only the whole-suite gate before DONE finds the rest.
  Evidence: docs/reports/P2-RT1/S8.md, S9.md (nine failures). Status: active

- **L-P2-RT1-3** · 2026-12-19 · tags: tests, schema
  A command that makes a `feed_policy: none` event needs a row in `tl_core/feed/cards.py` `POLICY_EVENT_TYPES`, or the policy is not read and a card for a hidden record leaks. A forms slot named `code` is barred by `test_forms_schema.py`; S7 used `form_code`.
  Evidence: S4 and S6 reports (F1 MD), S7 deviation 1. Status: active

- **L-P2-RT1-4** · 2026-12-19 · tags: tooling
  `ruff format` rewrites the marker-comment blocks that tickets add to `packages/tl-web/tests/walk.py` (one marked block per ticket, so parallel tickets do not conflict). Run `just check` after each merge there; the orchestrator reformatted the file once after T0b.
  Evidence: commit 1eb221d66 (format walk.py markers); D33. Status: active

- **L-P2-RT1-5** · 2026-12-19 · tags: tests
  `quality/tests/test_punch_commands.py::test_valid_time_is_not_in_the_future_nor_before_the_raise_day` fails between 00:00 and 01:00 UTC (it clears now minus one hour). A red gate in that window with this test alone is the clock, not the change: rerun after 01:00 UTC. A fixed clock is a DEFERRED row.
  Evidence: S6 deviation 4 (run at 00:35, green after 01:00). Status: active

- **L-P2-RT1-6** · 2026-12-19 · tags: process, docs
  A docs-only ticket has no test directory in its diff, so its gate needs explicit test paths; name each path and `ls` it first (a path that does not exist makes the gate fail or run nothing). The same holds for pin-list paths in any piece spec.
  Evidence: D15 (S1, S4, S5 gate lines fixed); T5c2 gate (`.gate/` missing made the run exit 1 after PASS: `mkdir -p .gate`). Status: active

- **L-P2-RT1-7** · 2026-12-19 · tags: schema, tests
  Evidence a step requires must match a form by a stable code, never by the generated record key (`TPL-<n>`): S7 added `forms.Template.form_code` after the demo found that no real pour could be recorded. A driver for a feature must reach the same state as users do; test-only helpers (`RtWorld.rename`) hide such gaps.
  Evidence: S7 report; Q8 (STATE r6). Status: active

- **L-P2-RT1-8** · 2026-12-19 · tags: process, env
  The whole-suite gate before DONE found nine pin-list failures (S8, S9); a part can hit the 3600 s part cap when it runs beside other heavy runs. Raise `TL_GATE_PART_CAP` and split the part by directory; the ok-key resume skips passed parts on a rerun.
  Evidence: S8 (3832 passed, 1830 s alone); L-P2-MOD3-6. Status: active

- **L-P2-RT1-9** · 2026-12-19 · tags: process, env, confidentiality
  The Postgres run of `tests/confidentiality` took over an hour and hit the 3600 s part cap twice (`just gate-pg`, with and
  without other parts; no result). The owner deferred confidentiality test runs to the pre-live checklist (`DEFERRED.md`);
  gates run the sqlite suite only when a piece changes confidentiality code. Do not retry the Postgres run before then.
  Evidence: `.gate/summary-pg.txt`, `summary-pg-b.txt`; owner words 2026-12-19. Status: active

- **L-P2-FIELD-1** · 2026-12-20 · tags: tests, process
  A ticket gate on its own paths misses guard and expectation tests: adding a module broke eight hard-coded sets in tl-schema, the tl-tui settings screen and snapshots, the settings key count and two demo-project order tests; a testkit file that named core broke the closed-source-table guard. Eighteen reds surfaced only in the whole-suite gate. A piece that adds a module, settings keys or a testkit file puts `packages/tl-schema/tests`, `tests/settings`, `tests/tools` and the guard tests in its own gate paths.
  Evidence: fx2, fx5, fx7, fx8, fx10 reports. Status: active

- **L-P2-FIELD-2** · 2026-12-20 · tags: env, tooling
  Entry points come from installed metadata: after a pyproject edit (a new package, a new dependency line) run `uv sync --all-packages`, or tests in other worktrees see the old registry and fail with a missing module.
  Evidence: STATE TRAPS (S2a, `tl-mod-channel` in four consumer pyprojects). Status: active

- **L-P2-FIELD-3** · 2026-12-20 · tags: tests, ledger
  Demo clauses that run as separate processes share one ledger: replay rows outlive the process, so a provider message id must be unique per world (a fake that numbers `in-1` per process makes the second press look like a redelivery), and the day cap, live bindings and meter counts carry from clause to clause. Count every channel (SMS and chat) when a clause checks the meter.
  Evidence: fx6 report. Status: active

- **L-P2-FIELD-4** · 2026-12-20 · tags: process, env
  The whole-suite gate takes 2.5 h and more (about 4.6 h on a loaded box) and its ok-key hashes every product file, so any product fix reruns every part. Batch the final fixes from one review, and run the whole gate once on the last head. A ticket gate may queue behind it for over an hour: run the named paths directly with `-n 4` and say so in the report.
  Evidence: `docs/build-spec/ci-sharding-plan.md` (branch `p2/design-ci9`); fx5, fx8 reports. Status: active

- **L-P2-FIELD-5** · 2026-12-20 · tags: tests, process
  A reviewer checks the allow-list of a fence for name patterns: `*_world.py` or a whole package let a planted file through. List files one by one, add a no-stale-entry check, and prove with a planted file in the real tree that the fence fails.
  Evidence: fx5 report (deviations 2 and 6, mutation). Status: active

- **L-P2-FIELD-6** · 2026-12-20 · tags: tests, process
  A builder that fixes a guard test edits its allow-list only with a one-line reason, an existence check, and a test of what the entry lets through and refuses; the guard's own message names the remedy (move the helper into `tl_testkit`). An edit that widens a security fence is refused in auto mode: record an OPEN question instead of retrying.
  Evidence: fx5 report (item 3); Q14 (STATE). Status: active

- **L-P2-SITEFORMS-1** · 2026-12-21 · tags: gates, process
  Ticket gates named test dirs of the touched packages and missed `packages/tl-cli/tests` and `tests/tools`: 13 tests sat red on the integration branch for several merges (a permit-kind fixture without the pack provider; a demo roster tail pinned as `ORDER[-2:]`). When a ticket changes a shared roster, a fixture world or a command's inputs, grep the other test trees for it and gate them; run the whole suite at each checkpoint, not only at DONE.
  Evidence: BASEFIX report (docs/reports/P2-SITEFORMS/BASEFIX.md); T3 gate summary. Status: active

- **L-P2-KIT-1** · 2026-12-23 · tags: tests, time
  A test that takes "an hour ago" and also needs "today" fails in the first hour after midnight UTC: use `max(now - 1h, start of the day)`. A script that asks for "today" uses the site's day, not the UTC day: in the Toronto evening they differ.
  Evidence: `3f340a1b8`, `0840b98cb`. Status: active

- **L-P2-KIT-2** · 2026-12-23 · tags: gates
  A piece that touches a package others guard runs that package's rule tests, not only the tests of its page. K1 added an import the web may not have; it showed only in the whole suite.
  Evidence: `f2c15e121`. Status: active

- **L-P2-KIT-3** · 2026-12-23 · tags: security, design
  Three review rounds of compile rules for one hole each left another way in. Put the guard where the value is written, and let the compile rule be an allow list.
  Evidence: P2-KIT D20, S13 report. Status: active

- **L-P2-REQ1-1** · 2026-12-28 · tags: tests, process
  A new command must be decided in about ten lists in tests of other packages (API, agents, CLI classes, tools). Before the first gate, take the last command merged and `git grep` its name: every list that holds it needs the new one.
  Evidence: hosted runs 52290326488 and 52301622382 (`VoidIssue` missing in five lists). Status: active

- **L-P2-REQ1-2** · 2026-12-28 · tags: tests, security
  A demo that waives a hold proves only that the hold goes away. Drive the record on to the act the hold guards: no waived package could go Ready since P2-I5, and no test asked.
  Evidence: P2-REQ1 D27, `docs/reports/P2-REQ1/R2.md`. Status: active

- **L-P2-QUAL-1** · 2026-12-29 · tags: tests, schema
  A new edition of a package is tested published over the older one, on one ledger, with a record in work. Editions 1.1.0 and 1.2.0 passed every test alone and could not be published where 1.0.0 was. A seed package edition also moves the record counts in `tests/tools`.
  Evidence: DONE review F1, `test_issue_editions.py`. Status: active

- **L-P2-QUAL-2** · 2026-12-29 · tags: projections, tests
  A rebuild of one projector is safe only for a table no other projector writes. Compare every table before and after each `--only NAME`, then run a command on a record: the count of replayed events says nothing. `core_record` and `pset_values` are therefore rebuilt with all.
  Evidence: `docs/reports/P2-QUAL/SR2b.md`. Status: active

- **L-P2-QUAL-3** · 2026-12-29 · tags: security, tests
  Ask of every signature what happens when the signed work is done again. Order tests that only walk forward passed; the holes were a check recorded before the redo, and a step without a sign word. Name an unsigned step in each order test.
  Evidence: DONE review F2, F3; `test_issue_step_order.py`. Status: active

- **L-P2-QUAL-4** · 2026-12-29 · tags: docs, process
  Write the runbook by running each command on the demo project. It found three things no test had: a verb that hides a warning, a list that leaves issues out, a step with no command line verb.
  Evidence: `docs/runbooks/quality-issues.md`, DEFERRED. Status: active

- **L-P2-COMPLETIONS-O1** · 2026-12-30 · tags: security, tests, git
  `snapshot_report.html` (written at the root by every terminal picture test) lists the whole environment of the run, so a committed copy publishes account details. It is untracked and ignored now: never `git add -f` it. The scan of new commits alone missed it; also `git grep` the tip of the branch before a push. Supersedes the older "restore it" advice.
  Evidence: commit 306100ba9. Status: active

- **L-P2-COMPLETIONS-1** · 2026-12-30 · tags: security, tests
  A check of a cited document must ask what happened to it since it was cited, not only what it is now. A check sheet read as Submitted passed although it had been returned and sent again about another tag. Compare the ledger order of the citation with the later events of the document, and test "changed and good again" beside "ended".
  Evidence: wave review F4b and N1; `test_a_sheet_sent_again_after_the_record_is_not_confirmed`. Status: active

- **L-P2-REGISTER-1** · 2026-12-30 · tags: security, tests
  A limit on a pattern from a package needs a count of the work done, not an estimate from its text: two estimates were refuted, one by a pattern of 22 characters. Give the reviewer's fuzzer a place in the test file, compare with `re` on random patterns, and test that a long list of ordinary values still passes.
  Evidence: `tl_schema/patterns.py`, `test_patterns.py`, APPROVALS 2026-12-30 P2-REGISTER-WAVEFIX. Status: active

- **L-P2-REGISTER-2** · 2026-12-30 · tags: security, process
  A rule for new content must not run where stored content is loaded: a stricter check in `read_settings` took every setting from a package that was already adopted. Two pieces that are each right can open a hole together (late records and the crew's window): give the merged pair one review question of its own.
  Evidence: wavefix re-check F2; P2-RT2A S4 re-check, `test_who_was_in_the_crew_on_the_day_the_work_was_done_never_signs`. Status: active

- **L-P2-RT2A-1** · 2027-01-01 · tags: web, tests, demos
  A form that gains a required hidden field breaks every test and demo that posts it by hand, also in other modules, and a run of the piece's own tests does not show it. Before the merge, search `packages/*/tests`, `packages/tl-modules/*/tests` and `dev/demos` for the form's path (also as an f-string) and send what the page showed.
  Evidence: S11; demos P2-RT1 and P2-REGISTER; `test_the_web_evidence_list_holds_the_sheets_of_this_subsystem`, hosted run 53076466434. Status: active

- **L-P2-RT2A-2** · 2027-01-01 · tags: handlers, packages
  When a handler works out a version by itself, an internal caller that planned with a version of its own must hand that version over, and the handler refuses when they differ. Otherwise an adoption in the middle of a batch gives mixed versions.
  Evidence: S8b F1, `planned_package` of `create_traveler`. Status: active

- **L-P2-WEB-1** · 2027-01-01 · tags: tests, dates
  A default date in a shared test world has no near end: users that patch the clock never notice it, and those on the real clock go red on the day after it. Run `just clock-ahead 60` before a year or a phase turns.
  Evidence: `LAST_DAY` in `tl_testkit/permits/permit_world.py`; hosted run 53134476350 on 2027-01-01. Status: active

- **L-P2-WEB-2** · 2027-01-01 · tags: web, phone
  CSS and attribute tests pass on a layout that does not work. Look at a page at 390 px in the browser and tap it before a layout ticket is called done: the panel opened above the screen and the buttons stood below the whole list.
  Evidence: A-T05; the tap check in `test_no_horizontal_scroll_on_a_phone`. Status: active
- **L-P2-WEB-3** · 2027-01-01 · tags: web, security, review
  Two units that each passed review made a fault together: the permit list showed the action form in the panel, apart from its row, and on a
  slow line one permit's Suspend form stood under another's number. Evidence: P2-WEB closing review F1. Do: after the last merge, review
  the whole range once, drive lists with delayed answers in a browser, and let every form name the record it acts on.
- **L-P2-WEB-4** · 2027-01-01 · tags: web, review
  A slow-line test with two rows does not cover two buttons of one row: each htmx button has its own queue, so the later press can lose. Everything that fills one panel must share one queue (`hx-sync` on the panel), and only the form's own answer may release what was locked for it.
  Evidence: P2-WEB B closing review F1 and its second reads; `test_web_weeks_acts.py`. Status: active
- **L-P2-WEB-5** · 2027-01-01 · tags: web, tests
  A page can pass its own tests and break the import rules of the web package. Run `test_web_imports.py` on every page branch before its merge; name it in the ticket's gate.
  Evidence: B-T08 imported `tl_core.services.errors`; found only by the full hosted run. Status: active
- **L-P2-READY-1** · 2027-01-01 · tags: tests, confidentiality
  A leak test that looks for a phrase passes without testing anything once the phrase is reworded. Assert too that a reader who may see the text does see it.
  Evidence: S2, `test_confidentiality_walk.py` looked for "clearancegranted". Status: active
- **L-P2-READY-2** · 2027-01-02 · tags: tests, process
  A permit asked for "today" cannot be issued before the site's first shift (06:00), so a demo or test that runs at night fails. Ask from the day the running shift began: `now - 6 h`, as `p2_siteforms_world.shift_day` does.
  Evidence: `P2-WEB-A` clause 4 failed at 00:50 site time and passed the evening before; P2-READY T4. Status: active
- **L-P2-READY-3** · 2027-01-02 · tags: tests, adapters
  SQLite takes a null character in a text and Postgres refuses it, so a test that only asks for the answer passes on SQLite with or without the guard. Assert that the lookup is never asked, or run it on Postgres, and take the guard back once to see the test fail.
  Evidence: documents import preview (S3, hosted run 53231985024), `test_api_inbound.py`, `test_web_TW3.py`. Status: active
- **L-P2-READY-4** · 2027-01-02 · tags: ledger, confidentiality
  A rule that refuses a text where events are written also refuses texts a handler copies from another record. List the copies (titles into titles) and let the copy give way, above all where the act is a safety act.
  Evidence: increment review F2: an instrument with a record id in its title could not be failed. Status: active
- **L-P2-READY-5** · 2027-01-02 · tags: tests, kit
  Three traps that cost a run each: a new `ModuleSpec` field needs its entry in `tests/kit/data/scaffold_script.json`; a CLI test names its ledger in `TL_DB`, not `--db`; a short digit string searched in a text that holds times or ids matches by chance.
  Evidence: P2-READY S1, S3 and S6, found by hosted runs. Status: active
