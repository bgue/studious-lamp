# P2-MOD2-T11b — the demo script `P2-MOD2.sh`: server, people, settings, clauses 4 to 7 and the glue for the drivers

Status: ready after T11a merges (r7)
Tier: haiku
kind: ticket
review: full
Labels: dev, demo, bash
Depends on: T11a (merged). T11c and T11d (the drivers) are disjoint and may merge before or after this ticket.
Branch: `p2/mod2-t11b-demo-script`
Approver: none

## Goal
`just demo P2-MOD2` exists: a bash script, modelled on `dev/demos/P2-VP2.sh`, that for each backend builds the P200 ledger with the `models` section (T11a), starts a real server, signs people in, sets the viewer and the public address, runs the curl clauses 4 to 7 itself, and runs clauses 1, 2, 3, 8, 9 and 10 by calling the two Python drivers (T11c, T11d) whose interface is fixed below. Each clause ends in `PASS clause N: ...` only after its check passed; any miss prints `DEMO FAILED: ...` and exits 1.

## Brief references (pasted, abridged)
Plan "Demo" clauses (docs/tickets/P2-MOD2/README.md): 1 xref writes (driver `xref`); 2 locations with `TL_LOCATOR=fake` for the five readers (driver `fake`); 3 locations with `TL_LOCATOR=xref` over the T11a values (driver `places`); **4 Open**: `POST /web/p/P200/viewer/open` for the stored model answers a packet that validates against the kit schema (signed sources, `ttl_seconds`, `capabilities: ["navigate"]`); for an external model the locator is handed over unchanged and the notice text shows; a hidden, missing, unknown and malformed fragment give ONE refusal (404, same body and headers); **5 Bytes**: the signed URL serves the file with GET, HEAD, one byte range (206, `Content-Range`) and the CORS headers of ADR-0033 decision 4; a bad token and a truncated token answer one 404 body; a token of a disabled account answers the same 404; no cookie is read or set (no `Set-Cookie`). Expired and reclassified tokens are proved by tests S3 and S4 and are not slept or scripted here (say so in the report); **6 Off-test (c)**: with the pane off for the person (personal off, then a company lock) `viewer/open` gives the refusal, byte-equal to the hidden case; **7 Panel and off-test (d)**: the record page's Locations tab (`/web/p/P200/records/<id>?tab=locations`) shows the hit rows, the `View in model` button (`data-open-fragment`) and, for an external model, the notice; with the pane off for the person the rows stay and the button is absent. 8 TUI (driver `tui`), 9 restricted model (driver `restricted` plus the web and open checks of this script: the controller's tab lists the restricted model's hit and `viewer/open` of it answers a packet; the user's tab omits the hit and the same open is the one refusal), 10 agent (driver `agent`).
Texts: tab empty line `This record is not placed in any model or drawing.`; the open refusal body is `REFUSAL_TEXT` of `tl_mod_models.resolve` (read it from a refused answer, do not retype it).
Facts: seeded people (password `p200-demo-pass`): `mokafor` admin, `ipetrov` document controller, `lhartmann` user, `gwhitfield` read-only client (`viewer` on every module). The ledger is built by `uv run python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT" --sections core,engineering,documents,models`; clients then need `TL_SCHEMA_DIR=dev/data/demo-project-schema`. `api.public_base_url` is platform-only: write the https value `https://tl.demo.example` into a scratch copy of `schema/settings/platform.yaml` exactly like the awk block of `P2-VP2.sh`, and export `TL_SETTINGS_PLATFORM_FILE` to the server and the drivers. The packet's source URLs are `https://tl.demo.example/viewer-bytes/<token>`; curl fetches them with that prefix replaced by `$TL_DEMO_URL` (decision D22: plain http cannot be signed).

## Interface fixed with the drivers (the script calls; T11c and T11d implement)
Environment the script exports: `TL_DB`, `TL_API_URL` (= the server), `TL_SCHEMA_DIR`, `TL_OBJECT_ROOT`, `TL_SETTINGS_PLATFORM_FILE`, `TL_LOCATOR` (the server's), `P2_MOD2_WORKDIR`, `P2_MOD2_PASSWORD=p200-demo-pass`.
```
uv run python dev/demos/p2_mod2_demo.py xref|fake|places|agent     # clauses 1, 2, 3, 10
uv run python dev/demos/p2_mod2_tui.py tui|restricted              # clauses 8, 9 (API, MCP and TUI side)
```
Each mode prints its checks, then a last line `RESULT <one line>`, and exits 0; a miss exits non-zero with the reason on stderr. The script shows the output and passes `RESULT` to `clause N "..."`. `fake` needs the server started with `TL_LOCATOR=fake`; the other modes need `xref`. A driver that does not exist yet fails its clause: the script must support `CLAUSES="4 5 6 7"` (space list; default all) so this ticket is accepted without the drivers.

## Build (`dev/demos/P2-MOD2.sh`, new; `dev/demos/p2_mod2_packet.py`, new, at most 60 lines)
1. Header comment with the ten clauses, backends (`TL_DEMO_BACKENDS`, default `sqlite postgres`, throw-away pg database as in `P2-VP2.sh`), `CLAUSES`, nothing left behind. Copy the helper block of `P2-VP2.sh` (stop_group, quiet, tl, step, fail, clause, as, refuse, fetch, expect_code, has, lacks, csrf_of, head_minus_date, sign_in, free_port, start_server) and drop what is not used.
2. `run_backend`: new ledger (sqlite file or pg), the generator command above (print its section lines), log in the four people and a new agent account `triage` (`tl admin user add triage --kind agent`); `tl admin roles grant` the `models` module role `user` on P200 to `ipetrov`, `lhartmann` and `triage` (as `mokafor`; `gwhitfield` holds `viewer` on `*`); register the external model at setup as `ipetrov` (`tl model register "Vendor model" --locator https://files.example.com/vendor.ifc --project P200`; the TUI driver finds it by title); if the word `models.view` is refused for someone, report it under Blocked, do not widen grants.
3. Two server runs: first `TL_LOCATOR=fake` (clause 2 only), then `TL_LOCATOR=xref` with `TL_WEB=on`, the viewer origin (`tl config set viewer.origin http://localhost:<port2> --company --reason demo --accept-risk` as `mokafor`, then `viewer.pane.allowed true --company`, then `viewer.pane.enabled true --project P200`; origin takes effect at restart) for clauses 1 and 3 to 10. The pane flags are set before the second start.
4. Clauses 4 to 7 with curl and cookie jars as `lhartmann`, `ipetrov` (and `gwhitfield` where a no-word answer is useful), CSRF as in `P2-VP2.sh`. The stored model's fragment is read from the `data-fragment` attribute of the tab's button (so clause 7 supplies clause 4); the external model is `Vendor model` (registered at setup, step 2; its id read from `tl model list`), and its fragment is `tlf:1/m/<id>@~`. A missing fragment is a well-formed id that exists nowhere; unknown is the id of a record that is not a model; malformed is `x`.
5. `p2_mod2_packet.py FILE`: checks the open packet against the `body_open` shape of `docs/reference/viewer-contract/bridge-messages.schema.json` (the way `p2_vp2_demo.py kit` validates samples), that each signed source starts with `https://tl.demo.example/viewer-bytes/`, `ttl_seconds` is 60 to 900 and `capabilities` is `["navigate"]`; prints one line, exits non-zero with the reason.
6. Clause 6 and 7's off state: personal off through `POST /web/me/preferences viewer_pane=off`, then the company lock `tl config lock ui.web.viewer_pane` as in `P2-VP2.sh` clause 5; restore both before the next clause.
7. Calls to the drivers in clause order, gated by `CLAUSES`. Final line `P2-MOD2 demo: all clauses passed on <backends>`.

## Context (read these, nothing else)
- `dev/demos/P2-VP2.sh`, `dev/demos/p2_vp2_demo.py` (lines 50 to 140), `docs/adr/0033-viewer-host-and-fragment-contract.md` (decision 4, lines 114 to 130: header list and the 404 rule), `docs/runbooks/viewer-locations.md`, `packages/tl-web/src/tl_web/templates/record/locations.html`, `packages/tl-web/src/tl_web/viewer_open.py` (lines 150 to 230: form field `fragment`, `X-CSRF-Token`, `Origin`)
may explore: none (the ADR file name: `ls docs/adr | grep 0033`)

## Allowed paths
- `dev/demos/P2-MOD2.sh` (create, executable), `dev/demos/p2_mod2_packet.py` (create)
- `docs/reports/P2-MOD2/T11b.md` (create)
Not allowed: any package, the seeds, the drivers, the shipped `platform.yaml`, any test.

## Acceptance
```
just check
bash -n dev/demos/P2-MOD2.sh
CLAUSES="4 5 6 7" TL_DEMO_BACKENDS=sqlite just demo P2-MOD2
CLAUSES="4 5 6 7" TL_DEMO_BACKENDS=postgres just demo P2-MOD2
```
Expected: four `PASS clause N` lines per run, exit 0. Run each once; paste the PASS lines. The postgres run needs `just dev up`; an unreachable server is a failure, not a skip.

## Tests to add
None (a demo is its own check). Report: the PASS lines, the run time of each backend, and how long the generator step took.

## Escalation triggers
- Stop (Blocked) if a command or flag named here does not exist or differs, if `models.view` cannot be given with a module role, if the pane cannot be turned on for P200 with the settings named, or if a curl answer differs between the sqlite and postgres runs.
- Over about 400 lines for the script: stop and say where it splits.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
