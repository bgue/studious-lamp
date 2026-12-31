# P2-RT2A T8b: demo clause 7 (preview, reconfigure with the hash, stale hash, location)

Branch: `p2/register-rt2a-t8b`   Commit: `P2-RT2A-T8b: demo clause 7 reconfigures a traveler to version 2 on the web`

## Deviations
- `just gate dev/tests` is RED: `dev/tests/test_no_cross_dir_sys_path.py` fails on `packages/tl-web/tests/test_web_reconfigure.py`
  line 41 (it loads a sibling test by path). That file is from base `094af114c` (W6a), untouched here and outside allowed paths.
  Not fixed, not skipped. See Open questions.
- Preview wording: the ticket says the preview shows step names. The page shows the added step by key (`Added: slump`) and the
  changed step by name (`Changed: Reinforcement`). The driver matches `slump`. No product code changed.
- Publish: ipetrov drafts; mokafor approves, publishes, adopts (no digest needed). `publish_and_adopt` hard-codes
  lhartmann as author, so `publish_edition` in the new driver does the same steps.
- The clause makes its own item `Reconfigure slab` and traveler (`P200-TRV-0004`), as the ticket says.
- Refusals: stale hash 409 (`! the traveler changed; preview again`); lhartmann's fresh-hash POST 403, no text.
  lhartmann sets the location (the ticket names no actor).

## Changed files
- `dev/demos/P2-RT2A.sh`: clause 7 in header, CLAUSES default and check (1 to 7), `want 7` block.
- `dev/demos/p2_rt2a_demo_c.py` (new): driver mode `reconfigure`; this report.

## Commands and output
```
$ CLAUSES=7 just demo P2-RT2A   (run per backend; both pass)
  ok mokafor's preview: slump added, Reinforcement changed; the delta hash is kept
  ok mokafor applies the kept hash: refused (409: the traveler changed; preview again), nothing written
  ok lhartmann applies a fresh hash: refused (403), nothing written
  ok mokafor previews again: Reinforcement kept, the assignment is why
  ok mokafor applies version 2: the traveler is on version 2 with the slump step
  ok lhartmann sets the location Grid C4, level 2; the traveler page shows it
PASS clause 7: traveler P200-TRV-0004 is on version 2 with the slump step; the stale hash and a fresh hash from lhartmann were refused with nothing written; the location is shown
[sqlite] clauses of 7 run in 120 s    [postgres] clauses of 7 run in 551 s

$ just demo P2-RT2A   (full run, sqlite and postgres, exit 0)
PASS clause 1: crew formed by the controller; lhartmann 403; agent member and past day refused
PASS clause 2: formwork and rebar offered to the crew; foreman accepts; ipetrov records; odoyle refused
PASS clause 3: the crew's refusals held; the outsider confirmed; earned moved on the confirm only
PASS clause 4: embeds: cbrooks declined and the step was offered again; ipetrov countered and could not answer; lhartmann accepted the new window
PASS clause 5: the start constraint held the on-the-way; cleared; the outsider confirmed; earned higher
PASS clause 6: a: missed refused before the window ended; b: missed after it, refused to the assignee and to hsato; offered again to odoyle; the old crew cannot confirm; mokafor confirms
PASS clause 7: traveler P200-TRV-0004 is on version 2 with the slump step; the stale hash and a fresh hash from lhartmann were refused with nothing written; the location is shown
P2-RT2A demo: all clauses passed on sqlite postgres (1 2 3 4 5 6 7; 749 s)

$ flock /tmp/claude-0/tl-pyright.lock just check
All checks passed!   0 errors, 0 warnings, 0 informations   generated files are up to date (1321 files)   licences ok
$ just pins
pins: 19 entries, 102 s, exit 0
$ TL_GATE_PART_CAP=7000 just gate dev/tests
part 1: exit 1, 1 failed, 474 passed in 201.35s (0:03:21)
FAILED dev/tests/test_no_cross_dir_sys_path.py::test_no_test_or_conftest_puts_another_directory_on_sys_path
gate: FAIL
```

## Tests added: none (demo only, run by `just demo`)
## Learnings (proposed)
- The preview names an added step by key and a changed step by name; demo checks should match both forms.
- `CLAUSES=7` alone on Postgres took 551 s against 120 s on SQLite.

## Open questions / Blocked
- Gate: `packages/tl-web/tests/test_web_reconfigure.py` (base `094af114c`) breaks `test_no_cross_dir_sys_path.py`. Which ticket owns the fix?
- Preview: should the added step show its name, as the brief says? No product change made.
