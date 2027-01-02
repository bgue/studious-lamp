# P2-READY report: wrong answers fixed before first site use

Written 2027-01-02 from `docs/tickets/P2-READY/STATE.md`. One piece (`S10`) is built and held for the owner.
Merge to main waits for the tranche release.

## Objective
No screen or read gives a wrong answer, tells a reader about a record they may not see, or stops a person with a fault.

## What shipped
17 of 18 units are merged into `p2/register`, none abandoned.
| Unit | Result |
|---|---|
| S1, T1 | A permit past its time reads Lapsed in the record reads, search, the terminal, the command line and for agents |
| S2 | A feed card shows, counts and names only what its reader may read |
| S3, T3, T5 | A typed record id is refused in free text; a null character answers 422; form answers print no stored id |
| S4, S9 | The check page links the sheets and photos of a step; every cited sheet must stand at the confirmation |
| S5 | The impact report counts the travelers a route change touches |
| S6, S11 | A failed calibration is always recorded and blocks the instrument; who could not read an item may not restrict it |
| S7, S8 | Links of hidden posts and the first text of an edited post stay hidden; webhooks on restricted records go out thin |
| S12 | A week outcome tells nothing of a hidden package; the proposals list cuts after the filter; `/status` offers no states for a permit; today's evidence trail reads Lapsed |
| S13 | The blockers of a system, the walkdown and the signature ask every cited check sheet, also after the confirmation |
| T2 | "Done on" on every step form |
| T4 | Demo, runbooks, deferred rows |
| **S10, held** | A card is withheld when its event names a record the reader may not read (`p2/register-ready-s10`) |

## Gates of the owner
- G1 (lines in `tl_core/modules.py`) and the edits of four protected test files: **approved**, merged as shown.
- **Open:** one entry in `tests/confidentiality/twin_channels.py` for S10; exact lines in its report, row in ADR-0103.
- ADR-0102 is `proposed`. The wording of the feed's `event_count` field is open.

## Security
One review per security piece, then one of the whole range (`b78c5ab05..e1b447b84`), then one of S10 and S11, then one of
S12 and S13 (no leak; its findings are fixed or answered in their reports).
| Finding of the range review | Result |
|---|---|
| F1: a card could show an event that names a hidden record | S10, held |
| F2 MD: an instrument whose title holds a record id could not be failed | fixed (S11) |
| F3 MD, F4 LO: a null character in an inbound address or readiness number answered 500 on Postgres | fixed (S11) |
| F5 to F8 LO | F5 kept (ADR-0103 row 23), the others fixed |

## Checks
- Hosted full runs on both databases: 53253797197 at e1b447b84 and 53260534138 at 5c40b8b1c, both green;
  53284867963 at bd7001dfa (S12 and S13 together), green.
- S10 merged with today's branch (a438552da): run 53266797731 fails only in `test_twin_walk`, for two readers.
  With the entry tried in memory that test passes on both databases.
- Demo `dev/demos/P2-READY.sh` at a438552da: 6 clauses PASS on SQLite and Postgres.
- 18 older demos at acdc7775e, SQLite: 17 pass. P2-WEB-A clause 4 failed because it ran at night; the demo is fixed
  and clause 4 passes.
- After S12 and S13 (15cd42e9e), SQLite: demos P2-READY, P2-COMPLETIONS, P2-WEB-B, P2-PUNCH and P2-SITEFORMS pass.

## After the upgrade
`just rebuild-projections feed` once, before the services start (`docs/runbooks/rebuild-projections.md`); again with S10.

## Still owed before first site use (`docs/build-spec/DEFERRED.md`)
- A web act in a project that does not exist is carried out.
- The web and terminal send no instruments with an inspection result, so the calibration block misses those results.
- With two quality packages in force no calibration issue can be raised.
- Other text an agent proposes takes line breaks and text-direction characters.
- Missing comforts: offline draft of an issue, pickers for people, certificates and instruments, one polish round.
- Owner: may a hidden event still move or split a visible card; the two hints of Q34, asked again.

Before agents get a first site: what an agent reads of issues, sent forms and register items; agent names in logs and feed.
Before a claim uses a trail with permits: the trail of a past day reads a permit as its events left it.

## Learnings
L-P2-READY-1 to L-P2-READY-5.
