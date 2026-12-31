# T10b docs: reconfigure, location, due list and agents in the runbook

kind: ticket | tier: haiku | review: lite | Status: draft (after S7b) | Branch `p2/register-rt2a-t10b`
Size about 60 lines of text

## Goal
A controller finds in `docs/runbooks/route-and-assign.md` how to move a traveler to a new route version, set its location, find the ones that are
behind, and what an agent may read and propose.

## Content (each fact checked against the code named)
| Section | Facts | From |
|---|---|---|
| Move a traveler to a new route version | web page, `tl traveler preview`, `reconfigure`; word `route.traveler.reconfigure`; what is kept and why; the hash of what was shown; Open or In progress only; not for issues, systems or long travelers | `route/handlers/reconfigure.py`, `reconfigure_reads.py`, `cli.py`, `tl_web/pages/step_confirm.py` |
| Travelers that are behind | web list, `tl traveler due`; the three words of why | same |
| Where a traveler is | web form, `tl traveler location`; 40 characters, one line | `handlers/acts.py` |
| What an agent reads and proposes | four reads and crews; closed: preview, due, my-work, travelers of issues; four proposals, accepted by a person who then counts as the doer | `route/tools.py`, `assign/tools.py`, `S7a.md`, `S7b.md` |
| Refusal texts | one row per new fixed text in the table "When you are refused" | `route/errors.py` |

Also: `docs/runbooks/proposal-review-queue.md` gains the four proposals if it lists tools; the READMEs of route and assign, *Surfaces*, name the web
pages, verbs and tools of the round.
## Allowed paths
The three runbook and README files above, `packages/tl-modules/{route,assign}/README.md`, report `docs/reports/P2-RT2A/T10b.md`.
## Acceptance
Every command shown is run once on a demo ledger; `just check`; `just gate dev/tests`.
