# SP3 Build the demo project once   kind: piece   review: full   base: p2/register (S2 and T7 of the README, one piece)

## Problem
About 18 `tests/tools/test_demo_project_*.py` files each generate the demo project (up to 190 s each); about 33 min of a local run.

## Build
1. `tests/tools/conftest.py`: a cache of built demo projects. Key: a hash of every source the generator can read (all product
   packages' sources, schema, seed files, lock file), the generator's arguments, and every `TL_*` variable. When in doubt a file is
   in the key: a stale hit is worse than a miss. Built under an exclusive lock, checked, then renamed into place; a failed or
   killed build leaves nothing. Stored under `.gate/`; old entries swept after a day. `TL_TEST_WORLD_CACHE=0` turns it off.
2. A test never gets the stored files, only its own copy: the database by SQLite's backup API, other files (uploads, keys) copied.
   The stored entry is read-only and its hash is checked at the end of a session; a change fails the session.
3. Move the files that build the same project to it. A file that tests the generator itself (determinism, two builds, arguments,
   refusals) keeps building. List which and why.
4. Clock: a project built earlier in the day must not make a date test fail; say how each moved file gets its date.

## Tests
A hit equals a fresh build (all tables and files); two tests do not see each other's rows; a changed source, argument or `TL_*`
value misses; a killed build is not used; two processes build once; a write to the stored entry is caught.

## Limits
No assertion changed, no test removed. SQLite only. Class: `tests/tools` non-test file (owner approved the piece 2026-12-23).
Never `-n 2` in `tests/tools`. Mutants: sentinel plus 5. Gate: `just check`; `just gate tests/tools` as its three parts, before and
after times from the summary; `dev/tests`.

## Added 2026-12-23
- P2-CI-SP1 review F1 to F3 (DEFERRED row): after the template is built, forbid connections to it and end the ones it has; count schemas
  in the blank check; register a database as owned before building it and forget it after the drop. Remove the row.
- `dev/lib/heavy.sh`: when both slots are busy a run waits on slot 1 only, even if slot 2 frees first. Wait for whichever frees first
  (short timed tries on both, no busy loop); the limit stays two. Test with a lock folder of its own.
