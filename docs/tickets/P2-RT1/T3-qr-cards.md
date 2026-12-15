# P2-RT1-T3 — QR scan cards for a traveler and an assignment

Status: staged (r1 2026-12-15; the section 6 check runs in the round that dispatches it, once its interface is in the tree)
Tier: haiku
Kind: ticket
Review: full
Labels: qr, module
Depends on: S4 merged (T1 for the page the card links to)
Branch: `p2/rt1-t3-qr-cards`
Worktree: `/home/user/wt/rt1-t3`

## Haiku-ability check (`01-tiers.md` section 6), r1 pre-check
Items 2 (interfaces in the repo) and 3 (a test or acceptance commands) are open until the pieces named under *Depends on* merge; item 6 holds only if no new interface is needed. The dispatching round pastes the interfaces verbatim, commits the provided test or stub, and marks this file `ready`. Until then it is not dispatched.

## Goal
Scanning a label on a traveler or an assignment shows a card: the next ready step (traveler) or the lines and window (assignment) and one action link into the web page of T1 or T2; the card carries no state on the label itself (ADR-0030 d8) and answers as a missing code for a reader who may not read the target. Two `ScanCardProvider` entry points.

## Interfaces
Pasted at the check: `ScanCardProvider` and `SCAN_CARD_ENTRY_POINT` from `tl_core/qr/types.py`; the provider of `tl_mod_quality.scan_card` as the model; `next_ready_step`, `traveler_detail`, `assignment_detail` from the S4 report.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-core/src/tl_core/qr/{types.py,registry.py}`, `packages/tl-modules/quality/src/tl_mod_quality/scan_card.py` and its test, `packages/tl-modules/qr/` README, the S4 report.

## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/scan_card.py`, `packages/tl-modules/assign/src/tl_mod_assign/scan_card.py` (create), both `pyproject.toml` (one entry point each), `uv.lock`, tests `packages/tl-modules/route/tests/test_scan_card.py` and `packages/tl-modules/assign/tests/test_scan_card.py` (with the walk row), `docs/reports/P2-RT1/T3.md`; the QR provider-count pin if one exists (list it).

## Tests to add
The card for each state of the traveler (next step ready, none ready, all confirmed); no label text holds a state; a hidden target answers exactly as a missing code; a card never names an account other than the reader.

## Gates and approvals
No new route (the scan route exists); the provider entry points are the only registration.

## Acceptance
```
just check
just gate <the test paths named above and the packages the diff touches>
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T3: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T3.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12: update it, keep an old-form counterpart where the old form remains, list it); the page or command needs a word, route or client interface not named here; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
