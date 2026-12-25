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

## Fix round 1 (review of fe0c84a76: no leak hidden, the proof has holes)
- **F1 MD** `p2_register_demo_b.py` near :692 and :731: the control ("a cleared or earlier reader sees a difference") asserts nothing. Assert that every surface
  kind tells the hidden record apart before the restriction, except a pinned, named list of kinds that never do; the list is checked both ways.
- **F2 MD** near :458 and :723: the 26 commands: assert that each hidden answer is the not-found answer (status and text), not a permission refusal, and that the
  same command before the restriction answers something else.
- **F3 LO** The RESULT line says how many of the asked surfaces told the record apart beforehand.
- **F4 LO** Report :20: say what the import plan was compared with, or add the comparison.
- **F5 LO** The agent limit's text: "agents are refused on the register's own routes; the general record routes show them unrestricted records; `tl report` has no
  agent door". The owner question is Q32.
- **Run time** 2,125 s for both databases is too long. Time each pass first. Then: re-ask as the cleared reader one record of each kind, and ask the full table of surfaces for one
  weld, one traveler and one inspection; for the others only the record by id, the lookup and the lists. Say in the report what is now asked of what.
- **Clause 5a** (`p2_register_demo.py` `web_refused`): the web now records a step with its form and photo (P2-RT2A-U5, merged into this branch). Keep the refusal of a post
  without a form; then record the fit-up of `PG-7101-01-W01` from the web page: the submission chosen from the page's own list and a photo uploaded through the page's
  upload route. Take the "web sends no evidence" limit out of the printed limits and of the T11 report. The rest of clause 5 stays as it is.
Added allowed paths: `dev/demos/p2_register_demo.py` (clause 5a and the limits), `docs/reports/P2-REGISTER/T11.md` (the limit's line).
