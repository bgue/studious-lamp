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
