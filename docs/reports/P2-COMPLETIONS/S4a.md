# P2-COMPLETIONS-S4a: certificate holds

## Deviations and gaps
- After the hand-back the orchestrator wrote two changes. `blockers` raises `ModuleHookError` for a system the lowest viewer
  does not read (open question 2): it had no entry, so the step passed. `quality/tests/test_calibration_block.py`, outside
  the allowed paths, reads the site's day once in a test.
- Review round 2 (F6 MD): an item of an inspected item, or of an inspected inspection, lies further away than one step; the
  read follows the chain of subjects to its end.
- Review round 1 (F1 HI, F2 and F3 MD, F4 and F5 LO), fixed by the orchestrator: an item raised by a failed inspection of a
  traveler counts for the record it is about (the spec's fact was wrong); a sheet returned before it is recorded holds;
  `blockers` reads the systems once; Q38 is new and Q31 names "n/a". The item query starts at the items on SQLite.
- The one red test of `gate-pg` (1368 passed, 1 failed, in that file) ran over midnight in Toronto. Reproduced by moving the
  clock a day: the old test fails, the new one passes. No product code was at fault.
- `just gate-changed` was not run (orchestrator instruction); the full suite runs on GitHub.
- `members(conn, system_id)` lost its `scope` argument: the scope is the system's own, as `members_of` takes it.
- `checks_of` gives no entry for a `system`, nor for an id that is not read (hidden or absent).
- `done` of `tags`, `current` and `category_a` is a single number (`total` is `None`); `walkdown` has no number.
  When `readable` does not hold, each check keeps its `ok` and loses every number and item.
- The walkdown also holds when its template cannot be read ("a dropped sheet or template").
- Existing tests changed because an unready subsystem is now held: a new subsystem's `mc` reads `not_ready`
  (`linked`), not `ready` (`test_create_system.py`); `test_sign_mc.py` signs a subsystem with a finished pump.
- No other edit outside the allowed paths. No baseline or permission snapshot written.

## Built
- `quality/api.py`: `open_category_a`, `OpenItem`, `OpenItems`.
- `completions/holds.py` (new): `checks_of`, `blockers`; `traveler_subject.py` declares `blockers`.
- `completions/members.py`: `members_of`, `itr_routes(strict=)`, `travelers_of`, `planned`, `Planned.traveler`,
  state `no_class`.
- New workspace dependency `tl-mod-quality` (`uv.lock`). Module READMEs of completions and quality.
- Production code: 253 added lines, about 223 net, without blanks, comments and docstrings (imports counted). Stop 260.

## Limits
- A dropped member traveler on a class without an ITR route reads `no_route`, which passes; the visible one would read
  `other_route`. A traveler hides only with its tag, and a hidden tag holds, so this needs a broken ledger.
- A restricted subsystem can be signed by nobody, and a list that holds its traveler fails for the people who read it. No
  class source covers systems today; one that does must bring its own answer (`test_a_restricted_subsystem_...`).

## Gates (code at 2411f4835, before the two changes above; the later run is in APPROVALS)
- `just check`: pass.
- `just gate` completions, quality, route: 1067 passed. `just gate tests/tools`: 357 passed.
- `just gate-pg` completions, quality: 1368 passed, 1 failed (above).
- `just pins`: 254 passed; hidden-SQL headroom 13538 bytes.

## Mutants
Sentinel (no step is ever held) killed. 5/5 killed: link count test dropped, `other_route` counted as done, `Cleared`
dropped, `complete` ignored, oldest walkdown fact used.

## Candidate learning
- A walkdown or other sheet submitted inside a "writes nothing" assertion counts as a write: make it before counting.
