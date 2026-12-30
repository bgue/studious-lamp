# P2-COMPLETIONS report: subsystems, their inspections and the completion certificate (slice 1)

Status: done on `p2/register` (merge to main waits for the tranche release). Written 2026-12-30 from
`docs/tickets/P2-COMPLETIONS/STATE.md`. Contract: ADR-0090 with its amendments of 2026-12-30.

## Objective
A project splits into systems and subsystems. Tags join a subsystem, the route of each tag's class gives it its inspections (ITRs), and
the subsystem's certificate is a signed step on its own turnover traveler. The certificate is held until every inspection is
confirmed, no category A item is open and the walkdown passed. Who recorded a step, or filled in its sheet, never confirms it.

## What shipped
- 12 board items (8 builder pieces, two of them fixes after the wave review; 4 tickets), all merged, none abandoned.
- Module `completions` on the kit: one record type, four commands (`CreateSystem`, `AssignMembers`, `RemoveMembers`, `GenerateItrs`), one
  event of its own; API, CLI, terminal, web and MCP from the declaration.
- The subsystem page: its tags, what holds the certificate, who signed.
- Agent tools `propose_system` and `propose_members`; a person accepts. No tool records, signs, generates or removes.
- Demo package `co.acme.completions@1.0.0`: five inspection routes, sample check sheets and `subsystem-turnover`.
- For every route: the author of a check sheet counts as a doer; a sheet returned, voided or sent again after the record is not
  confirmed; a tag's step takes only a sheet about that tag.
- For quality: only a controller takes a punch item or a deficiency out of category A.

## Checks
- Full hosted run 52751502837 on `8baaa2aec`: every job passed. What came after is documents and one moved comment; the push of
  `p2/register` runs everything again.
- `just check`, `just pins`: pass. Demo `just demo P2-COMPLETIONS`, eight clauses: pass on SQLite and Postgres (2026-12-30).
- Mutants: each piece ran a sentinel and its targeted ones; no survivor.

## Security
- The stronger tier read each piece with access or confidentiality in it, then the whole: F1 to F4 MD, F5 to F8 LO, nothing leaked. Fixed in
  S6 and S7; F6 is a wording the owner accepted (Q21).
- The review of S6 found one MD (a sheet sent again passed) and one LO; both fixed; the re-check passed. No open HI or MD.

## Owner gates
Answered 2026-12-30: questions Q19 to Q41 (defaults accepted) and G4 (ADR-0090 lines). PENDING: G1 (link source `module`, evidence author),
G2 (schema, record type, three access words, MCP allow lines, hand-written permission entries), G3 (words of screens and refusals), G5
(the `AGENTS.md` row quoted in T3's report), `just compat-update` for `System.Created`. Lines in `docs/reports/APPROVALS.md`.

## Owed before first site use
1. A frozen record of what a signature covered, with `tl report completions` (Q19).
2. Withdrawing a signed certificate (Q32).
3. Redoing the inspections of a tag whose class or route changed (Q38), and with it a hold for a sheet voided after the confirm (Q41).
4. The company's own check sheets in place of the samples (Q27).

## Deviations
Slice 1 became four pieces and three tickets instead of the units of the first plan. Phases, the package section, RFC, RFSU, handover, the
dossier and clause 10 (report) moved to slice 2 or the batch above. Punch items count toward the hold already, without the punch fold.

## Learnings
L-P2-COMPLETIONS-O1, L-P2-COMPLETIONS-1.
