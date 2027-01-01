# S1: general reads give the shown state (lapsed permit reads Lapsed)

kind: piece | tier: builder | review: full | Branch `p2/ready-s1` | Worktree `/home/user/wt/ready-s1` | from `p2/register`
after `S2` and `S3` are merged. Gate G1: approved.

## Read
`tl_core/modules.py` (`ModuleSpec`, `detail_sections`, `_no_words`, `load_modules`, `ModuleHookError`),
`tl_mod_permits/{rules.py,module.py,views.py}`, the functions in the table below, ADR-0016.

## G1, typed exactly into `tl_core/modules.py`, class `ModuleSpec`, after `detail_sections`
        #: Per record type, "<dotted.module>:<Name>" in the module's own tl_mod_<name> package:
        #: (conn, record_ids, now) -> {id: shown state}, only for records, not voided, whose stored
        #: state is out of date at `now` (a permit: Active to Lapsed). A record with no stored state
        #: is left out. Called after the viewer's filter, at most 500 ids a call, never for a page
        #: without such a type. `now` is read once per read. A ref that does not resolve, or an
        #: error of the hook, is an error of the read, never the stored state.
        shown_states: Mapping[str, str] = field(default_factory=_no_words)
Nothing else changes in `modules.py` (no `__post_init__` check, no resolver there).

## Core `tl_core/shown_state.py` (new)
`shown_states(conn, records: Iterable[tuple[str, str]], now: datetime) -> dict[str, str]` for `(id, type)` pairs:
for each spec of `load_modules()` with `shown_states`, group the ids of its types; no ids: nothing is imported and no
statement runs. Call the hook in chunks of 500. A type not in `spec.record_types`, a ref outside `tl_mod_<spec.name>`,
an import failure or a non-callable raises `ModuleHookError` with a fixed text; a hook's own error is not caught.
`apply(conn, rows, now, *, type_of, id_of, set)` or an equally small helper, so each read is one call. The module does
`from tl_core.util import utcnow`; every default `now` is that name, read **before** the rows are selected (tests patch it).

## Permits: `tl_mod_permits/shown_state.py`, `shown_states={PERMIT: "tl_mod_permits.shown_state:shown_states"}`
One `SELECT p.id, p.valid_until FROM cur_permits_permit p JOIN cur_core_record r ON r.id = p.id WHERE p.id IN :ids
AND r.voided = :no AND r.status = 'Active'` (expanding bind), then `rules.effective_state("Active", until, now) ==
"Lapsed"` gives `{id: "Lapsed"}`. No end is Lapsed; the end instant is Lapsed. Same rule as the permit log.

## Every general read to change (ids passed are only those already past the viewer's filter)
| File, function | Field |
|---|---|
| `tl_api/routes/records.py` `get_record`, `lookup_record`, `list_records` | `status` |
| `tl_mcp/tools.py` `get_record_impl`, `search_records_impl` | `status` |
| `tl_mcp/resources.py` `record_resource` (one `now` for record and links) | `status`, `other_status` |
| `tl_core/services/link_queries.py` `links_of` (takes `now: datetime \| None = None`) | `other_status` |
| `tl_core/services/link_queries.py` `search_linkable` (link picker, palette) | `status` |
| `tl_core/services/link_trace.py` `trace` (one call over all nodes) | `status` |
| `tl_core/numbering/detect.py` `resolve_chips` (key detection; one call over all chips) | `status` |
| `tl_core/services/workflow.py` `workflow_status` | `state_label`; `state`, `options` stay stored |
| `tl_core/webhooks/dispatch.py` `render_body` (full mode `record`) | `status` |
Do **not** change `queries.get_record*`, `list_records` or `run_query`: handlers read them. Filters, counts, sorting,
`ETag`, events, rules, enrichers and the lake keep the stored state. No response field, schema or route is added.
Terminal and CLI callers of `queries` are `T1`. If `grep` finds another API or MCP answer that returns a record
envelope, add it and say so.

## `docs/adr/0102-shown-state-in-general-reads.md` (write it; Status: proposed; house ADR layout)
Context: a permit's stored state stays Active after its time ran out; general reads said Active. Decision: the module
spec hook above; the shown state goes in `status`, `other_status`, `state_label`; no second field (a program that
ignores one would read Active); computed at read, never stored. Consequences: `status:Active` still finds a lapsed
permit and prints it Lapsed; one statement per page that holds a hooked type; module views that print another
record's status and text-channel replies are not covered. Alternatives: a second field; a job that stores Lapsed
(late by its schedule, and changes the workflow).

## Tests (named per touched file)
| Touched | Test |
|---|---|
| `shown_state.py`, `modules.py` | `packages/tl-core/tests/test_shown_state.py` (create): no hooked type runs no statement (a conn that raises on use); 1001 ids are 3 calls; bad ref and hook error raise |
| permits hook, `module.py` | `packages/tl-modules/permits/tests/test_shown_state.py` (create): future, past, no end, end == now, Suspended, voided; `test_module_spec.py` |
| `records.py` | `packages/tl-api/tests/test_api_permits.py`: by id, lookup, list, `status:Active` all Lapsed |
| `links_of`, `search_linkable`, `trace`, `detect`, `workflow`, `links` routes | same file: one test per read, route level |
| MCP | `packages/tl-mcp/tests/test_permit_tools.py`: get, search, links, trace, resource |
| `dispatch.py` | the existing full-mode webhook test file: a lapsed permit's body |
Each read also: a permit hidden from the reader never reaches the hook (spy); a page with no permit calls it 0 times.
Lapse by the world's `valid_until` with `utcnow` patched; the wall clock is not trusted.

## Allowed paths
`tl_core/{modules.py,shown_state.py}` and the files of the table, `tl_mod_permits/{shown_state.py,module.py}`, the
tests above, pins that break only by this (list them), `docs/adr/0102-*.md`, `docs/reports/P2-READY/S1.md`.

## Gate
`just check`; `just gate packages/tl-modules/permits/tests` plus the test files above and
`tests/services/test_link_queries.py tests/services/test_link_trace.py tests/services/test_workflow.py tests/services/test_module_hooks.py`; `just gate-pg
packages/tl-modules/permits/tests`. A protected test or list that needs an edit: stop and return the exact lines.
