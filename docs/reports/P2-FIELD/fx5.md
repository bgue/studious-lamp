# P2-FIELD-FX5: two test guards (sibling doors of the inbound fence; the sys.path guard)

Branch `p2/field-fx5` (from `2b162e492`). No product code, schema, dependency or baseline change.
## Deviations (first)
1. **Four helper worlds moved into tl-testkit.** The guard's own message says to move the helper a
   test imports into `tl_testkit.<group>.<module>`. `tests/confidentiality/test_field_walk.py`
   imported four sibling test modules by putting `packages/tl-core/tests` on `sys.path`. They are
   moved with `git mv`, content unchanged but for the removed own-directory `sys.path.insert`:
   `test_channels_{notify,inbound,stopwork,relay}_world.py` become
   `tl_testkit/channels/{notify,inbound,stopwork,relay}_world.py`. The 18 test files in
   `packages/tl-core/tests/` that imported them now import `tl_testkit.channels.<x>_world`. Larger
   than the two files named in the task, but it is the guard's own remedy and a move.
2. **The door of `receive` allows four testkit files, not the package** (review fix). The fence's own
   scan over tl-testkit finds only `channels/inbox.py`, `inbound_world.py`, `stopwork_world.py` (they
   call `receive`) and `channels/conformance.py` (`parse_inbound`); `relay_world.py` and
   `notify_world.py` do not name it. `ALLOWED` lists those four and core, with a no-stale-entry
   check like the sibling doors. The sibling doors list their testkit files one by one as well. A
   `.py` entry matches that file only, a `/` entry is a prefix (`listed`). Left as is: the docstring
   of `inbox.py` still says the fence allows `packages/tl-testkit/` (not edited here).
3. **Guard allow-list edits (`dev/tests/test_no_cross_dir_sys_path.py`):** `dev/demos` added to
   `_LOAD_ALLOWED` (a driver loaded by path, as `dev/tools`, `dev/tour`) and a new
   `_PREPEND_ALLOWED` for `monkeypatch.syspath_prepend` of `dev/demos` only (the clause modules
   import `p2_field_world` by bare name). `sys.path.insert` of it stays refused. Both have a
   one-line reason, an existence check, and a test of what they let through and refuse.
4. **Third item (coordinator's):** `packages/tl-api/tests/test_threads_walk.py` lists
   `("post", "/commands/RelayThreadMessage")` in `ENTRY_POINTS` (count 5 to 6) with a body row, so
   the reserved-identifier walk also covers it (422 for every extra; passes). Checked in the S5
   code first: a `ChannelCommand` of the channel module served by the generic `/commands/{Name}`
   table, behind `channel.relay.send`, `delegation: EXCLUDED_RESERVED`; its handler reads the
   record with `readable_record` as the actor and refuses every unavailable state with one word.
5. **Gate not completed.** `just gate` waited on the shared heavy-slot lock for over an hour and was
   ended by the background limit. Tests were run directly (`uv run pytest ... -n 4`): the earlier
   1416 passed, and the review fixes the same way (the gate lock was busy again).
6. **`test_channels_notify_content.py` skips exactly the four moved worlds** (path under
   `tl-testkit/src/tl_testkit/channels/` and one of the four names), not every `*_world.py`: a
   planted `tl-api/src/.../x_world.py`, `channels/other_world.py` or a `notify_world.py` elsewhere
   still fails the scan (`tmp_path` test). Its glob is unchanged (`*/src/**`, not modules).

## What changed
- `test_channels_inbound_fence.py`: `Door` rows for `tl_core.channels.stopwork` (and its three
  entry points), `tl_core.channels.relay`, `tl_mod_channel.optout` (and `apply_opt_in`/
  `apply_opt_out`), each with its own file list; `scan(rel, source)` joins the old rule and the new
  ones; `door_offences` reads imports, attribute paths, caller names, constants (also split) and
  dynamic lookups. A constant matches only the exact dotted path (a docstring is no way in).
- Row F13 (alias form): `import tl_core.channels as c; c.inbound`, `from tl_core import channels as
  c` are seen for `inbound`, `stopwork`, `relay`. Docstring lists the unfenced forms as known gaps
  (alias copy, computed `import_module`, star import of a re-export, `import tl_mod_channel as m;
  m.optout`). `all_sources(root)` takes a root, so the planted-file tests walk a `tmp_path` tree.
- Tests: 29 snippets in, 8 near misses out, flagged and let-through files (incl. testkit files that
  are not on the list), `listed` exact-or-prefix, no-stale-entry checks, planted-file tests.
- `tests/confidentiality/test_field_walk.py`: five `sys.path` blocks replaced by imports of the
  moved worlds. Rows are written, not run; collect-only checked.

## Mutation (learning: allow files, not a package, in a fence)
- Planted `tl-api/src/tl_api/zz_planted.py` (`handle_halt`) and `tl-testkit/.../channels/
  zz_planted.py` (`receive`) in the real tree: both fence tree tests fail; files removed.
- Flipped the allow test in `scan`: 14 tests fail.

Commands: `just check`; the fence, notify_content, sys.path guard, threads walk, `test_channels_*`
run directly; collect-only of the walk: 31.
