# P2-REGISTER report: the technical register and the piping pack with a weld route (slice 1)

Status: done on `p2/register` (merge to main waits for the tranche release). Written 2026-12-30 from
`docs/tickets/P2-REGISTER/STATE.md`. Contract: ADR-0043 and ADR-0044; design
`docs/build-spec/module-designs/technical-register.md`.

## Objective
A controller publishes the piping pack, imports a line list and a weld list and makes weld travelers. A foreman records welds, someone
else confirms them, and the package earns inch-dia from confirmed steps only. A restricted isometric and all that hangs on it answer
as missing.

## What shipped
- 34 board items merged (30 builder pieces, 4 tickets), 5 abandoned: the kit serves the four planned surface tickets; sampling moved to REG-2.
- Module `techreg` on the kit: one record type `techreg.Item`, item types from an adopted package, create, revise, replace, void, set
  class; import with a map, a plan and an apply that is planned again; API, CLI, terminal and web from the declaration. Closed to agents.
- Travelers on register items, one by one or for all under an item; roll-up by step and the inspection plan on the item's page;
  a CHANGED warning when an item is revised under a live traveler.
- Earned progress from register items; one credit path for each scope item.
- `tl report technical-register`; a scan card for items; demo section of 2,000 welds.
- For every route: confirm, refuse and void a step from the web and the command line.
- For every module: lists that stay flat in the size of the ledger; patterns of packages and settings matched in bounded time.

## Checks
- `just demo P2-REGISTER`, clauses 1 to 6 and 8 to 10: pass on SQLite and Postgres (2026-12-30, merged tree). Clause 7 (sampling) is REG-2.
- Hosted run 52857458836 on `71278e8fa`: one test failed besides the known `security` job (pillow): an error type without a row in the API
  error table, fixed at `c7e4b5bee`. The next push of `p2/register` runs everything again.

## Security
- First review (2026-12-23): 2 MD, 5 LO, fixed in SX1 but one that is question Q18. Each piece with access or confidentiality in it was
  read by the stronger tier before its merge.
- Closing review: no way found to read a hidden record's name. It found patterns that could hold a server for minutes and counts that gave a hidden
  post away. The first two answers were refuted by the same reviewer; the third left one point, fixed with the reviewer's own number
  and a test at `68a4cfd10`, which the reviewer has not read. Open for the owner: Q35 (a wording and its counts).

## Owner gates
Answered: Q23, Q26, Q33, Q34. PENDING: gates A-REG-*, `class_act`, required values, the traveler class table, permission entries written by
hand, `just compat-update`, and questions Q8 to Q22, Q24, Q25, Q27 to Q32, Q35 (defaults are built). Lines in `docs/reports/APPROVALS.md`.

## Owed before first site use
1. Q34 and Q35 again: what a reader may infer about a restricted item.
2. A controller can restrict an item and then neither see nor lower it (DEFERRED, T13).
3. The check page links to no evidence: who confirms cannot open the sheet or the photos from there.
4. Until sampling exists a weld reads 100 % without radiography (Q24).

## Deviations
The units of the first plan became pieces on the kit; the register was written by hand once and ported. Import maps are files, not a
package section (D25). The full list is an export, the report a summary (Q29).

## Learnings
L-P2-REGISTER-1, L-P2-REGISTER-2.
