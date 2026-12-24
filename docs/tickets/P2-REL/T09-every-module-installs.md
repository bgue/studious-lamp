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
