# P2-MOD2-T11c — demo driver `p2_mod2_demo.py`: xref writes, fake and xref locations, the agent (clauses 1, 2, 3, 10)

Status: ready after T11a merges (r7); can run in the same workflow as T11b and T11d
Tier: haiku
kind: ticket
review: full
Labels: dev, demo, python
Depends on: T11a (merged). The script (T11b) calls it; its acceptance is the script run once both are merged.
Branch: `p2/mod2-t11c-demo-driver-places`
Approver: none

## Goal
One Python helper with four modes, called by `dev/demos/P2-MOD2.sh`, that checks demo clauses 1, 2, 3 and 10 as the people of P200 over the real API (`ApiClient`) and, for the agent, through the MCP server in process (the pattern of `dev/demos/p2_punch_demo.py`). Each mode prints its checks, then `RESULT <one line>`, and exits 0; a miss exits non-zero with the reason on stderr (the `check`/`miss` helpers of the punch driver).

## Brief references (pasted, abridged)
Environment: `TL_DB`, `TL_API_URL`, `TL_SCHEMA_DIR`, `TL_OBJECT_ROOT`, `TL_SETTINGS_PLATFORM_FILE`, `TL_LOCATOR` (the server's), `P2_MOD2_WORKDIR`, `P2_MOD2_PASSWORD` (`p200-demo-pass`). People (all password `P2_MOD2_PASSWORD`): `mokafor` admin, `ipetrov` document controller, `lhartmann` user, `gwhitfield` read-only; the agent account `triage` (MCP in process; no password). `ipetrov`, `lhartmann` and `triage` hold the `models` module role `user` on P200; `gwhitfield` holds `viewer` on every module. Project P200, scope `project:P200`.
Seeded records (T11a; copy these constants, do not import the seed): documents `P200-300-MDL-0001` (public) and `P200-300-MDL-0002` (restricted); Models records titled `MDL-0001 Tank farm unit model` and `MDL-0002 Crude transfer model`; punch items by title: `MDL demo: valve on the unit model` (xref to MDL-0001, label `Valve V-1027 on the unit model`), `MDL demo: line on the crude transfer model` (xref to MDL-0002, label `Line L-301 on the crude transfer model`), `MDL demo: no place recorded` (no xref). Look records up by title or key in `cur_core_record` (SQL through `tl_adapters.backend.open_backend` as the punch driver does). Anchor records: tags `200-V-1027`, `300-T-101`; documents `P200-200-PID-4701` (restricted), `P200-200-PID-4702`.
- `GET /records/{id}/locations` -> `LocationsBody(hits, next_cursor, index_as_of, offered)`; `ApiClient(url, token).locations(record_id, kinds=None, limit=20, cursor=None)`; a hidden or missing record raises `ApiError` 404 `no record '<id>'`; a reader without `models.view` gets 403. A hit: `kind, fragment, label, confidence, matched_on, notice, open{kind: pane|pdf|none, url}`. A page with no visible hit has `next_cursor` None, equal for hidden-only and no-hit.
- `TL_LOCATOR=fake` data for the tag `200-V-1027`: drawing hits on `P200-200-PID-4702` (rev B current, rev A) and on the restricted `P200-200-PID-4701` (label `P&ID 4701 sheet 2 rev A: V-1027`). Models records have no key, so the fake's model hits do not resolve on this ledger (decision D38).
- Writes as a person: `ApiClient.set_pset_values(SetPsetValues(stream_id=..., expected_version=..., pset="xref", layer="standard", values={...}))`; other commands `client._command("RaisePunchItem", cmd)` (pyright ignore the private call). The xref guard refuses with `UnsupportedFieldError` (422 `unsupported_field`): a hidden document and an unknown id give ONE text.
- MCP in process: `mcp_server`, `mcp_call`, `mcp_read`, `mcp_error` of `p2_punch_demo.py` (lines 98 to 140), tools `get_locations(project, record_key, kinds?, limit?, cursor?)`, `list_models(project, ...)`, `get_model(project, model_id)`; refusal texts: `models.view needs the read access word for models on project:P200` is the word text; `no record with that key` (unknown and hidden key alike); `no such model`.

## Modes
1. `xref` (clause 1), as `lhartmann` with `ApiClient`: raise a new punch item (`subject="xref write demo"`, `category="B"`) and write `xref` `{kind: model, document_id: <MDL-0001 id>, location_text: "..."}`; raise one labour requisition (`RaiseRequisition(requisition=LaborBody(kind="labor", craft="Pipefitter", headcount=2, start_date="2026-11-09", end_date="2026-11-13"))`; if its fields differ, read `commands.py` of the requisitions module and fit them) and write `xref` `{kind: drawing, document_id: <id of P200-200-PID-4702>, page: 1}`. Read the promoted columns `pset__xref__kind`, `pset__xref__document_id`, `pset__xref__page` from `cur_core_record` and check them on the ledger in use (sqlite or postgres, whichever `TL_DB` is). Refusals, each leaves the record's version unchanged: a value pointing at the restricted `MDL-0002` model, and the same with an id that exists nowhere, give the SAME text; a `kind: model` value with a `page` is refused. The text of each refusal is printed.
2. `fake` (clause 2; the server runs `TL_LOCATOR=fake`): `locations` of the tag `200-V-1027` as `ipetrov`, `lhartmann`, `gwhitfield` and `mokafor` (a reader that gets 403 is printed with its status and is not a miss; `ipetrov` and `lhartmann` must not). `offered` is true; `lhartmann` and `gwhitfield` see the rev B and rev A hits and not the `4701` label anywhere in the body; `ipetrov` sees all three; every reader's hit list is a subset of `ipetrov`'s; no `total` or `count` field. The restricted document's record id as the record asked about: `lhartmann` gets the same status and text as for a well-formed id that exists nowhere (compare after replacing the id).
3. `places` (clause 3; server `TL_LOCATOR=xref`): as `lhartmann` and `gwhitfield`: the public punch item has one `model` hit with label `Valve V-1027 on the unit model`, `matched_on` `xref`, `open.kind` `pane`, a canonical fragment that `tl_core.locators.fragment.parse_fragment` accepts and that names the model id; the restricted-model item and the no-xref item both answer `hits == []`, `next_cursor is None`, and the two bodies are EQUAL as objects. As `ipetrov`: the restricted-model item has one hit with label `Line L-301 on the crude transfer model` and `open.kind` `pane`. Print the three answers' hit counts.
4. `agent` (clause 10; MCP in process as `triage`, viewer = the agent's own): `get_locations` for the public punch item gives the same labels, fragments and `open` kinds as the API gives `lhartmann`; for the restricted-model item it gives the same text as for a key that exists nowhere; `list_models` and `get_model` of `MDL-0002` equal what `lhartmann` gets (the model is absent / `no such model`) and `MDL-0001` equal what `lhartmann` gets; `POST $TL_API_URL/web/p/P200/viewer/open` with `fragment` and no session cookie is refused and the body holds no `sources`; the row count of `events` is the same before and after all the agent's calls (it files nothing). `triage` has no `lhartmann`-style password: build its MCP server with the actor of the account (`user:`-less name as the account service gives it: read `cur_account` for the actor string).

## Context (read these, nothing else)
- `dev/demos/p2_punch_demo.py` (lines 1 to 160 and 211 to 262: World, helpers, MCP, API error), `packages/tl-api/src/tl_api/client/records.py` (lines 100 to 140), `packages/tl-api/src/tl_api/routes/locations.py` (the three bodies), `packages/tl-modules/models/src/tl_mod_models/tools.py` (tool signatures), `packages/tl-modules/requisitions/src/tl_mod_requisitions/commands.py` (lines 91 to 180), `docs/tickets/P2-MOD2/T11a-demo-seeds.md`
may explore: none

## Allowed paths
- `dev/demos/p2_mod2_demo.py` (create)
- `docs/reports/P2-MOD2/T11c.md` (create)
Not allowed: the script, the seeds, any package or test.

## Acceptance
```
just check
uv run python dev/demos/p2_mod2_demo.py            # prints usage, exit 2
CLAUSES="1 2 3 10" TL_DEMO_BACKENDS=sqlite just demo P2-MOD2      # needs T11b merged
CLAUSES="1 2 3 10" TL_DEMO_BACKENDS=postgres just demo P2-MOD2
```
Expected: `just check` clean; if T11b is not merged yet, say so in the report and run the four modes by hand against `tl serve` on a ledger built with `just demo-project <db> --sections core,engineering,documents,models` (report the exact commands); otherwise four `PASS clause N` lines per backend. Run each once.

## Tests to add
None (the demo is its own check). Report: each mode's RESULT line; every refusal text printed by `xref`.

## Escalation triggers
- Stop (Blocked) if a reader the ticket says holds `models.view` gets 403, if the restricted model's hit appears for `lhartmann`, if the two refusals of `xref` differ, or if a mode needs a package change. A requisition that cannot be raised in about 15 lines: use a second punch item, say so in the report and put the question under Blocked for the supervisor.
- Over about 400 lines: stop and say where it splits.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
