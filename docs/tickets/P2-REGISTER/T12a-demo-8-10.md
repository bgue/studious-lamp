# T12a demo clauses 8, 9, 10   kind: piece   review: full   base: p2/register (after T03, T05, T11 merged)
Branch `p2/register-t12a-demo`, worktree `/home/user/wt/register-t12a`. Split from T12 so that nothing here waits for S7 (Q23). Tier: as T11; clause 9 checks confidentiality.
Contract: design section 4, clauses 8 to 10. World, people and rules: `T11-demo-1-5.md`.

## Files
`dev/demos/p2_register_demo_b.py` and the clause blocks in `dev/demos/P2-REGISTER.sh`.

## Clauses (on the world of clauses 1 to 5)
8. `lhartmann` (holds `techreg.export`) runs `tl report technical-register --project P200`: one row per item; a confirmed weld shows its steps; a formula-like cell is quoted; `cbrooks` is refused with the word text. No `--type`, no NDE column (Q29).
   Speed is T03's test, not this demo (the world is small).
10. `tl techreg show` of a weld lists the inspection and test plan: `Visual inspection`, `hold`, `contractor`, `weld-visual` and no other row (`nde` has no inspection, Q21). `show` of line `PG-7101` lists the roll-up `n of 12` per step, as confirmed in this run
    (drive the confirms here: fit-up and weld on 4 welds by `lhartmann`, never the person who recorded them); the same figures on the web record page and `GET .../registers/technical-items/records/PG-7101`.
9. `SetItemClass restricted` on iso `PG-7101-02` (the design's iso numbers are not in the sample files). As `treyes` (internal; given `techreg.export` by the driver, a grant raises no clearance): the iso, its welds, their travelers, hold inspections,
   scan codes (item, traveler, inspection), feed lines, report rows and import-plan rows and counts answer exactly as ids that never existed; the line's roll-up falls by the iso's 4 welds; `CreateItem` with a hidden key answers `key not available`.
   Visible to `mokafor` or `ipetrov`, not `lhartmann` (D27: restricted is read by admin and document_controller only). The agent token is refused on every register read. **Not here:** the IWP percent (T12b).

## Compare, do not count
For each surface of clause 9, ask once with the hidden id or key and once with one that never existed; assert status, text and body are equal.

## Allowed paths
`dev/demos/p2_register_demo_b.py`, `dev/demos/P2-REGISTER.sh`, `docs/reports/P2-REGISTER/T12a.md`.
## Gates
`just check`; `just demo P2-REGISTER` with all clauses present, both backends, once, in the background.
## Mutants
None. Prove the compare bites: ask clause 9 as `mokafor` once, see `DEMO FAILED`, restore.
## Report
`docs/reports/P2-REGISTER/T12a.md`, <= 50 lines.
