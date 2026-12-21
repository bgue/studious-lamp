# Report - P2-SITEFORMS-T2a
Branch: `p2/siteforms-t2a`   Commits: `bb17b00e3` (page, mirror, tests), `2560e6bd1` (demo legs)

## Deviations
1. Edited `dev/demos/p2_siteforms_c03_distribute.py` `leg_u3` (outside the ticket's "new leg only"), by the supervisor's course correction after the implementer's block. Cause, diagnosed on the demo world: NOT a leak. `GET /forms/my` as `pnair` holds 7 `step` rows (`ptw-hand-back` of the permits she requested or holds, P200-PTW-0001, 0005, 0007, 0009, 0018, 0021, 0022; permit `my_rows` filters hand-backs to `requested_by` or `holder` under her viewer); `lchen` holds none: `{"rows": [], "total": 0}`. Neither body holds a `distribution` row, the heading or the key. Since the check was written, S3 (permit rows), Tmyc and S8 added source rows for people with permits, so the whole-body equality premise was stale.
2. `leg_u3` now asserts: status 200 both; no `distribution` row in either body; neither body names `HEADING` or the distribution key; every row kind is `step`.
3. `leg_web_my` (implementer's) also failed: the person asked was `cbrooks`, who sent `daily-prestart` in `leg_u3`; a submission of a form code settles every distribution of that code in the shift (`my_forms._submitted_at`, by code), so no Due group reached him. It now asks `rgarcia` (not filled) and checks the heading, `<h2>Due</h2>`, `due 06:30` and `href="/web/forms/t/`. `pnair` holds permit rows, so "Nothing is due." is not hers to read; the check is no heading and no Due group.
4. Merged `p2/siteforms` (S8, T0d): no conflicts. Trailer: Sonnet 5.5 as asked.
5. `just check` red only at line 32 (`tl_schema.compat --check`, owner-held, untouched; Permit.Requested v1 break); lines 33 to 35 run by hand: exit 0.

## Commands and output
```
$ just check -> ruff, format (3679 files), pyright, generate --check, pin manifest, check-pins: green
  tl_schema.compat --check: red (owner-held)    openapi --check / --compat / check_licences: exit 0
$ just gate <ticket tests + dev/tests>           (.gate/summary.txt)
part 1: exit 0, 467 passed in 390.44s (0:06:30)
gate: PASS
$ just pins   -> part 1: exit 0, 243 passed; gate: PASS; pins: 19 entries, exit 0
  WARN hidden-sql headroom 1579 < 2500 (not this ticket's)
$ CLAUSES=3 TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
  ok pnair opens /web/forms/my (answered 200)
  ok pnair, not asked, gets no heading and no Due group
PASS clause 3: ... the phone landing page lists the pre-start for rgarcia with an Open link; pnair, not asked, gets no Due group
P2-SITEFORMS demo: all clauses passed on sqlite (3; 201 s)
```

## Pins
`MIRRORS` 68 to 69 with `list_my_forms`; mirror case `"list_my_forms": ((P,), {}, {"project": P})`; walk row `("GET", "/web/forms/my")`.

## Tests added
`test_web_forms_my.py`, 11 tests: audience sees heading, time, Open href equal to the mirror's `links.web`; non-audience gets "Nothing is due."; drafts own-only; two same-key step rows; `&amp;` in stage href; non-`/web/` link as text; `<script>` escaped; one read per page; agent closed; bad project is the 404 bytes.

Learnings: (a) `just check` halts at the first red line; run lines 33 to 35 by hand. (b) A demo check that compares whole `/forms/my` bodies goes stale whenever a form source is added; assert the leak shape (no distribution row, heading or key) instead. (c) A submission settles distributions by form code, so a later leg that reuses a person who filled the form sees no Due row.
