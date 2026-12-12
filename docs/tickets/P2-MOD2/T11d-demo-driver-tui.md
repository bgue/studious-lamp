# P2-MOD2-T11d — demo driver `p2_mod2_tui.py`: the TUI Locations section and the restricted model (clauses 8 and 9)

Status: ready after T11a merges (r7); can run in the same workflow as T11b and T11c
Tier: haiku
kind: ticket
review: full
Labels: dev, demo, python, tui
Depends on: T11a (merged), T08 (merged). The script (T11b) calls it.
Branch: `p2/mod2-t11d-demo-driver-tui`
Approver: none

## Goal
A second Python helper with two modes for `dev/demos/P2-MOD2.sh`: `tui` (clause 8: the record screen lists the same places as text, an external one with the notice, and prints the browser address built from `api.public_base_url`) and `restricted` (clause 9, the API, MCP and TUI side: the restricted model is absent for a user and present for a controller). Each mode prints its checks, then `RESULT <one line>`, exits 0; a miss exits non-zero with the reason on stderr.

## Brief references (pasted, abridged)
Environment, people, seeded constants and records: the same as T11c (`docs/tickets/P2-MOD2/T11c-demo-driver-places.md`, "Brief references"; copy the constants, do not import the seed). The script also registers, at setup, an external model titled `Vendor model` (storage external, address `https://files.example.com/vendor.ifc`) as `ipetrov`; find it by title in `cur_models_model`.
TUI (T08, merged): the record screen is `RecordView`; the Details tab shows a section headed `Locations (n)` (n = visible hits; no hit, a hidden or missing record, or no locator offered: NO section), rows `Kind  Name  Matched on  Confidence`, one line `<label>: external, access not enforced by the platform` per external model hit (the notice), and for a `pdf` hit a line `Open <label>: <address>` where `<address>` is `api.public_base_url` + `/web/p/P200/files/<file>/view?page=<n>` (only `https`, or `http` on localhost, and the path must start `/web/p/`); `pane` and `none` hits get no address. A locator that is down gives one try-again line. Text: `locations_text.py` (`rows_for`, `location_rows`, `place_rows`, `browser_address`); tests `packages/tl-tui/tests/test_record_locations.py` show how the screen is driven and read at 120 x 40 and 80 x 24.
The TUI reads the locator from the process: set `os.environ["TL_LOCATOR"]` inside the driver before each scenario (`fake` for the tag, `xref` for punch items); `TL_SETTINGS_PLATFORM_FILE` gives `api.public_base_url = https://tl.demo.example`. The screen runs over `EmbeddedClient(backend, actor=...)` and `TlApp` as `tui_log_text` of `p2_punch_demo.py` does (pilot, `_settle`, `screen_text`).
MCP and API reads: `mcp_read`, `mcp_error` of the punch driver; `ApiClient`.

## Modes
1. `tui` (clause 8), as `lhartmann` unless stated: (a) tag `200-V-1027` under `TL_LOCATOR=fake`: section `Locations (2)`, both visible drawing labels, NOT the label `P&ID 4701 sheet 2 rev A: V-1027`, and an `Open ...: https://tl.demo.example/web/p/P200/files/` line (when the hit is a `pdf` hit; if the demo ledger's drawing hits are `none` because no PDF is attached, print that and use the first hit that is a `pdf` one; fail only if no drawing hit on the ledger has an address); as `ipetrov` the same screen says `Locations (3)` and the `4701` label; (b) under `TL_LOCATOR=xref`: the public punch item shows `Locations (1)` and the label `Valve V-1027 on the unit model`, no `Open` line; (c) the notice: raise a punch item as `lhartmann` (in process: handler under `cf.use_viewer`, the pattern of the seed), write `xref` `{kind: model, document_id: <Vendor model id>}` on it, and the section shows the exact text `external, access not enforced by the platform` (read `EXTERNAL_NOTICE` from the module that owns it instead of retyping if it is importable from `tl_mod_models.notice`); (d) the no-xref punch item shows NO `Locations` section.
2. `restricted` (clause 9), model `MDL-0002` and its punch item: (a) API: `locations` of the restricted-model punch item: `ipetrov` one hit, `lhartmann` and `gwhitfield` none (bodies equal to the no-xref item's); (b) MCP in process: `list_models` and `get_model` as `ipetrov` name `MDL-0002`, as `lhartmann` do not, and `get_model` as `lhartmann` for its id gives the same text as for an id that exists nowhere; (c) TUI at 120 x 40: as `ipetrov` the screen of the restricted-model punch item shows `Locations (1)` and `Line L-301 on the crude transfer model`; as `lhartmann` it shows no `Locations` section and not the label. Print what each reader got. (The web tab and `viewer/open` side of clause 9 is the script's.)

## Context (read these, nothing else)
- `dev/demos/p2_punch_demo.py` (lines 1 to 215: imports, World, MCP, `_settle`, `screen_text`, `tui_log_text`), `packages/tl-tui/tests/test_record_locations.py`, `packages/tl-tui/src/tl_tui/locations_text.py`, `packages/tl-modules/models/src/tl_mod_models/notice.py`, `docs/reports/P2-MOD2/T08.md`, `docs/tickets/P2-MOD2/T11c-demo-driver-places.md`
may explore: `packages/tl-tui/src/tl_tui/widgets/record_view.py` (only to find how a record screen is opened for a record key)

## Allowed paths
- `dev/demos/p2_mod2_tui.py` (create)
- `docs/reports/P2-MOD2/T11d.md` (create)
Not allowed: the script, the seeds, the other driver, any package or test.

## Acceptance
```
just check
uv run python dev/demos/p2_mod2_tui.py            # prints usage, exit 2
CLAUSES="8 9" TL_DEMO_BACKENDS=sqlite just demo P2-MOD2      # needs T11b merged
CLAUSES="8 9" TL_DEMO_BACKENDS=postgres just demo P2-MOD2
```
Expected: as in T11c: if T11b is not merged, build a ledger with `just demo-project <db> --sections core,engineering,documents,models`, register the external model yourself, run both modes by hand and report the commands; otherwise two `PASS clause N` lines per backend. Run each once.

## Tests to add
None. Report: each mode's RESULT line and the screen text of check (a) at 120 x 40 (trimmed to the section, at most 12 lines).

## Escalation triggers
- Stop (Blocked) if opening the record screen for a key in the pilot needs more than about 30 lines of navigation, if a hidden label reaches a screen of a reader who may not read it (a finding, not a driver edit), or if a mode needs a package change.
- Over about 400 lines: stop and say where it splits.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
