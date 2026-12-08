# P2-VP1-T02 — tl-api declares tl-mod-requisitions

Status: ready
Tier: haiku
kind: ticket
review: lite
Labels: api, tests
Depends on: —
Branch: `p2/vp1-t02-api-dependency`
Worktree: `/home/user/wt/vp1/t02`

## Goal
`tl_api.errors` and `tl_api.routes.requisitions` import `tl_mod_requisitions`, but
`packages/tl-api/pyproject.toml` does not list `tl-mod-requisitions`; it imports only because the workspace installs
every package. After this ticket the dependency is declared, `uv.lock` records it, and a provided test fails whenever
any `tl_mod_*` import under `tl_api` has no dependency line.

## Brief references (pasted)
> Tranche plan §5, row FIX-1: "`tl-api` lists `tl-mod-requisitions`", H, 0.25. No schema, no code, no new package: the
> package is already in the workspace (`[tool.uv.sources] tl-mod-requisitions = { workspace = true }` in the root
> `pyproject.toml`).

## Interfaces (verbatim from repo @8721ad31)
`packages/tl-api/pyproject.toml`, the dependency block (the module lines are in no sorted order; keep the order, add one line):
```toml
  "tl-mod-quality",
  "tl-mod-qr",
  "tl-mod-forms",
  "tl-mod-permits",
  "tl-mod-scaffold",
```
`uv.lock`, the `tl-api` package entry has two lists that name the modules: `dependencies` (`{ name = "tl-mod-quality" },` in
alphabetical order) and `[package.metadata] requires-dist` (`{ name = "tl-mod-quality", editable = "packages/tl-modules/quality" },`).

## Context (read these, nothing else)
- `packages/tl-api/pyproject.toml`
- `docs/tickets/P2-VP1/provided/test_declared_dependencies.py` (the test; copy it byte for byte)
may explore: (none)

## Allowed paths
- `packages/tl-api/pyproject.toml` (one added line)
- `uv.lock` (only the `tl-api` entry gains two lines, written by `uv lock`)
- `packages/tl-api/tests/test_declared_dependencies.py` (create; byte-identical to the provided copy)
- `docs/reports/P2-VP1/T02.md` (create)
Not allowed: any other `pyproject.toml`, any source file, any other lock entry.

## Steps
1. Copy the provided test to `packages/tl-api/tests/test_declared_dependencies.py`. Run it once before the change and
   paste the failing lines (two tests fail: the `missing` assertion names `tl-mod-requisitions`, and the declared
   check).
2. Add `  "tl-mod-requisitions",` after the line `  "tl-mod-qr",` in `packages/tl-api/pyproject.toml`.
3. `uv lock`, then `uv sync`. The test reads the installed metadata, which only changes after `uv sync`; a green test
   without it means nothing. If `uv lock` needs the network and the proxy refuses, write *Blocked* and stop.
4. `git diff --stat uv.lock` must show only the `tl-api` entry (two added lines). Anything else: *Blocked*.

## Acceptance
```
uv lock --check
just check
just gate packages/tl-api/tests/test_declared_dependencies.py
```
Expected: `uv lock --check` exits 0; `just check` clean; gate `PASS` with 4 passed. Save the summary with
`| tee .gate/summary.txt`.

## Tests to add
- `packages/tl-api/tests/test_declared_dependencies.py` (provided): the scan sees the module imports; every `tl_mod_*`
  that `tl_api` imports is in the installed requirements of `tl-api`; `tl-mod-requisitions` is one; the requisitions
  imports work in `python -I` from a clean interpreter. Reviewer proof: removing the added line and running
  `uv sync` makes the second and third tests fail.

## Report requirements
Standard report. First line: deviations or none. Paste the failing output of step 1, the `git diff --stat uv.lock`
and the gate summary line. Commit `P2-VP1-T02: declare tl-mod-requisitions in tl-api`.

## Escalation triggers
- `uv lock` changes any entry other than `tl-api`, or needs a package the lock does not hold.
- The provided test fails after the change for a module other than `tl-mod-requisitions`.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
