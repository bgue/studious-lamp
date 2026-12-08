# P2-VP1: web create forms, photo slot, and the groundwork for the viewer pane

Plan: `docs/build-spec/tranche-2026-12-08.md` (v0.3, plan-checked). Design: `docs/adr/0033-viewer-host-and-fragment-contract.md`
(proposed; the owner accepted decision 8 on 2026-12-08, the rest is still proposed). Wave 1 of the tranche only.

## Objective
Give requisitions and work orders their web pages and a web create form, built the way decision 8 says: a `CREATE_UI`
table built from command models and a `/web/p/{project}/new/{command}` route pair, one builder piece plus one ticket
per form, no framework and no forms-engine create sources. Fix the `tl-api` dependency on `tl-mod-requisitions`.

## Units (wave 1)
| Id | What | Tier | Size | Notes |
|---|---|---|---|---|
| S1 | `CREATE_UI` table, the `new/{command}` route pair, CSRF and access checks, web pages for requisitions and work orders | piece, review full | 3 | Decision 8; owns `tl-web` `actions.py`, `present.py`, form templates |
| T01 | Requisition forms: labour, material, general (one ticket each after S1 is on the branch) | ticket, review full | 0.75 | Haiku-ability checklist run after S1 |
| T02 | `tl-api` lists `tl-mod-requisitions` | ticket, review lite | 0.25 | `packages/tl-api/pyproject.toml` and the lock file only |
| held | PHOTO-1a (schema slot `photo`) | piece | 0.5 | Waits for the owner's APPROVALS line and ADR-0033 decision 7 |

## Rules
Additive only, no data migration; hidden looks exactly like missing; web security rules of `docs/build-spec/tranche-2026-12-08.md`
section 5 apply (cookie plus CSRF on every unsafe route). Demo: `dev/demos/P2-VP1.sh` (a person raises a labour requisition in
the web and sees it in the log). No new schema in S1, T01 or T02.
Navigation: no nav list exists in `tl-web`; a log is reachable because its page module is in `PAGE_MODULES` (`tl_web/routers.py`) and
its page links to the log (S1 review F1). T01a to T01c add no nav line; the requisition log offers one "New ..." button per `CREATE_UI` row.
