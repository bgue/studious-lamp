# Report P2-SITEFORMS-T0b (branch p2/siteforms-t0b): gate-green after the T0 test fix

Deviations: none in scope. Pin moved: `tests/tools/test_demo_project.py:115` people 11 to 12 (jdoe). Other hits list module names, not people or sections; not moved.
Changed: `dev/seed/demo_project/siteforms.py` (new), `registry.py` (ORDER), `__init__.py` (import), `tests/tools/test_demo_project_siteforms.py` (new, 4 tests), `test_demo_project.py` (count).
`just check`: exit 0 ("licences ok"; compat "baseline stale" note only).
`just gate <5 paths> dev/tests`: "1 failed, 387 passed", gate FAIL (log `.gate/part-1.log`, ignored).
Failing: `dev/tests/test_no_cross_dir_sys_path.py::test_no_test_or_conftest_puts_another_directory_on_sys_path` flags `tests/tools/test_demo_p2_siteforms_script.py` lines 67 and 81 (T0 file, commit ea2002ddb, unmodified here). All T0b tests pass.
Not merged, not pushed.

## Fix (supervisor-directed, on the same branch)
The failing guard hits came from `tests/tools/test_demo_p2_siteforms_script.py` (T0, commit ea2002ddb), not from T0b's code.
- `_load(path, name)` replaced by `_exec(spec)`; `_load_driver` calls `spec_from_file_location` with the literal `DRIVER` path (dev/demos, allowed), as `test_demo_p2_field_script.py` does.
- `_load_world` now takes `monkeypatch` and calls `monkeypatch.syspath_prepend(str(DEMOS))` instead of a permanent `sys.path.insert`, the form the sibling `test_demo_p2_field_*.py` tests use (dev/demos is listed in the guard's prepend allow-list).
- `test_the_world_module_loads_with_its_constants` gained the `monkeypatch` parameter. Its body and every assertion are unchanged; the world imports fine, so the ast fallback was not needed.
- No test added or removed. The guard, its allow-lists and the baselines are untouched.
- Verified on the fixed tree: `just gate tests/tools/test_demo_p2_siteforms_script.py tests/tools/test_demo_project_siteforms.py tests/tools/test_demo_project.py dev/tests` = "part 1: exit 0, 375 passed", gate PASS; `just check` exit 0 ("licences ok").
- The gate paths are the three test files plus `dev/tests` as given in the fix ticket; T0b.md recorded only "<5 paths>" and did not list them.

## Learnings
- One Bash call omitted the `cd` prefix; edits landed in the worktree (verified with git status).
