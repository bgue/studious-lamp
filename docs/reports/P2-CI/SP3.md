# SP3 Build the demo project once

Deviations first:
- "A file that tests the generator keeps building" is read per build, not per file: 16 of the 19 files have a
  determinism test, so a per-file reading would move next to nothing. The second build of each pair, and every
  refusal or argument run, is still a real `subprocess.run`; a cached copy is never compared with itself.
- `tests/tools` has four gate parts here, not three; all four were run.
- Not in the key, and not given to the build: `TL_GATE_*`, `TL_TEST_*`, `TL_HEAVY_*`, `TL_SESSION_FILE`
  (they differ per part or per test; the generator reads none). The key also holds the date (local and UTC).
- `just check` was not one command: pyright was killed for memory, so it ran alone under
  `/tmp/claude-0/tl-pyright.lock`, and the other steps one by one. All pass.

## Built
- `tests/tools/conftest.py`: `demo_world`, a stand-in for `subprocess.run` on the generator. Entry in
  `.gate/demo-world/<key>/`: lock, build in a partial folder, integrity check, key rechecked, manifest, read-only,
  one rename. Copy by the SQLite backup API plus file copies. Manifest checked on each hit and at session end.
- `tests/tools/test_demo_world_cache.py` (27 cases; one runs the real generator, about 20 s).
- `dev/lib/heavy.sh`: both slots busy: 2 s tries on each in turn. Test in `dev/tests/test_gate_parts.py`.
- `conftest.py` (SP1 review F1 to F3) with tests in `test_postgres_test_setup.py`; the DEFERRED row is removed.

## Files moved, and what still builds
- From the cache: the first build of `test_demo_project{,_awp,_materials,_constraints,_release,_weekly,_progress,
  _requisitions,_scaffold,_inspections,_quality,_schedule,_permits,_route,_forms,_channel,_siteforms}.py` and
  their "without" or "bare" runs; all builds of `_models.py` and `_anchors.py`.
- Still built each time: the second build of each pair (determinism), refusals and unknown sections in
  `test_demo_project.py` (generator behaviour), the `correspondence` run of `_quality.py` (used by one test,
  not moved), the second run of `_channel` and `_siteforms`. `test_tour_wave1.py` tests the tour: unchanged.

## Dates
Every moved file gets its date from the generator's fixed today (2026-11-06, `world.at`); assertions compare with
that constant, none with the wall clock. Some rows are stamped with the wall clock, so the key holds the day.

## Times (`dev/gate.sh --part tests-tools-N`, seconds)
| part | before | load | after, empty cache | load |
|---|---|---|---|---|
| 1 | 5 (86) | 7 | 4 (88) | 2 to 5 |
| 2 | 890 (65) | 5 to 7 | 588 (75) | 2 to 4 |
| 3 | 2009 (88) | 5 to 8 | 957 (81) | 2 to 4 |
| 4 | 460 (67) | 4 to 8 | 261 (89) | 2 |
| all | 3364 (306) | | 1811 (333) | |

The loads differ, and the new test file moves the part boundaries: compare the totals, and they overstate the gain.
At like load (about 2.2), part 3 alone: cache off 1359, filled cache 504; an empty cache 957 (load 2 to 4).
Cache: 25 entries, 233 MB under `.gate/demo-world`.

## Gates
- `dev/gate.sh --part tests-tools-1..4`: PASS, 333 passed.
- `just gate-pg dev/tests packages/tl-adapters/tests/test_postgres_test_setup.py`: 442 passed, 1 failed
  (`test_no_cross_dir_sys_path`, `tests/kit/test_s5_moves.py`, known).
- Check steps: ruff, format, pyright, generate, pins, compat, openapi `--check` and `--compat`, licences: pass.

## Mutants (on `tests/tools/conftest.py`, run against the cache tests without the real-generator one)
Sentinel (no database handed out) killed, 2 tests. 5/5 killed: sources out of the key (7), `TL_*` out of the key
(1), manifest comparison gone (6), no lock (1), stored database linked instead of copied (2). No survivors.

## To watch
- Disk: every source change in a day makes new entries (up to about 233 MB a set); the sweep takes day-old ones.
  `rm -rf .gate/demo-world` is safe after `chmod -R u+w`.
- `heavy.sh`: no queue order. A worktree with the old copy waits blocking on slot 1 and goes before a new one there.
- CI shards start with an empty `.gate`, so they gain only within a shard. `ci-durations.txt` (SP5) is now stale
  for the tools parts.
- Root ignores the read-only bits; the hash checks are what catches a write.

Blocked: nothing.
