# Report - P2-SITEFORMS-T2a
Branch `p2/siteforms-t2a`. Commits: `bb17b00e3` (page, mirror, tests), `2560e6bd1` (demo legs), review fixes in the commit after `261d56cbe`.

## Deviations
1. Edited `leg_u3` of `dev/demos/p2_siteforms_c03_distribute.py` (ticket allowed the new leg only), by the supervisor's course correction. The MISS "two readers never asked get one answer" is NOT a leak: pnair holds 7 permit hand-back `step` rows (permit `my_rows` filters to `requested_by` or `holder`), lchen `{"rows": [], "total": 0}`; no distribution row, heading or key in either. S3, Tmyc and S8 added source rows after the check was written. The check now asserts: no distribution row, neither body names the heading or key, lchen's rows are `[]` and total 0, no key of pnair's is in lchen's.
2. `leg_web_my` asked cbrooks, who sent `daily-prestart` in `leg_u3`; a submission settles every distribution of the form code in the shift. It asks rgarcia; pnair has permit rows, so the check is no heading and no `<h2>Due</h2>`.
3. Review F2: added `test_five_readers_each_see_only_the_step_rows_of_records_they_may_read` (stub source filtering by `is_hidden`; bob, ctl, boss, amy see exactly the keys of their classes; the agent is closed). Mutant (stub ignores `is_hidden`) killed. The `walk.py` reason is true.
4. Gate red on one test not in this ticket's paths: `test_web_forms_confidentiality_walk.py::test_every_forms_route_with_a_path_key_is_in_this_walk` pins the forms route set; it lacks `/web/forms/my` (this ticket) and `/web/forms/define*` (T1, already red on `p2/siteforms`). Not edited (outside Allowed paths); see Blocked.
5. `p2/siteforms` merged, no conflicts. `just check` red only at `tl_schema.compat --check` (owner-held, untouched).

## Commands and output
```
$ just check: ruff, format, pyright, generate, pin manifest, check-pins green; compat --check red (owner-held)
  openapi --check / --compat / check_licences: exit 0
$ just gate packages/tl-web/tests dev/tests          part 1: exit 1, 1 failed, 1697 passed (see Blocked)
$ just pins  -> 243 passed, PASS (WARN hidden-sql headroom 1579 < 2500, not this ticket's)
$ CLAUSES=3 TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS    
  PASS clause 3: ... pnair, not asked, gets no Due group; all clauses passed on sqlite (3; 217 s)
```

## Pins
`MIRRORS` 68 to 69 (`list_my_forms`); mirror case `"list_my_forms": ((P,), {}, {"project": P})`; walk row `("GET", "/web/forms/my")`.

## Tests added
`test_web_forms_my.py`, 12 tests: audience heading, time and Open href; non-audience "Nothing is due."; drafts own-only; two same-key step rows; `&amp;` in stage href; non-`/web/` link as text; `<script>` escaped; one read per page; agent closed; bad project is the 404 bytes; the five readers.


## Blocked
The route-set pin above needs `/web/forms/my` and the four `/web/forms/define*` paths added (orchestrator to place the edit).
