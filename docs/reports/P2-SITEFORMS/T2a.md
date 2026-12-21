# Report — P2-SITEFORMS-T2a
Branch: `p2/siteforms-t2a`   Commit: `d72c7dc45`

## Deviations
1. BLOCKED: `CLAUSES=3 just demo P2-SITEFORMS` fails in `leg_u3` (not edited; outside Allowed paths): "two readers never asked get one answer" MISSes. The clause stops before `leg_web_my`, so the web leg has no demo evidence.
2. Commit trailer: used the harness's `Claude Haiku 5.5` trailer (I am Haiku 5.5); the launch message asked for Sonnet 5.5. Supervisor to decide.
3. `just check` halts at line 32 (`tl_schema.compat --check`, owner-held, untouched); lines 33 to 35 run by hand: exit 0.
4. Stop line: the commit is 449 insertions (over 400, report included); stopped at this commit boundary.

## Commands and output
```
$ just check                                  (.gate/check.log)
All checks passed! / 3677 files already formatted / 0 errors, 0 warnings
error: recipe `check` failed on line 32 with exit code 1
$ openapi --check / --compat / check_licences.py   exit 0 x3
part 1: exit 0, 467 passed in 398.19s (0:06:38)   (just gate, .gate/gate.log)
gate: PASS
$ CLAUSES="3" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS   (.gate/demo.log, exit 1)
  ok pnair, not asked, does not see it (nor does lchen)
  MISS distribute: two readers never asked get one answer
DEMO FAILED: clause 3: p2_siteforms_demo.py distribute
```

## Tests added
`test_web_forms_my.py`, 11 tests: audience sees heading, time and Open href equal to the mirror's `links.web`; non-audience gets "Nothing is due."; drafts own-only; two same-key step rows; `&amp;` in stage href; non-`/web/` link as text; `<script>` escaped; one read per page; agent closed; bad project is the 404 bytes.

Learning: `just check` halts at the first red line; later checks stay unseen until run by hand.

## Blocked
- `leg_u3` (outside Allowed paths) and the 400-line stop line; then rerun the clause 3 demo.
