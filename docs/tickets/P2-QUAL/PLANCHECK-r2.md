# P2-QUAL plan check r2 (2026-12-27, by reading the code; nothing run)

Verdict: go after F1 to F6. First demo = U1a, three pieces, one ticket, one demo piece; no punch fold. `R/` = `packages/tl-modules/route/src/tl_mod_route/`.

| F | Sev | Finding | Change |
|---|---|---|---|
| F1 | HI | A failed gate inspection is a dead end: `Reinspect` plans a new inspection, the traveler keeps the old id, the step stays `failed` (`R/readiness.py:107-111`); waive and add refuse inspection steps. Weld and pour travelers have it today | NCR and CAR routes v1 use plain steps (verify = form and sign). The engine fix is piece G1 |
| F2 | HI | The NCR route printed in the design is wrong: `correct` does not wait for concurrence, `close` waits for `verify` only, `verify` can be accepted before a correction | disposition and concurrence `gate: true`; correct; verify after correct; close after correct and verify. Gate plus `after` is refused (`packages.py:466`) |
| F3 | HI | Waive passes round a sign step and the CAR block (`R/handlers/acts.py:86-124`) | waive or add on a `sign` step needs that word too; waive is refused while the blocker holds. Tests: waive disposition, waive close with an open CAR |
| F4 | HI | `ConfirmAssignment` uses `check_step`, not `ConfirmStep` (`assign/handlers/confirm.py:85`); offer and qr guards use `is_long_traveler`, false for an issue with no `about_id` | sign and blocker live in `check_step`; offer and qr refuse the subject type `quality.Issue`. Test: an issue without a subject |
| F5 | HI | No person can sign an issue step: no form for `route.step.confirm`, the web page is for assignments, the CLI only reads | commands on the issue that call the route handlers: RecordIssueStep, SignIssueStep, RefuseIssueStep, ReopenIssueStep, VoidIssue; the route word is checked in the handler (precedent P2-REGISTER D40); the doer rule stays in one place |
| F6 | HI | The kit offers no act on a record without a workflow (`offers.py:49`) and the web refuses an act not offered (`tl_web/actions.py:71`) | a hand-written `actions` hook by `issue_status` and `stage`, as `punch_actions` |
| F7 | HI | Impact fields cannot be hidden by a word: history has a class filter only (`tl_api/routes/records.py:176`) | no impact fields in this increment; later a record with its own class |
| F8 | MD | The raise form asks for raw ids | `record: [types]` pickers by key |
| F9 | MD | Kit reads are free with a `slug` | U1b shrinks; t3, t11, t13, t14, t15 and the report rows of t16 go; `propose_issue` by `propose_tool`; t5 joins t2 |
| F10 | MD | `from_issue_id`, `link_kind`, `addresses`, `escalated_from` are not needed: an issue may be the `about_id` | blocker = an open car or ncr whose `about_id` is this issue; one optional field on `TravelerSubject` |
| F11 | MD | One root and one disposition for each issue; no file or link after the raise | "one NCR for each disposition"; `AttachFile` and `AddLink` while Open; `LinkAffected` later |
| F12 | MD | Severity raised later adds an inspection never; each step needs two people; closed is final; void leaves CARs open | say so in the texts; record "ready to close", sign "close"; supplier NCR on the receipt or lot, owner = the party |
| F13 | MD | The punch fold costs most and gives least (121 files name `PunchItem`; the assignee notice is missed) | parked: U3a, U3c, U3d, t7 punch route, t8 |
| F14 | MD | Issue travelers show in the traveler log (`R/views.py:305`) | hide them there |
| F15 | LO | `itp` is a pure function in techreg `views.py:158`; `sign` is typed as an object (`packages.py:444`), the design writes a word | a ticket moves it; the sign piece changes the type, lint R004 and the RT-1 hash pin |

Security tests no plan row named: F3, F4; a proposal pending when its root turns restricted (agent and lowest reader); blocker refusal text and count under a restricted root; `AddLink` from an issue to a hidden record,
and its event in history; the evidence picker of RecordIssueStep; the full `kit_tests` on Issue (U1a runs `stored_subject` only).

## Rulings of the orchestrator (2026-12-27, owner defaults; the owner may change each)
- O1 the punch list stays its own record; the fold is decided after the owner's viewer work (ADR-0050 d5: timing). This lifts Q1's block.
- O2 an open CAR holds its NCR until the CAR is **closed**, as ADR-0050 says.
- O3 impact fields leave this increment (F7).
- O4 the issue has its own record and sign commands that call the route engine (amends the option ADR-0051 rejected).
- O5 waived steps earn no credit; a void leaves the inspections; waiving a signed step needs its sign word.
- G1 is a fault in what is built (weld and pour travelers), not only a need of the issue: it comes right after U1a, before Q3 if the files allow.

## Order
| # | Piece | Needs | Beside | Files |
|---|---|---|---|---|
| 1 | U1a issue spine | - | running | quality, route create, acts, step |
| 2 | Q1 `sign`, the blocker, the waive rule, the log filter | U1a | Q2, t2 draft | route, assign offer, qr service, `tl_schema` packages and lint, core `modules.py` |
| 3 | Q2 issue register on the kit | U1a | Q1 | quality only |
| 4 | t2 pack `co.acme.quality-routes@1.0.0`: ncr, car, their forms | Q1 for the publish test | Q1, Q2 | package data |
| 5 | G1 a gate step follows the newest reinspection | Q1 (route files) | Q2 | route, issue projector |
| 6 | Q3 issue acts, VoidIssue, the CAR blocker | Q1, Q2 | t2 | quality |
| 7 | Q4 demo on both databases; one security review U1a to Q3 | Q3, t2 | - | dev |
| 8 | tickets: `propose_issue`, issue QR card, `itp_of` move | Q4, G1 | each other | |
| 9 | U4a instruments on the kit, U4b block rule and CAL issue | Q4 | | quality |
Parked: punch fold, impact, `LinkAffected`, ITP compliance, `open_issues` (with P2-COMPLETIONS).
