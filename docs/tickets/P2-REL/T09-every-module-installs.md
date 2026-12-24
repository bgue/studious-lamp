# P2-REL-T09 one install brings every module and the web pages   kind: piece   review: full   base: p2/register

Found on 2026-12-24 while testing the preview zip: `uv tool install tl-cli` installs neither `tl-mod-techreg` nor `tl-web`. No package names them, so the register that the notes called new was not
there (also in the zip of 2026-12-23), and `TL_WEB=on` refuses to start. The workspace installs every member (`uv sync --all-packages`), so no test saw it, and `smoke.sh` lists only awp packages.

1. `tl-cli` depends on `tl-mod-techreg` and `tl-web`, as on the other modules, with workspace sources and `uv lock`. `tl-mod-techreg` needs `tl-cli` itself: say how the other modules with a `cli.py`
   do it, and take the same way (no new cycle if they have none; if a cycle is the custom here, prove that `uv sync --all-packages`, `just release-build` and `uv pip install` from the wheels take it).
2. `tl new module` adds the new package to the same place, or its test says what to edit.
3. A check in `dev/release/check_wheels.py`: from the metadata of the built wheels, the closure of `tl-cli` and `tl-tui` holds every wheel of the release but a short named list with a reason each
   (`tl-sim`, `tl-testkit` if they apply). A missing one fails with its name.
4. `dev/release/smoke.sh`: after the install, `tl techreg --help` exits 0, `tl techreg list --project P200` answers on the starter, and with `TL_WEB=on` and a secret `/web/sign-in` answers 200.
5. Texts: `docs/runbooks/terminal-release.md` (one install line, no `--with`; a short part on the web pages), the starter's `START.txt` (pinned `tl-cli==<version>`; the line on the punch list that is
   out of date: check, then drop or keep).

Do not touch `packages/tl-web/tests/test_web_imports.py`, the viewers, or what the modules do.
Gate: `just check`; `just gate dev/tests`; the tests that hold package lists (grep); a real `just release-build`, `check_wheels.py`, `starter.sh --out` and `smoke.sh` with their outputs in the report. Mutants:
sentinel, drop `tl-mod-techreg` again (check 3 red), drop `tl-web`.
Allowed: `packages/tl-cli/pyproject.toml`, `uv.lock`, root `pyproject.toml` (sources), `dev/release/**`, `dev/tests/**`, the scaffolder of `tl new module` and its tests, the runbook, the report.
Report `docs/reports/P2-REL/T09.md`, <= 50 lines.

## Round 2: our packages come from the release folder only (2026-12-24)
Fact: the wheels name each other without a version (`Requires-Dist: tl-core`) and the install uses `--find-links`, which adds to the public index and does not replace it. Whoever registers `tl-core`
(or any of our names) there with a higher version is installed in place of ours, with the operator's rights; `SHA256SUMS` does not see it. Today no name is taken so (a fresh install of the preview zip of
2026-12-24 gave our 32 wheels, every file equal); `tl-cli` is a stranger's name already. Severity HI for a real deployment.

1. **The install takes every `tl-*` package from its file.** The release folder gets a requirements file made by the release scripts, one line for each wheel, by file and with its sha256; the install line
   of the runbook and START.txt uses it, so no `tl-*` name is ever looked up in an index. Third-party packages come from the public index as today. Find the form that works for both `uv tool install`
   (with `tl` and `tl-tui` on the path) and `pip install` in a venv, from a folder anywhere, a path with a space too; when no static file does, a small `install.sh` in the folder (bash, checks the sums
   first, prints the one uv command it runs, asks for nothing, no `curl | sh`). Prefer the static file.
2. **Second line of defence**: `just release-build` writes the version into the internal requirements of the wheels (`tl-core==0.1.0`), not into the repository's `pyproject.toml` files.
   `check_wheels.py` is red for a `tl-*` requirement without the exact release version, for a wheel missing from the requirements file, and for a wrong hash.
3. **Proof**: a decoy index on loopback that offers every `tl-*` name at 99.0.0 and at the release version (a wheel whose import writes a marker), given beside the public one. Old line: takes the decoy
   (show it once, in the report). New line: ours, all 32, no request for a `tl-*` name in the decoy's log. A tampered wheel is refused. The smoke script runs the new line; the decoy run is a step of it.
4. Runbook: install, upgrade, roll back and the supported table use the new form; one paragraph on why. The names' registration on the public index is the owner's decision: say so, do nothing.
5. Merge `p2/register` into this branch first (it has the demo register). Then the starter should hold its lines and welds: the smoke's `techreg list` expects items, and START.txt has a line on it. If the
   starter does not take that section, say why.
Answers: `/web` on by default in dev, test and ci is fine (prod and demo stay off). The punch line in START.txt was right to go.
Security: full review. No package is uploaded anywhere, nothing is registered. No model name, no host of ours in any file. Gate: `just check`; release-build, `check_wheels`, starter, smoke (with
`TL_PG_URL`); `just gate` dev/tests and tl-cli; techreg apart. Mutants: sentinel plus 5. Report: a section of at most 40 lines in `docs/reports/P2-REL/T09.md`.

## Round 3: findings of the security review (all six are to be closed)

| F | Fix |
|---|---|
| F1 MD | pip into a used venv keeps a `tl-*` already there at the same version, whatever its origin. Runbook and the `requirements.txt` header: a NEW venv, and `pip install --force-reinstall -r requirements.txt`. Smoke `decoy` step: put the decoy `tl-core==<version>` in the pip venv first, then prove 32 of 32 from files |
| F2 MD | `install.sh` refuses, before the sum check, any line of `requirements.txt` that is neither a comment nor `./tl_*.whl  # sha256:<64 hex>`, a list that is not exactly the wheels of the folder (compare names, not only counts: a line listed twice must not hide a missing one), and a `SHA256SUMS` that does not cover `requirements.txt` and every wheel |
| F3 LO | `CDPATH= cd -- ...` |
| F4 LO | Runbook says what the sums do not prove: they lie in the same folder, unsigned, so they show a damaged copy, not who made it; get the folder from the owner over a channel you trust |
| F5 LO | `check_wheels.py` is red for a file-name version that differs from METADATA, a repeated line, an empty `SHA256SUMS`, and a missing `install.sh` |
| F6 LO | Done by the orchestrator: `README.md` of this increment, `DEFERRED.md` |

Tests for each refused case in `dev/tests`. `install.sh` stays bash 3.2 safe (no `mapfile`, no associative arrays).
Regenerate generated copies that quote `DEFERRED.md` if `just check` asks for it. Gate: `just check`, `just gate dev/tests`,
the release build and the full smoke. One sentinel and at most 3 mutants on the new guards.
