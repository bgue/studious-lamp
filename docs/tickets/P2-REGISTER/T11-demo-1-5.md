# T11 demo clauses 1 to 5   kind: piece   review: full   base: p2/register (needs nothing open)
Branch `p2/register-t11-demo`, worktree `/home/user/wt/register-t11`. Tier: fails 01-tiers section 6 items 1, 4 (RT-1's drivers were 994 lines over more than 6 files).
Contract: design section 4. Precedent: `dev/demos/P2-RT1.sh`, `p2_rt1_world.py` (`World`, `Api`, `issue_code`), `p2_rt1_demo_b.py:93-140` (publish a form template and a checklist).

## Files
`dev/demos/P2-REGISTER.sh` (`just demo P2-REGISTER`; `CLAUSES`, both backends), `dev/demos/p2_register_world.py`, `dev/demos/p2_register_demo.py`. T12a and T12b add their own driver file and their clause blocks in the `.sh`.
Seed P200 with the fewest generator sections the driver needs, **without** section `techreg` (its 2,000 welds would show as `removed` in every weld plan: `docs/reports/P2-REGISTER/T02b.md`).
People: `mokafor` (admin), `lhartmann` (grants by the driver: `techreg`, `route`, `quality` controller), `cbrooks` (foreman: `techreg.view`, records steps), `hsato` (quality inspector), `treyes`, an agent token.

## Run order: 1, 2, 4, 3, 5 (the revision must find travelers). `CLAUSES` keeps the design's numbers
1. `co.acme.techreg.piping@1.0.0` (`dev/seed/demo_project/data/`) publishes and P200 adopts it; an unknown parent type, a route key not built (`labour`) and a property set not in the package are refused with their fixed texts.
2. `tl techreg import` with `dev/seed/legacy/p200-{line-list,iso-list,weld-list-rev-c}.csv` and `dev/seed/templates/register-piping-{lines,isos,welds}.yaml`: new 6, 15, 60; a second plan says unchanged. `tl techreg list --filter item_type=piping.weld --filter parent_key=PG-7101-01` lists 4.
4. Publish the forms (`weld-fitup-record`, `weld-record`, `nde-report-record`) and checklist `weld-visual`; adopt `@1.1.0` with the impact digest. `CreateTravelers` under line `PG-7101` (12 welds) and under `ST-7301` (at most 15: cap, S4c);
   each has its visual hold inspection, linked; a second traveler on a weld is refused. **Not here:** the `scope item takes credit another way` refusal (T12b, needs S7).
3. Rev D (`...-rev-d.csv`, `--skip-invalid`): `new=3 changed=3 unchanged=56 removed=1 invalid=1` (`test_sample_lists.py`). `ST-7301-02-W03` shows rev D with before and after, its traveler row unchanged, listed by `tl techreg reconfiguration`; `PG-7101-01-W02` (size only) is not.
5. `cbrooks` records fit-up and weld on one weld from the web traveler page, with form evidence by `form_code`; on `ST-7301-02-W03`'s traveler `pwht` is not ready until `hsato` records and verifies the visual hold.
   A scan code issued on the item opens the status card (`ACTIVE`; `CHANGED - check before work` on the flagged weld) with the link to the record page. The card records nothing (Q30).

## Rules
Each clause ends in `PASS clause N: <what was checked>` printed only after the check. Assert figures and texts, never only an exit code. A clause that needs product code that is missing: stop and report it; no fix here.
No module internals in the driver where the CLI or API says the same; no `dev.seed` import.

## Allowed paths
The three demo files above, `docs/reports/P2-REGISTER/T11.md`. If `justfile` or a demo list needs a line, list it.
## Gates
`just check`; `just demo P2-REGISTER` with `CLAUSES="1 2 3 4 5"` on `TL_DEMO_BACKENDS="sqlite postgres"`, once, run in the background and not polled.
## Mutants
None (a driver). Prove one check bites: change one expected count, see `DEMO FAILED`, restore.
## Report
`docs/reports/P2-REGISTER/T11.md`, <= 50 lines.

## Round 2: clause 5 as slice 1 can show it (wins over clause 5 above; starts when P2-QUAL-U0b is in `p2/register`)
The web takes no form evidence yet (P2-RT1 D32, DEFERRED for RT-2a) and no reconfigure command exists (RT-2a). Neither is
hidden in the demo: the script prints both as known limits, one line each, and clause 5 then passes on this text:
5. a. `cbrooks` sends fit-up of `PG-7101-01-W01` from the web page: refused with the evidence text, nothing written.
   b. `cbrooks` records fit-up and weld through the command route with form evidence by `form_code`; a quality inspector
      confirms; the web page then shows both as confirmed.
   c. `ST-7301-02-W03` (flagged by rev D, no work confirmed): a controller voids its traveler with a reason
      (`VoidTraveler`) and makes a new one; the new one has the step `pwht`, the old one had not. `pwht` is not ready
      until the visual hold is recorded by `hsato` (own verify refused, 403) and verified by `lhartmann`.
   d. The flagged weld's card says `CHANGED - check before work` before c. What it says after c is asserted as the
      product gives it, and named in the report (does a new traveler clear the flag?).
   e. The scan card checks stay as built.
Deviations 2 to 4 of round 1 are accepted. The demo must end `PASS` for clauses 1 to 5 on both databases, exit 0.
