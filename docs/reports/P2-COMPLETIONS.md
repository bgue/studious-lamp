# P2-COMPLETIONS report: subsystems, their inspections and the completion certificate (slices 1 and 1b)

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

## Slice 1b (2026-12-31): the four things owed after slice 1
- **What a signature covered** (S8, S9): the signer sees counts and sends the code of what was shown; the traveler's history keeps both. The
  page says `no change`, or `changed since signing` for a tag, an ITR step, a check sheet or the walkdown. On a turnover traveler a
  signed step follows every step before it.
- **Withdrawal** (S10): `WithdrawCertificate`, with a reason; the signature stays in the history, and the step is recorded and signed again.
- **Redo** (S11): `RedoItrs` voids the ITR travelers of a tag, finished ones too; its old sheets do not count again. A sheet returned, voided
  or sent again holds the certificate. Refused while a signature covers the tag.
- **Report and own sheets** (T5, T6): `tl report completions`; runbook for the company's own check sheets.
- Security reviews by the stronger tier of S8 to S11, each with a re-check: no open HI or MD. Open LO rows are in `DEFERRED.md`.
- Demo clauses 9 to 13 (T7), documents (T8). Checks of the closing head: see `STATUS.md`.

Owner: Q42 to Q46 accepted 2026-12-31. PENDING: G6 (S8), G7 (S9), G8 (S10), G9 (S11), G10 (T5), `just compat-update` for
`System.CertificateWithdrawn` and the optional `attest` of `Step.Confirmed` and `Step.Waived`. Q47 to Q50 can wait.

Before a route with a second signature is used: the two rows on it in `DEFERRED.md` (S4b, S9).

## Deviations
Slice 1 became four pieces and three tickets instead of the units of the first plan. Phases, the package section, RFC, RFSU, handover, the
dossier and clause 10 (report) moved to slice 2 or the batch above. Punch items count toward the hold already, without the punch fold.

## Learnings
L-P2-COMPLETIONS-O1, L-P2-COMPLETIONS-1.
