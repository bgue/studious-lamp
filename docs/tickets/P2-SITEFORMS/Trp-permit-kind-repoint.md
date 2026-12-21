# P2-SITEFORMS-Trp: re-point the last `permit_type` uses to `permit_kind` (TUI, TUI fakes, API client, MCP tests)

Status: ready (r3 2026-12-21; URGENT: pyright is red at `p2/siteforms` by design, 12 errors, so the branch cannot be pushed to hosted CI until this merges)
Tier: haiku
Kind: ticket
Review: full (the review checks the filter behaviour and the one test expectation that moves; it is not a lite text ticket)
Labels: tui, api, testkit, tests
Depends on: `p2/siteforms` head (S2 merged at `11c6c91e5`, S4 merged at `a42593767`); nothing else
Branch: `p2/siteforms-trp`
Worktree: `/home/user/wt/sf-trp`
Approver: none for the code. The merge rides the G2 line (APPROVALS P2-SITEFORMS-U2A, S2 with Trp): the orchestrator merges this first so the tree is green.

## Haiku-ability check (`01-tiers.md` section 6), run r3
1 files: eleven, but every edit is listed below with its line, so the implementer opens a file only at those lines (a mechanical rename plus one small behaviour change): yes, by exception, named here. 2 every interface exists (`tl_mod_permits.kinds.adopted_kinds`, `PermitRow.permit_kind`): yes. 3 `just check` (pyright) and the named tests decide it: yes. 4 about 90 changed lines, 11 files (over item 4's five files, mechanical): yes, by exception. 5 no builder-table row: yes. 6 no schema, dependency or interface change (a keyword name moves in three client signatures that already disagree with their callee): yes. 7 verifiable from the diff and the gate: yes.

## Goal
After S2 the permits module speaks `permit_kind` (a code with a package pin); `tl_mod_permits.types_table` and `load_types` no longer exist. Eleven files outside S2's paths still say `permit_type`, import the removed table, or send the removed query key. After this ticket none does, `uv run pyright` reports 0 errors, `just check` is green, and the TUI permit register, the TUI fakes, the API client and the MCP permit tests all use the kind. User-visible TUI words are NOT changed (the filter and the summary still say "type"; the owner may ask for "kind" later, one wording ticket).

## Facts (checked on the base; do not re-derive)
- `PermitRow` (`tl_mod_permits/views.py` line 66) has `permit_kind: str`, no `permit_type`. `permit_views.permit_list(..., permit_kind=...)` is the list read. `GET /permits` reads the query key `permit_kind` (alias, `routes.py` line 60); the old key `type` is ignored by the route, so the API client's filter silently did nothing.
- `tl_mod_permits.kinds.adopted_kinds(scope) -> list[KindRule]` returns the kinds in force for a scope (`"project:<id>"`), sorted by code; `KindRule` has `code` and `precautions: tuple[Precaution(id, text)]`. A process whose provider has no registry returns `[]`.
- The old table's order was `hot_work, confined_space, work_at_height, excavation, isolation, general`; the new order is by code. The TUI test `test_t_shows_the_next_type_only` pins the first filter value (hot work, 2 rows); under the new rule the first kind is `confined_space` (permit 3 only, 1 row).
- Precedent in the same file: `PermitLogScreen.areas` is `sorted({row.area ...})` of the UNFILTERED rows only (`load_rows`, the `if unfiltered:` block) and `action_area` cycles it with `_next_value`. The kind filter follows that exact pattern.

## Steps (each edit with its place; line numbers are of the base and may shift by a few)
1. `packages/tl-api/src/tl_api/client/permits.py` lines 39 to 52: parameter `permit_type` becomes `permit_kind`; the query key `"type": permit_type` becomes `"permit_kind": permit_kind`; the docstring says "`permit_kind` is the kind code". Nothing else in the file.
2. `packages/tl-tui/src/tl_tui/client.py` line 1183 (the `ClientInterface.list_permits` signature): `permit_type` becomes `permit_kind`.
3. `packages/tl-tui/src/tl_tui/embedded.py` lines 2113 and 2126: the signature and the keyword passed to `permit_views.permit_list` become `permit_kind`.
4. `packages/tl-testkit/src/tl_testkit/tui/fakes_permits.py`: line 80 (`list_permits` parameter), line 91 (`row.permit_type != permit_type` becomes `row.permit_kind != permit_kind`), line 186 (`_permit(..., permit_type: str, ...)`), line 194 (`PermitRow(permit_type=...)`), lines 279 to 286 (the eight `_permit(..., permit_type="...")` calls). All become `permit_kind`; the values stay.
5. `packages/tl-tui/src/tl_tui/permit_text.py`: line 98 and line 144 (`row.permit_type` becomes `row.permit_kind`), line 119 (the `permit_summary` parameter `permit_type` becomes `permit_kind`), lines 124 and 136 and 137 (its uses). The summary text stays: `type hot work`.
6. `packages/tl-tui/src/tl_tui/widgets/permit_log.py`:
   a. Remove `from tl_mod_permits.types_table import load_types` (line 40); add `from tl_mod_permits.kinds import adopted_kinds`.
   b. Remove the function `permit_types()` (lines 78 to 80). Do not leave an alias.
   c. In `PermitLogScreen.__init__` (near line 120) add `self.kinds: list[str] = []  # the kinds of the unfiltered rows, as last read`, next to `self.areas`.
   d. In `load_rows` (lines 138 to 152): the keyword `permit_type=self.type_filter` becomes `permit_kind=self.type_filter`; in the `if unfiltered:` block add `self.kinds = sorted({row.permit_kind for row in page.rows})` beside the `self.areas` line. The attribute `type_filter` keeps its name (the key binding, the summary and the snapshots use the word "type").
   e. Line 190 (the `permit_summary(..., permit_type=self.type_filter)` call): keyword becomes `permit_kind=self.type_filter`.
   f. `action_type` (line 233): `_next_value(self.type_filter, permit_types())` becomes `_next_value(self.type_filter, self.kinds)`; the docstring says "all, then each kind of the rows in code order".
   g. Line 291 `self._precautions(record[0].row.permit_type)` becomes `self._precautions(record[0].row.permit_kind)`. `_precautions` (lines 324 to 330) loses `@staticmethod`, takes `(self, permit_kind: str)`, and reads `asked = next((k for k in adopted_kinds(f"project:{self.project}") if k.code == permit_kind), None)`; `lines = [f"  {p.id}  {p.text}" for p in asked.precautions] if asked else []`; the label and the `FormField` stay. (It is a hint only; the handler checks the ticks. A kind not in force, or a provider with no registry, gives the label alone, as an unknown type did.)
7. Tests (rule 12: pins that break only because the name or the order moved are updated here and listed in the report):
   a. `packages/tl-tui/tests/test_permit_text.py` lines 108 and 134: `permit_type=` becomes `permit_kind=`.
   b. `packages/tl-tui/tests/test_fakes_permits.py` line 59 (the filter dict key) and line 129: `permit_type` becomes `permit_kind`.
   c. `packages/tl-tui/tests/test_permit_screens.py` line 121: `test_t_shows_the_next_type_only` now expects `1` with the comment `# confined space: permit 3` (kinds are in code order now); rename nothing else. Add one test next to it: `test_t_cycles_the_kinds_of_the_unfiltered_rows`: pressing `t` four times shows 1, 4, 2, 1 rows (confined_space, general, hot_work, work_at_height) and a fifth press shows all 8 (count the rows after each press with the helper the file already has; if the helper cannot press several keys in one run, press `["t", "t"]` and so on, which `row_count_after` takes as a list).
   d. `packages/tl-mcp/tests/test_permit_tools.py`: line 41 key `"permit_type"` becomes `"permit_kind"`; line 124 `world.request("rob", area="A2", permit_type="hot_work")` becomes `permit_kind="hot_work"`; line 130 `only["rows"][0]["permit_type"]` becomes `["permit_kind"]`. If a `list_permits` call in that file passes a `permit_type` argument, rename it; add one assertion that `call(env, "list_permits", project=PROJECT, permit_kind="hot_work")` has total 1 (the tool already takes `permit_kind`).
   e. `tests/api/test_client_permits.py`: add one test `test_the_list_filters_by_kind`: `list_permits(project, permit_kind=<a kind the file's world requests>)` returns only rows of that kind, and a call with `permit_kind` of another kind returns the others (open the file once to see how it builds its permits and its client; follow its existing tests; if the world there has a single kind, request a second kind first with `world.request(..., permit_kind=...)`).
8. Run `rg -n "permit_type|PermitType|types_table|load_types|PERMIT_TYPES" packages tests dev --glob '!**/generated/**' --glob '!packages/tl-schema/compat/**' --glob '!docs/**'`. Expected hits: `packages/tl-modules/permits/tests/test_permit_commands.py` (2 lines, `assert "permit_type" not in ...`), `test_form_source.py` (1, `"PermitType" not in`), `packages/tl-schema/tests/test_permits_schema.py` (1, `"permit_type" not in sql`): those three are S2's negative assertions and stay. Any other hit is yours to fix or to list as Blocked.

## Context (read these, nothing else)
The eleven files above at the lines named; `packages/tl-modules/permits/src/tl_mod_permits/views.py` lines 60 to 80 (`PermitRow`) and `kinds.py` lines 139 to 168 (`adopted_kinds`), read only; `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-api/src/tl_api/client/permits.py`; `packages/tl-tui/src/tl_tui/{client.py,embedded.py,permit_text.py}`; `packages/tl-tui/src/tl_tui/widgets/permit_log.py`; `packages/tl-testkit/src/tl_testkit/tui/fakes_permits.py`; `packages/tl-tui/tests/{test_permit_text.py,test_fakes_permits.py,test_permit_screens.py}`; `packages/tl-mcp/tests/test_permit_tools.py`; `tests/api/test_client_permits.py`; any TUI snapshot under `packages/tl-tui/tests/__snapshots__/` that changes only because of the first-filter order (list each; regenerate with the repository's snapshot command, `just test-tui` names it, never by hand); `docs/reports/P2-SITEFORMS/Trp.md` (create). Not allowed: `packages/tl-modules/**`, `schema/**`, any `compat` or baseline file, `tests/confidentiality/test_twin_walk.py` (owner-held), `tests/tools/proposable_exclusions.toml`, `packages/tl-mcp/src/**`, `justfile`, `dev/**`.

## Acceptance
```
cd /home/user/wt/sf-trp
uv run pyright
just check
mkdir -p .gate && just gate packages/tl-tui/tests/test_permit_text.py packages/tl-tui/tests/test_fakes_permits.py packages/tl-tui/tests/test_permit_screens.py packages/tl-tui/tests/test_permit_nav.py packages/tl-tui/tests/test_empty_screens.py packages/tl-tui/tests/test_record_walk.py packages/tl-mcp/tests tests/api/test_client_permits.py packages/tl-api/tests/test_api_permits.py tests/confidentiality/test_forms_discard_returned.py tests/confidentiality/test_forms_draft_history.py tests/confidentiality/test_forms_intake_walk.py tests/confidentiality/test_forms_mcp_walk.py tests/confidentiality/test_forms_resume_walk.py tests/confidentiality/test_forms_rows.py tests/confidentiality/test_forms_sources_walk.py tests/confidentiality/test_forms_submission_subject.py tests/confidentiality/test_forms_tui_walk.py tests/confidentiality/test_forms_walk.py tests/confidentiality/test_forms_working_draft.py tests/confidentiality/test_ptw_rows.py tests/confidentiality/test_twin_walk.py | tee .gate/summary.txt
```
Expected: pyright `0 errors`; `just check` exit 0; `gate: PASS`. The tl-mcp directory and the eleven `test_forms_*` files are named because S2 edited their words (`permit_kind`, the forms source walk) and did not run them: a red there that is not a rename is a finding for the report, not yours to fix beyond the rename (Blocked if it needs more than three lines). `test_twin_walk.py` is run, never edited; the expected api count is 1293 (S2 and S4 merged); a different number is Blocked, with the number. If the gate queues behind another run, run the same paths directly with `-n 4` and say so (L-P2-FIELD-4); a long TUI run is one part. No Postgres run (no adapter or ledger code is touched). Do not run the demo.

## Tests to add
The three named in Steps 7c, 7d, 7e.

## Report
`docs/reports/P2-SITEFORMS/Trp.md`, at most 25 lines, deviations first. Paste: the pyright summary line, the `just check` exit, the gate summary, the output of the step 8 `rg` (at most 8 lines), every test or snapshot expectation you moved and why.

## Escalation triggers
Stop and write *Blocked* if: pyright still reports an error outside the eleven files; a hit in step 8 is outside the expected five lines and the eleven files; a snapshot changes for any reason other than the first-filter order; the twin-walk count is not 1293; a red in the named confidentiality or MCP files needs more than a rename; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
