# P2-VP2-T18b — demo script, clauses 6 to 8 (Models, photos, late delivery) and the driver

Status: staged (r7). Dispatch after T18a merged.
Tier: haiku
review: full
Labels: demo, tests
Depends on: T18a merged
Branch: `p2/vp2-t18b-demo-6-8`
Approver: none

## Goal
`dev/demos/P2-VP2.sh` gains clauses 6 to 8 of the plan's demo and `dev/demos/p2_vp2_demo.py` gains the driver that scripts a create "delivered days later". The release note line says plainly that the phone outbox is Phase 3 (SF-CREATE).

## Brief references (pasted, abridged; `docs/tickets/P2-VP2/README.md` "Demo")
6. **Models.** `tl model` registers a stored-mode and an external-mode model and a scope; the web Models list (`/web/p/<project>/models`) shows both, the external one with "external, access not enforced by the platform"; a restricted model is absent for a low reader and its address is the generic 404 page byte for byte; an external model cannot be classed above `internal`. (Rows come from the demo's own `tl model` calls; seed fixtures are MOD-2.)
7. **Photos.** A person uploads a JPEG through the web route (cookie and CSRF), raises a punch item (`/web/p/<project>/new/RaisePunchItem`) and an RFI (T14b is not built: say so; use only the punch form) with photos, and sees them on the record; a GIF, an SVG, a disguised file, 16 MiB and an eleventh photo are refused; the same bytes again answer the same upload id; the held bound answers 429; a hidden project is the 404 page.
8. **Late delivery (server half of offline).** A scripted create with a photo is delivered days after its Submit time: accepted inside the window; past it, refused whole as `too_late` (409), nothing written, its uploads freed; with its upload removed, refused as `upload_missing` (422); a repeat delivery with the same `Idempotency-Key` writes once. Fields: header `Idempotency-Key`, form fields `upload_ids` (up to 10) and `captured_at` (ISO-8601 with offset), window 72 hours (S9 report "Contract as built").
- Facts: upload answers 201 `{upload_id, sha256, size, media_type, repeated}`; 413 over 16 MiB; 422 `not_an_image`; 429 `rate_limited` and `held_full` with `Retry-After` (S8 report). The held bound and the rate limit are settings rows (`platform.yaml` photo rows: lower them in the demo ledger to reach 429 quickly, and say so).

## Context (read these, nothing else)
`dev/demos/P2-VP2.sh` (T18a); `dev/demos/p2_vp2_demo.py` (T18a, if it exists); `docs/reports/P2-VP2/S8.md`; `docs/reports/P2-VP2/S9.md`; `docs/reports/P2-VP2/T14.md`; `docs/reports/P2-VP2/T11.md`
may explore: `packages/tl-cli` model commands (`tl model --help`); `dev/demos/P2-PUNCH.sh` (a punch item and its listing)

## Allowed paths
- `dev/demos/P2-VP2.sh`; `dev/demos/p2_vp2_demo.py` (create or extend); `docs/reports/P2-VP2/T18b.md` (create)
Not allowed: any source, test or doc outside these.

## Acceptance
```
bash -n dev/demos/P2-VP2.sh
TL_DEMO_BACKENDS=sqlite just demo P2-VP2
```
Expected: `[sqlite] clauses 1-8 passed` and `P2-VP2 demo OK on: sqlite`; one run; paste the PASS lines of clauses 6 to 8. The Postgres run is the orchestrator's.

## Tests to add
None beyond the script; every clause prints counts and the refusal texts it saw.

## Escalation triggers
Stop and write *Blocked* if: a clause needs a route or page that is not merged (the RFI photo form is not: leave it out and say so); a refusal text differs from the S8 or S9 report (quote both); the demo takes over 6 minutes.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: T14b (RFI) stays todo behind Q16 and T14c is dropped (Q17), so clause 7 names the punch form only; if T14b merges before this runs, the dispatching round adds the RFI line to this ticket.

## Decision on the first attempt's block (orchestrator r7)
Option (a). Clause 6 checks only what is merged: `tl model` registers a stored and an external model and a scope; the list page `/web/p/<project>/models` shows both, the external one with its notice and the stored one without; a malformed or unknown project draws the same page as a project with no models (T11). Drop "a restricted model is absent", "class above internal refused" and "single-model address 404": no command writes a model class and there is no single-model page until MOD-2. The PASS line says: `restricted-model and class checks are proved by tests (T10, T11, S5), not scripted until MOD-2`. Clauses 7 and 8 go ahead as written. Do not name a model in any file.
