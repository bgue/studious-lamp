# Report P2-SITEFORMS-T0b (branch p2/siteforms-t0b): NOT GATE-GREEN, blocked

Deviations: none in scope. Pin moved: `tests/tools/test_demo_project.py:115` people 11 to 12 (jdoe). Other hits list module names, not people or sections; not moved.
Changed: `dev/seed/demo_project/siteforms.py` (new), `registry.py` (ORDER), `__init__.py` (import), `tests/tools/test_demo_project_siteforms.py` (new, 4 tests), `test_demo_project.py` (count).
`just check`: exit 0 ("licences ok"; compat "baseline stale" note only).
`just gate <5 paths> dev/tests`: "1 failed, 387 passed", gate FAIL (log `.gate/part-1.log`, ignored).
Failing: `dev/tests/test_no_cross_dir_sys_path.py::test_no_test_or_conftest_puts_another_directory_on_sys_path` flags `tests/tools/test_demo_p2_siteforms_script.py` lines 67 and 81 (T0 file, commit ea2002ddb, unmodified here). All T0b tests pass.
Not merged, not pushed.

## Blocked
The gate fails on T0's file, outside T0b Allowed paths. Not edited here. Supervisor decides the fix.

## Learnings
- One Bash call omitted the `cd` prefix; edits landed in the worktree (verified with git status).
