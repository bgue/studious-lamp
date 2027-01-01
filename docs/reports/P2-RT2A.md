# P2-RT2A report: crews, more assignment states, reconfigured travelers, agent proposals

Written 2027-01-01 from `docs/tickets/P2-RT2A/STATE.md`. Contract: ADR-0070 (accepted 2026-12-30 with the owner's 12 defaults).
Merge to main waits for the tranche release.

## Objective
A crew takes work as one, and nobody who was in it signs that work. Work can be declined, countered, reported on the way, on site or
missed, and offered again. A running traveler moves to a changed route without losing what was done. Agents read and propose; people decide.

## What shipped
34 board items: 20 pieces and 14 tickets, none abandoned. All but S8b are merged into `p2/register`.
| Slice | Result |
|---|---|
| Web evidence, photo window (U5, S9) | The traveler page records a step with its form and photos; a step may be dated up to 7 days back with one's own photo |
| 1 Crews (S1 to S3, T1, T2, T7) | `assign.Crew`; an assignment names a crew; whoever was in it on a day of the work, accepted it or did it never signs. Step guards refuse when a guard fails or is missing |
| 2 States (S4, S5, S10, T3a, T3b, T5, T6, T9) | Declined, countered, on the way, on site, missed, cancel, offer again; the web shows each reader the acts they may use |
| 3 Reconfigure (S6a, S6b, T8a, T8b, W6a to W6d) | Preview, apply with the hash that was shown, due list, location; web and command line; route changes are graded at publishing |
| 4 Agents (S7a to S7c, T10a to T10c) | Agents read travelers, assignments and crews at the lowest class and may propose four commands; a person accepts and is the actor |
| Closing fixes (S11, S12) | A step record is refused when its route changed since it was read; every proposal says what the program will do before the agent's words, names whole or refused (the models tool waits for the viewer work) |
| 5 Adoption (S8a, S8b) | S8a merged: the demo project adopts its route package. S8b: `CreateTraveler` takes the package by name, in the version the project has in force |

## Owner gates, all PENDING (lines in `docs/reports/APPROVALS.md`)
- G2 step guard group and read-only helper (S1); G1 crew schema, `CRW`, word `assign.crew.manage` (S2); G1b crew as assignee (S3), states and events (S4, S5).
- S5 `SCANNED_STREAM_TYPES` gains `assign.Assignment`. The amended text of ADR-0070 decision 2.
- S6a event and word `route.traveler.reconfigure`; S6b event, two GET routes closed to agents, twin walk counts; G5 route package 1.1.0 (T8a).
- G3 agent rows, tools and `tests/confidentiality` edits (S7a to S7c). G4 photo window (S9).
- **G6 the adoption break (S8b): not merged before the owner's yes.** The rule itself is default 9, accepted 2026-12-30.
- G7 the security reviews below. T6 access words page and its proposed `AGENTS.md` row.
- Hand-written entries of `dev/permissions.snapshot.json`: the crew, assignment, reconfigure and location commands and four proposable rows.
- `just compat-update`: five `Crew.*`, `Assignment.Declined`, `Countered`, `CounterAnswered`, `OnTheWay`, `OnSite`, `Missed`,
  `Traveler.Reconfigured`, `Traveler.LocationSet` (new, v1); `Assignment.Offered` gains `crew` and `reassigned_from`; optional `day` on
  `Assignment.Accepted`, `Done`, `Cancelled`.

## Owner questions, the default is built
Q13 cancel done work (yes). Q14 the free crew screens (keep). Q15 a declined or withdrawn offer bars from signing (yes; one switch,
`WITHDRAWN_OFFER_BARS`). Q16 a start blocker also stops "on site" (no). Q19 a finished traveler stays flagged (yes). Q20 a step ever
offered is not removed (yes). Q21 earned percent may drop (yes). Q22 on the way before the window (yes). Q23 an agent proposes a
reconfigure (no). Q24 reconfigure on a package the project stopped using (yes).

## Deferred
Rows under "P2-RT2A follow-ups" in `docs/build-spec/DEFERRED.md`. By plan: `propose_reconfigure`, web pages to waive or hold, a
subcontractor as assignee, reliability figures, the offline half of the photo window. Before first site use: "Done on" for every step; the
impact report counts no travelers for a changed route. Before agents get a first site: the two rows on core agent text and reads.

## Security
- Each piece with access or confidentiality in it was read by the stronger tier; every HI and MD was fixed and checked again.
- Slices 1 and 2 as a whole, to 3ac1d1612: 2 MD, 3 LO, all fixed, re-check pass (`docs/reports/P2-RT2A/SLICE2-SECURITY.md`).
- Closing read of the whole increment, to f261dbe77: 2 MD, 3 LO. A step could be recorded against a route that had changed since it was
  read; an agent's summary could stand in place of what the program would do; the preview left out some changes; web guards. Fixed in S11;
  its re-check gave 1 MD (a quantity without its unit) and 5 LO, fixed; second re-check at 30a8ff53e: pass.
- Left to the owner: Q25, an agent sees unrestricted travelers of technical register items although the register is closed to it (kept).
- S12: 3 MD (names and a chat command could be cut, progress could not be split), 5 LO, all fixed; re-check at 2ff59d81e: pass, 3 LO, fixed
  by the orchestrator.

## Checks
| Check | Result |
|---|---|
| Hosted full run on `p2/register` at 4bca91081 (53083195743) | every job green but `security`: the known pillow CVE-2026-137940, an owner decision |
| Hosted full run of S8b at 350f8ef83 (53059630081) | green |
| `just check`, `just pins` at the merge of S11 | pass |
| Demo P2-RT2A, 9 clauses, sqlite and postgres | PASS at d0a6c66c6; S8b at 350f8ef83 |
| Demos P2-RT1, P2-REGISTER, P2-QUAL (5d79070c0), P2-COMPLETIONS (d0a6c66c6) | PASS on both databases |
| Hosted full run of S12 at 2ff59d81e (53115997185) | green; the three LO fixes after it: tests of the touched files on both databases |
| Demos that file proposals, at a4fd011fd, sqlite | P0-I6, P0-I6-B, P2-I4, P2-FORMS, P2-SITEFORMS, P2-PUNCH, P2-INSP, P2-REQ1, P2-QUAL, P2-COMPLETIONS, P2-RT2A PASS |

## Deviations
The first plan's units, stubs and file-order table were replaced by the re-plan of 2026-12-30. S7 and S8 were split, S7c and T10c added, T9
written by the orchestrator. S8b was built last (D26), after the completions pieces that use the same files.

## Learnings
L-P2-RT2A-1 (a new required form field, and who else posts that form), L-P2-RT2A-2 (an internal caller hands over what it planned with).
