# P2-REGISTER-T04: generator section `techreg`, seed order, speed budget

Status: ready (2026-12-24; T02a, S5, S6b, SX1 merged). Tests build through the shared demo project of P2-CI-SP3 (`tests/tools/conftest.py`); a determinism test builds twice for real.
kind: piece
tier: builder
review: full
Labels: core
Branch: `p2/register-t04-seed`; worktree `/home/user/wt/register-t04`. No schema change.

## Why a piece and not a ticket (`01-tiers.md` section 6)
1 no (registry, publish and adopt, scope items, pack, import, budget test: more than 6 files); 2 yes only after the merges; 3 yes; 4 no (count pins in `tests/tools` and the budget file push past 5 files); 5 yes; 6 yes; 7 no (seconds are judged by running).

## Goal
The demo project holds the piping pack, adopted through the registry, about 2,000 welds and one restricted iso, and the register list is inside the 1 s budget.

## Context (at most 10)
`dev/seed/demo_project/{registry.py,route.py,permits.py,core.py,scope.py}` (publish: `route.py` `_publish`; adopt: `permits.py` at `handle_adopt_schema_package`; grant: `siteforms.py`);
S6b report; `tests/perf/test_budget.py`; `tests/tools/test_demo_project.py`.

## Allowed paths
`dev/seed/demo_project/{techreg.py (create),registry.py,__main__.py}`; `tests/tools/test_demo_project_techreg.py` (create); `tests/perf/test_budget.py`; consequential pins (rule 12), each listed; the report.
The pack file is T02a's `dev/seed/demo_project/data/co.acme.techreg.piping@1.0.0.yaml`: read it, never edit it, and put nothing under `schema/fixtures`.

## Section
- `ORDER`: `"techreg"` **last** (after `siteforms`), so no other section's events or draws move. `register("techreg", build, needs=("techreg.Item", "awp.ScopeItem"))`.
- Publish the pack through the registry (draft, analyse, submit by `ipetrov`; approve, publish by `mokafor`), then adopt it into P200. A provider with `LedgerRegistrySource` for the section, as `route.py` does.
- Grant `lhartmann` the `techreg` role that holds `techreg.import` and `techreg.item.classify` (`grant_module_role`, by `mokafor`).
- Weld scope items for one IWP through `CreateScopeItem` (commodity `piping`; unit from the company list, report which).
- Items through the import door (`ApplyRegisterImport`), rows built in code, one unit for each type: 10 lines, 100 isos, 2,000 welds (20 for each iso), welds linked to the scope items, values `size_in` drawn from the section's rng only, `pwht_required` on about one in ten.
- One iso and its welds `restricted` by `SetItemClass` as `mokafor`. Restricted is read by `admin` and `document_controller` only: `lhartmann` does not see them.
- Dates through `world.on`, none after `TODAY`. One summary line: `techreg 10 lines 100 isos 2000 welds, 1 restricted iso`.

## Budget
- The section runs in at most 60 s on SQLite (a full generation has a 600 s test timeout). Over: `blk` with the profile.
- `test_budget.py` `VIEWS`: the register `all` list, and the same with `item_type=piping.weld`, as both viewers: each under 1 s. `treyes` sees 2,000 minus 20 welds. Over: `blk`; never raise the budget.

## Tests
`test_demo_project_techreg.py` (the smallest section set that runs): counts by type; 21 restricted rows; the pack is adopted by P200; two runs give the same keys.

## Hidden-SQL cost
0 bytes. Headroom stays 1,403.

## Gate
`just check`; `just pins`; `just gate tests/tools/test_demo_project_techreg.py tests/tools/test_demo_project.py`; `just gate tests/perf`.

## Report
`docs/reports/P2-REGISTER/T04.md`, <= 60 lines: deviations first; seconds for the section; the slowest register reads; pins moved.

## Escalation
The pack does not publish, or a needed field is missing from the import: `blk` with the exact refusal.

## Blocked
(builder writes here)

## Decision
Review of 2f68ff19c, round 2 (2026-12-24). Allowed paths grow by `dev/seed/demo_project/__init__.py`.
1. HI `techreg.py:131-151`: the weld scope items went to P200-IWP-PNT-0002, a **painting** IWP of another section (hours 101 to 1,389, `iwp_oversize`). The section makes its **own** piping
   IWP (discipline PIP, in an existing piping CWP, else its own CWP; report which) by the real commands, sized so that `iwp_oversize` passes: at most the hours limit, so fewer or smaller
   scope items if needed. No record of another section gets an event from this one (scope counters and the pack aside).
2. MD `techreg.py:70,151`: that IWP is created on or before the day its scope is added.
3. LO the section is imported in `__init__.py` as every other one, not in `__main__.py`.
Tests: the IWP's discipline; its checks pass; no `techreg` event stream id existed before the section, but for a named short list; every record's first event is its earliest by date.
Gate: `just check`; `just pins`; the section test, `test_demo_project.py` and the three pinned files. `tests/perf` stays red until PF1.
