# P2-COMPLETIONS-S4a: certificate holds

## Deviations and gaps
- `gate-pg` is not green: 1368 passed, 1 failed, `quality/tests/test_calibration_block.py::
  test_the_earlier_failures_are_named_when_there_is_more_than_one[sqlite]`. This piece does not import or change what
  it tests. Its trace was overwritten by the next gate. The test alone and its whole file then passed (86 of 86, both
  adapters), and it passed in the SQLite gate. Cause not found.
- `just gate-changed` was not run (orchestrator instruction); the full suite runs on GitHub.
- `members(conn, system_id)` lost its `scope` argument: the scope is the system's own, as `members_of` takes it.
- `checks_of` gives no entry for a `system`, nor for an id that is not read (hidden or absent).
- `done` of `tags`, `current` and `category_a` is a single number (`total` is `None`); `walkdown` has no number.
  When `readable` does not hold, each check keeps its `ok` and loses every number and item.
- The walkdown also holds when its template cannot be read ("a dropped sheet or template").
- Existing tests changed because an unready subsystem is now held: a new subsystem's `mc` reads `not_ready`
  (`linked`), not `ready` (`test_create_system.py`); `test_sign_mc.py` signs a subsystem with a finished pump.
- No edit outside the allowed paths. No baseline or permission snapshot written.

## Built
- `quality/api.py`: `open_category_a`, `OpenItem`, `OpenItems`.
- `completions/holds.py` (new): `checks_of`, `blockers`; `traveler_subject.py` declares `blockers`.
- `completions/members.py`: `members_of`, `itr_routes(strict=)`, `travelers_of`, `planned`, `Planned.traveler`,
  state `no_class`.
- New workspace dependency `tl-mod-quality` (`uv.lock`). Module READMEs of completions and quality.
- Production code: 253 added lines, about 223 net, without blanks, comments and docstrings (imports counted). Stop 260.

## Open questions (not decided)
1. A dropped member traveler reads `due` only when its class has an ITR route. For a `no_route` member (a vessel with a
   hand-made traveler) it reads `no_route`, which passes, where the visible traveler would read `other_route` and hold.
2. A dropped turnover traveler of the subsystem gives no step keys, so `blockers` has no entry.
Both need a broken ledger (a missing subject row): no declared confidentiality source covers these travelers. Closing
them needs a second read of traveler ids outside the filter, which the spec does not allow.

## Gates (code at 2411f4835)
- `just check`: pass.
- `just gate` completions, quality, route: 1067 passed. `just gate tests/tools`: 357 passed.
- `just gate-pg` completions, quality: 1368 passed, 1 failed (above).
- `just pins`: 254 passed; hidden-SQL headroom 13538 bytes.

## Mutants
Sentinel (no step is ever held) killed. 5/5 killed: link count test dropped, `other_route` counted as done, `Cleared`
dropped, `complete` ignored, oldest walkdown fact used.

## Candidate learning
- A walkdown or other sheet submitted inside a "writes nothing" assertion counts as a write: make it before counting.
