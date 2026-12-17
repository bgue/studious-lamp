# P2-RT1-T3 — QR scan card for a traveler

Status: ready (r4 2026-12-17; S4 merged; D28 narrows it to the traveler card)
Tier: haiku
Kind: ticket
Review: full
Labels: qr, module
Depends on: S4 merged (the views and the walk harness). The page the card links to is T1's; the card test pins the path text only.
Branch: `p2/rt1-t3-qr-cards`
Worktree: `/home/user/wt/rt1-t3`

## Haiku-ability check (`01-tiers.md` section 6), r4
1 five files to read: yes. 2 interfaces in the repo (`ScanCardProvider`, the quality card as model, `traveler_detail`): yes. 3 contract harness plus a test file: yes. 4 about 130 lines of code and 200 of tests in three files: yes. 5 no Sonnet-table row (a read under the viewer; the access check is the qr module's): yes. 6 no schema, no dependency (an entry point line in a `pyproject.toml` is registration, not a dependency; `uv.lock` does not change), no interface change: yes. 7 yes.

## Goal
Scanning a label on a traveler shows a card: the banner says what to do next, the lines say where the work stands, and `open_path` links to the traveler page (T1). One `ScanCardProvider` for `route.Traveler`, entry point `throughline.scan_cards`. **No provider for `assign.Assignment`** (D28: a code on an assignment is three hops from the scope item, `_HOPS` is 2, so the code register would list a code whose target is hidden; with no provider `qr.issue` refuses the type, which is the safe state; DEFERRED row). A hidden, missing, voided or other-type id answers `None` (the qr module turns that into the one 404).

## The provider (model: `tl_mod_quality/scan_card.py`; copy its shape)
`class TravelerScanCard`: `record_type = TRAVELER` (`tl_mod_route.names`), `view_word = "route.view"`, `card(conn, record_id, viewer, now)`: inside `confidentiality.use_viewer(viewer)`: `is_hidden` first, then one `_LOOKUP` (scope, key by id, type, not voided), then `traveler_detail(conn, scope, key, viewer=viewer)`; `None` for anything missing. `provider()` returns it. Never writes, never raises for a bad id.

Banner (at most 40 characters) and tone, first match wins: state `Void` `VOID` neutral; `Closed` `CLOSED` neutral; `Complete` `COMPLETE` go; any step `held` `HELD` stop; a ready step (first in file order, as `next_ready_step`) `NEXT: <name>` cut to 40, go; any step `done` `WAITING FOR CONFIRM` caution; else `NO STEP READY` caution. (Step `state` is the effective state of S4's `StepRow`.)
Lines (label at most 24, value at most 80 characters; a missing value leaves the line out; at most 8, in this order): `Route` = `<route_id> v<route_version>`; `Item` = `subject_key`; `Steps` = `<steps_confirmed> of <steps_total> confirmed`; `Next step` = its name; `Instruction` = its `instruction` cut to 80; `Quantity` = `<quantity_planned> <unit>`; `Place` = `location_ref`; `Held` = `<step name>: <held_reason>` of the first held step.
`title` = `subject_title`, else `subject_key`, else the key (cut to 120); `key` = the traveler key; `valid_until=None`. `open_path` = `/web/p/<project>/travelers/<key>` when the scope starts with `project:`, else `None`. The card names no account (S4 rows carry none; keep it so) and no label text is touched (ADR-0030 decision 8: labels print no state; this card is the live view).

## Registration
`packages/tl-modules/route/pyproject.toml`: `[project.entry-points."throughline.scan_cards"]` and `route_traveler = "tl_mod_route.scan_card:provider"` (as `quality/pyproject.toml` lines 21 to 22). Editable metadata is read at install time: run `uv sync --all-packages` after the edit or the registry will not see it.

## Context (read these, nothing else)
`packages/tl-modules/quality/src/tl_mod_quality/scan_card.py`, `packages/tl-core/src/tl_core/qr/types.py` (`ScanCard`, bounds), `packages/tl-modules/route/src/tl_mod_route/views.py` (the `StepRow`, `TravelerRow` classes and `traveler_detail`), `packages/tl-modules/quality/tests/test_insp_scan_card.py` (the shape of the tests), `packages/tl-modules/assign/src/tl_mod_assign/testing.py` (`RtWorld`: `traveler`, `step`, `block`, `call`) and `walk_world.py` (`WalkWorld`, `READERS`, `MAY_READ_SECRET`; README "The walk harness").

## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/scan_card.py` (create), `packages/tl-modules/route/pyproject.toml` (the entry point only), `packages/tl-modules/route/tests/test_scan_card.py` (create; its conftest gives `world`; build the walk world as `test_rt1_walk.py` lines 60 to 90 do, in this file), `docs/reports/P2-RT1/T3.md`. Do not edit `tests/confidentiality/test_rt1_walk.py` (D29).

## Tests to add (`test_scan_card.py`)
The qr contract harness (`check_scan_card_contract` with a visible and a hidden traveler of the `WalkWorld`, privileged viewer `READERS["controller"]`); each banner and tone of the table (set `cur_core_record.status` to `Complete`, `Closed` or `Void` with one UPDATE for those three; a held step by the `HoldStep` command; `NO STEP READY` by a blocking constraint `world.block`); the lines and their bounds; `open_path` and the company-scope case; `None` for an assignment id, a file id, a made-up id and a voided traveler; the five readers of the walk: `user` and `agent` get `None` for the restricted traveler and exactly what they get for `MISSING_ID` (use `assert_hidden_equals_missing`), `controller`, `admin`, `system` get its card; no card text holds `SECRET_WORD` for a reader outside `MAY_READ_SECRET`; `load_scan_cards()` (the real entry points) holds `route.Traveler` and no `assign.Assignment`.

## Pins (name them in the report)
Entry-point count: no test pins the number of providers (`MAX_PROVIDERS` is 32, three plus this one are installed); `packages/tl-core/tests/test_qr_contract.py` and `packages/tl-modules/qr/tests` are in the gate to prove the registry still loads. No other pin is expected to move.

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-modules/route/tests/test_scan_card.py packages/tl-core/tests/test_qr_contract.py packages/tl-modules/qr/tests packages/tl-modules/quality/tests/test_insp_scan_card.py packages/tl-modules/awp/tests/test_scan_card.py tests/confidentiality/test_qr_rows.py tests/confidentiality/test_rt1_walk.py packages/tl-api/tests/test_api_qr.py packages/tl-web/tests/test_scan_page.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T3: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T3.md` (deviations first, at most 60 lines).

## Gates and approvals
No route, no word, no schema. The entry point is the only registration.

## Escalation triggers
Stop and report *Blocked* if: a pasted rule and the tree disagree; the registry raises `ScanCardLoadError` after `uv sync`; the contract harness names a rule the table cannot meet; a file outside Allowed paths must change; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D28 (r4): traveler card only; the assignment card waits for a core decision on the hop depth (DEFERRED row).
