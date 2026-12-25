# T05 roll-up and ITP on the item's page, every door; the `reconfig_due` flag   kind: piece   review: full (SR1)   base: p2/register
Branch `p2/register-t05-sections`, worktree `/home/user/wt/register-t05`. Runs beside T03 and QUAL U0b (no shared file but generated `openapi.json`).
Tier: 01-tiers section 6 fails items 2, 6 (a new core interface) and it reads module records: builder.

## What is already there (do not build it again)
- `reconfig_due`: a column and detail line of the register (`schema/modules/techreg/kit.yaml`, `columns`, `detail.Item`) and the list `reconfiguration` (`lists`), so CLI, terminal, API and web show it. Pin it, add nothing.
- QR card (T10): banner `CHANGED - check before work` (`scan_card.py` `_banner`), `open_path` to `/web/p/{project}/records/{id}`. That page draws `kit_ui.page` of the register read (`tl_web/pages/record.py` `_declared`). No card change.
- The kit gives no computed section: `children` are tables only (`tl_core/kit/reads.py` `_children`).
- `views.rollup`, `views.itp` (`tl_mod_techreg/views.py`) filter by the **current** viewer (`_read`, `live_step_states`), not by a parameter.

## Design: one seam, the register record read
Every door already reads `reads.read_register`: API `routes/registers.py:270`, CLI `kit_group.py:264`, terminal (embedded and remote) and web through those. So no route, client method, mirror row or web file.
1. `tl_core/kit/reads.py`: `KitSection(name, heading, note, columns: tuple[str,...], rows: tuple[tuple[str,...],...])`; `KitDetail.sections: tuple[KitSection, ...] = ()`. `read_register` fills it after the children, **inside `confidentiality.use_viewer(viewer)`**.
2. `tl_core/modules.py`: `ModuleSpec.detail_sections: Mapping[str, str]` (record type to `"tl_mod_<name>.<mod>:<fn>"`), ref checked and resolved at call time as `pset_guards` is. Signature `(conn, scope, row) -> Sequence[KitSection]`.
   A hook that does not resolve: the fixed warning, no section.
3. `tl_mod_techreg/sections.py` (new), registered in `module.py` through `module_spec(..., detail_sections=...)`:
   - `rollup`: only when it has rows. Heading `Progress under this item (steps of the route in force)`; note `A step a traveler does not have is left out of its total.`; columns `Type, Items, With a traveler, Step, Confirmed`; one row per type and step; type by its pack label
     (`rules.package_of_item`); Confirmed `12 of 48`. `RecordNotFoundError`: no section.
   - `itp`: heading `Inspection and test plan (route in force)`; columns `Step, Point, Party, Checklist`. No route, no inspection step, or unknown type (`RecordNotFoundError`): no section. The `nde` step has no inspection and is not listed (Q21).
4. `tl_tui/kit_ui.py` `page`: one `Section(heading, (note, *TableRow...))` per entry, after the children. Panels too.
5. `tl_cli/kit_group.py` `_show`: heading, note, table after the children; `--json` gets `sections` **only when non-empty** (`test_kit_group.py` pins the two keys).
MCP `get_register_record_impl` is not changed: the register is closed to agents there (`agent_read` false).

## Access and confidentiality (no new check; prove the old one covers the sections)
Order stays: view word `techreg.view`, agent refusal, viewer filter on the item, then sections. `route.view` is not asked (Q28). Hidden equals missing at each door with the door's existing text.

## Tests (new files; each both adapters where it reads)
- `tl-core/tests/test_detail_sections.py`: fake module; hook runs as the `viewer` argument when the context viewer is higher; bad ref refused at build; unresolvable ref gives no section.
- `techreg/tests/test_sections.py`: figures of a line with iso and spool; a weld has ITP and no roll-up; a line has roll-up and no ITP; pack gone: record still reads; the flag shows `Yes` in detail and in list `reconfiguration`; no text holds `techreg`.
- `tests/confidentiality/test_techreg_sections.py`, the five readers of `test_techreg_rows.py:70-77`: `vera` (internal viewer), `con` (controller, no clearance), `dora` (cleared), `ada` (admin), `agent:bot`. World: line, open iso A, restricted iso B with confirmed steps.
  `vera` and `con`: every section of the line equals that of a world without B; restricted line by key equals a missing key on API, CLI, terminal client and web record page. `dora`, `ada`: B counted. Agent: refused on all four with the register's own text.
  A person without the view word: refused before any statement on `cur_route_traveler`.
- `tl-tui/tests/test_kit_ui_sections.py`, `tl-cli/tests/test_kit_group_sections.py`, `tl-web/tests/test_register_sections.py`: the section is drawn; a module without the hook draws as before.
- Speed: the record read of a line with 2,000 welds (`s4b_world.copy_weld`) under 1 s on SQLite; print the figure. A panel pays it on each selection.

## Allowed paths
`packages/tl-core/src/tl_core/{modules.py,kit/reads.py}`, `packages/tl-tui/src/tl_tui/kit_ui.py`, `packages/tl-cli/src/tl_cli/kit_group.py`,
`packages/tl-modules/techreg/src/tl_mod_techreg/{sections.py,module.py}`, the test files above, `docs/reference/openapi.json` (by `just gen`; additive), `docs/reports/P2-REGISTER/T05.md`.
A pin of an exact response that now carries `"sections": []` is a consequential pin (rule 12): list it. Not `tl_web/`, `views.py`, `report_rows.py`, route, viewer paths, `test_web_imports.py`, any snapshot or baseline.

## Gates
`just check`; `just gate packages/tl-modules/techreg/tests tests/kit packages/tl-core/tests/test_detail_sections.py packages/tl-core/tests/test_pset_guards.py tests/confidentiality/test_techreg_sections.py tests/confidentiality/test_techreg_rows.py tests/confidentiality/test_techreg_labels.py`;
with `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"`: `just gate packages/tl-tui/tests/test_kit_ui.py packages/tl-tui/tests/test_kit_ui_sections.py packages/tl-cli/tests/test_kit_group.py packages/tl-cli/tests/test_k1_kit_group.py packages/tl-cli/tests/test_kit_group_sections.py packages/tl-web/tests/test_registers.py packages/tl-web/tests/test_register_sections.py packages/tl-web/tests/test_web_record_details.py packages/tl-api/tests/test_api_registers.py`;
`just gate-pg packages/tl-modules/techreg/tests/test_sections.py tests/confidentiality/test_techreg_sections.py`; `just pins`.

## Mutants (sentinel plus 5)
`use_viewer(viewer)` removed; sections read before the item's viewer filter; `rollup` section built from an unfiltered count; CLI prints no sections; unknown-type `RecordNotFoundError` not caught.
## Report
`docs/reports/P2-REGISTER/T05.md`, <= 50 lines.

## Fix round 1 (security review of 12c3e9892; these lines win over the rules above)
Allowed paths grow by `techreg/views.py`, `techreg/rules.py`, `tl-tui/.../widgets/register_log.py`, the web panel's
caller in `registers.py`, `docs/runbooks/new-module.md`, and their tests. Every fix has a test that fails without it.

| # | Fix |
|---|---|
| F1 MD | An item's plan and route come from **the item's own pack**, never from another adopted pack that has the same type key. `itp` takes the item's `pack` (`package_of_item`, then the highest version of that type's route). `rollup` groups by package name and item type and takes each group's route from its own pack; two packs with one type key give two rows, and the package name stands behind the type label when a label occurs twice. `routes_in_force` goes if nothing uses it any more. Tests: two adopted packs share `piping.weld`, one `hold`, one `witness`: each weld's page shows its own; the roll-up counts each against its own steps. Also read how `CreateTraveler`, `CreateTravelers` and the reconfiguration flag pick the route: if one of them has the same fault, say so in the report with file:line; do not change it here |
| F2 MD | `read_register(..., sections: bool = True)`; the terminal's side panel and the web's side panel pass `False` and compute nothing (test: a panel read runs no traveler statement); the record page, `tl ... show` and the API keep them. Report the Postgres figure for a line with 2,000 welds |
| F3 LO | A system viewer reads as before: `system_view()` when `viewer.system`, as `route/scan_card.py` does. Test |
| F4 LO | Stays fail-loud. Say so in the `ModuleSpec.detail_sections` comment; one test pins that an error in a hook is an error of the read |
| F5 LO | `test_techreg_sections.py`: assert the web status 200, and the exact answer the agent gets on the web |
| F6 LO | Correct the panel sentence in the report |
| F7 LO | A traveler that cannot be read whole (`complete` false) is not shown as `0 of 0`: the type row says how many could not be read (`TypeRow.unread`), and the section's note gains "N could not be read." only when N > 0. Test with damaged `steps_json` |
| F8 LO | `KitSection.__post_init__`: every row as wide as `columns`, and heading, note, columns and cells through `clean_text` (or the check the kit uses for control characters). Test. `new-module.md` gets two lines on `detail_sections` |

Gates: `just check`; `just gate` on techreg, `tests/kit`, core `test_detail_sections.py`, the TUI, CLI, web and API files of
this piece, `tests/confidentiality/test_techreg_sections.py`; `just gate-pg` on the techreg files touched and the
confidentiality file. Mutants: route taken from the first adopted pack; panel flag ignored.
Report: a `## Fix round 1` section in `T05.md` (20 lines at most).

## Fix round 2: finish F2 (review of 6d9ddcc65)
Allowed paths grow by the readers between the panels and `read_register`: `tl_tui/client.py`, `embedded.py`,
`widgets/register_log.py`, `tl_api/client/registers.py`, `routes/registers.py`, `tl_web/reads.py`, `pages/registers.py`,
`tl_testkit/tui/fakes_registers.py`, `docs/reference/openapi.json`, and their tests.
1. A `sections: bool = True` argument on each reader; on the API route a query parameter `sections` (default true,
   additive). The terminal's and the web's side panel pass `False`; page, `show` and the API default keep the tables.
   Tests: each panel, embedded and remote, asks for none (no traveler statement, no section in the text); the page still has
   them.
2. Rulings: the "could not be read" note stays (an inspection is hidden only through its item, which the viewer reads; say so
   in the `unread` comment). `CreateTraveler` with a route of another pack stays as it is: a DEFERRED row, "refuse a
   route that is not the item's own pack's", with the second discipline pack.
Gates: `just check`; the TUI, CLI, web and API files of the piece; `tests/confidentiality/test_techreg_sections.py` and the API
walk on SQLite; the techreg files touched on both. Regenerate `openapi.json`.
