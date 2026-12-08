# P2-VP1-T03 — tl-tui and tl-web declare tl-mod-requisitions

Status: ready
Tier: haiku
kind: ticket
review: lite
Labels: tui, web, tests
Depends on: T02 (merged)
Branch: `p2/vp1-t03-ui-dependencies`
Worktree: `/home/user/wt/vp1-t03`

## Goal
`tl_tui` (7 import sites: `create_ui.py`, `embedded.py` twice, `requisition_text.py`, `work_order_text.py`,
`widgets/requisition_register.py`, `widgets/work_order_backlog.py`) and `tl_web` (`pages/requisitions.py`,
`pages/work_orders.py`) import `tl_mod_requisitions`, but neither `pyproject.toml` lists `tl-mod-requisitions`; it imports
only because the workspace installs every package (T02 fixed `tl-api` only). After this ticket both declare it, `uv.lock`
records it, and a provided test per package fails when a new `tl_mod_*` import has no dependency line. Older undeclared
modules (`tl-mod-awp` in both; correspondence, documents, materials in `tl-web`) are pinned as debt in the tests, not fixed here.

## Brief references (pasted)
> Same fix as T02 (tranche plan §5, row FIX-1). No schema, no code, no new package: `tl-mod-requisitions = { workspace = true }`
> is already in the root `pyproject.toml`.

## Interfaces (verbatim from repo @71c5f074)
`packages/tl-tui/pyproject.toml` dependency block (unsorted module lines; keep the order, add one line):
```toml
  "tl-mod-qr",
  "tl-mod-forms",
  "tl-mod-permits",
  "tl-mod-scaffold",
  "httpx2",
```
`packages/tl-web/pyproject.toml`:
```toml
  "tl-mod-qr",
  "tl-mod-forms",
  "jinja2",
```
`uv.lock`: the `tl-tui` and `tl-web` package entries each have `dependencies` (`{ name = "tl-mod-..." },`, alphabetical) and
`[package.metadata] requires-dist` (`{ name = "tl-mod-...", editable = "packages/tl-modules/..." },`). `tl-api` shows the form at
`{ name = "tl-mod-requisitions", editable = "packages/tl-modules/requisitions" },`.

## Context (read these, nothing else)
- `packages/tl-tui/pyproject.toml`, `packages/tl-web/pyproject.toml`
- `docs/tickets/P2-VP1/provided/test_declared_dependencies_tui.py`, `..._web.py` (copy byte for byte)
- `docs/reports/P2-VP1/T02.md` (same steps, and its trap: `uv sync --all-packages`, never bare `uv sync`)
may explore: (none)

## Allowed paths
- `packages/tl-tui/pyproject.toml` (one added line), `packages/tl-web/pyproject.toml` (one added line)
- `uv.lock` (only the `tl-tui` and `tl-web` entries gain two lines each, written by `uv lock`)
- `packages/tl-tui/tests/test_declared_dependencies.py` (create; byte-identical to `provided/test_declared_dependencies_tui.py`)
- `packages/tl-web/tests/test_declared_dependencies.py` (create; byte-identical to `provided/test_declared_dependencies_web.py`)
- `docs/reports/P2-VP1/T03.md` (create)
Not allowed: any other `pyproject.toml`, any source file, any other lock entry, fixing the pinned debt.

## Steps
1. Copy both provided tests to their targets. Run both once before the change and paste the failing lines (2 of 5 fail in each:
   `test_no_new_module_import_is_undeclared` and `test_tl_<pkg>_lists_the_requisitions_module`).
2. Add `  "tl-mod-requisitions",` after `  "tl-mod-scaffold",` in `packages/tl-tui/pyproject.toml` and after `  "tl-mod-forms",`
   in `packages/tl-web/pyproject.toml`.
3. `uv lock`, then `uv sync --all-packages`. The tests read installed metadata, which changes only after the sync.
   If `uv lock` needs the network and the proxy refuses, write *Blocked* and stop.
4. `git diff --stat uv.lock` must show only the two entries (4 added lines). Anything else: *Blocked*.

## Acceptance
```
uv lock --check
just check
just gate packages/tl-tui/tests/test_declared_dependencies.py packages/tl-web/tests/test_declared_dependencies.py
```
Expected: `uv lock --check` exits 0; `just check` clean; gate `PASS` with 10 passed. Save the summary with `| tee .gate/summary.txt`.

## Tests to add
- `packages/tl-tui/tests/test_declared_dependencies.py`, `packages/tl-web/tests/test_declared_dependencies.py` (provided): the scan
  sees the imports; no import outside the pinned debt lacks a dependency line; the debt list holds no declared module;
  `tl-mod-requisitions` is declared; the requisitions imports work under `python -I`. Reviewer proof: removing either added
  line and running `uv sync --all-packages` fails that package's two tests.

## Report requirements
Standard report. First line: deviations or none. Paste the failing output of step 1, `git diff --stat uv.lock` and the gate
summary line. Commit `P2-VP1-T03: declare tl-mod-requisitions in tl-tui and tl-web`.

## Escalation triggers
- `uv lock` changes any entry other than `tl-tui` and `tl-web`, or needs a package the lock does not hold.
- A provided test fails after the change for a module other than the pinned debt.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
