# P2-SITEFORMS: site forms, defined on one side and completed in the field (increment report)

Deviations: the plan had seven builder pieces and twelve ran (S1 to S9, S7b, S10, S11); T2b went into S9; the line of
demo clause 10 at the spend cap (`form.capped`) is not built; the ADR amendment lines and the `AGENTS.md` row are still owner items.
Branch `p2/siteforms`. Owner gates are pending; nothing here is an owner approval. S12 was built after the close, on `p2/kit`.

## Units (merge commits on `p2/siteforms`; approvals in `docs/reports/APPROVALS.md`; reports in `docs/reports/P2-SITEFORMS/`)
| Unit | What | Merge |
|---|---|---|
| S1 | format 3, numbering code, message check, package forms | `8a5592898` |
| S2, Trp | permit kinds as package data; `permit_type` to `permit_kind` | `11c6c91e5`, `23e95d4aa` |
| S3 | permit stage forms, sign-on | `ac06aa96c` |
| S4, Tmyc, S8 | distributions, numbering, my forms, source rows, route step rows | `a42593767`, `d880c0491`, `58708a649` |
| S5, S6, S7, S7b | keyed confirm, fill by message, review and send, link and due notice | `a67ad7030`, `7e5dae36e`, `4efdfbb7d`, `a65bf6fd5` |
| S9 | fill page: stage forms, subjects, signatures | `c6cce8f09` |
| S10, S11 | security fixes: stop wins over a form; a stage form is not a general form | `d9508e661`, `ce03de8b5` |
| T0, T0b, T0c, T0d | demo, seed, drivers | `e11363c16`, `33aca3c31`, `39ef054aa`, `f9ba13927` |
| T1, T2a, T3 | web define page, web my forms, CLI verbs | `38198f750`, `11a66937a`, `b8c6655c8` |
| BASEFIX, WHOLEFIX | reds on the integration branch and in the whole suite | `a91e13246`, `a3b9ee8a4` |
| T7 | this report, module docs, runbooks, DEFERRED rows | this branch |

## What exists
- Define: format 3 templates on `/web/forms/define` (JSON) or `tl form publish` (YAML or JSON); package forms.
- Permit kinds are data: six shipped kinds plus `roof_access`; stage forms for request, issue, sign-on and hand-back.
- Distribute to an audience; `my forms` on web, API and CLI; numbering per form; signatures and subjects on the web.
- By message: list, fill, review, confirm by code or press, save, drop. It runs in tests and demos only: no server
  process receives messages, `forms.message.enabled` is off, and no scheduler runs the due notice.

## Demo and security
- `dev/demos/P2-SITEFORMS.sh`: all ten clauses passed on SQLite and on Postgres (2026-12-23).
- Wave security review 2026-12-22 over all Sec rows: one HI, five MD, three LO; fixed by S10 and S11.
- Confidentiality walk rows for forms are written; the pre-live runs are not done.

## Known limits (rows in `docs/build-spec/DEFERRED.md`)
| Id | Limit |
|---|---|
| Q17 | closed by S12 for forms, permit shifts and notices; other "today" uses are UTC (list in `P2-SITEFORMS/S12.md`), among them a night shift permit that ends at midnight and permit readiness |
| S10 F12, Q15 | with a reply window under 24 h a late `Y` can be read as with no stop-work |
| S11 F5 | a public intake code can be issued for a template that carries a stage code |
| Q12, N1 | request and hand-back are accepted without the form the kind names |
| Q13, N3 | END, CANCEL, QUIT, LEAVE, ARRET as the first word of an answer opt the person out; the prompt names STOP only |
| Q14 | an opt-out word over a waiting stop-work sends two messages |
| no scheduler | due notices are sent only when something calls `run_due` |
| Sec-14 | a fill held by the spend cap or kill switch stays silent (`form.capped` not built) |
| S7c | the due notice's link points at a record page that does not exist |
| pack | only `ptw-hot-work-request` lists `message`; `FILL` still opens the sign-on and hand-back forms, which list `web` |
| holder | my forms offers hand-back to the named holder; the command takes the requester or a controller |

## Owner items (all pending)
- Gates G1, G2, G2b, G3, G3b, G3c, G4a (named human reviewer), G4b and G5; each unit report lists its items.
- `just compat-update` (the S2 `Permit.Requested` break and the additive baselines): `just check` is red only there.
- ADR amendment lines the plan (F18) names; none is in the ADRs. Proposed text:
  - ADR-0031 decision 3: "Amended by ADR-0080: format 3 adds the question kinds `record`, `signature` and `time`."
  - ADR-0037 decision 2: "Amended by ADR-0080: `FORMS`, `FILL`, `BACK`, `SKIP`, `SAVE` and `YES <code>` drive a form fill."
  - ADR-0037 decision 5: "Amended by ADR-0080: the keyed code also confirms one form plan."
  - ADR-0038 decision 1: "Amended by ADR-0080: a form prompt is a fixed template class whose variables are published question text."
- G5, the root `AGENTS.md` "Where things go" row. Proposed text:
  `| Site forms and permit kinds (P2-SITEFORMS: format 3, package forms, distributions, my forms, permit stage forms, fill by text or chat; ADR-0080, ADR-0081; runbook docs/runbooks/forms.md; demo dev/demos/P2-SITEFORMS.sh) | packages/tl-modules/forms/, permits/, channel/; packages/tl-core/src/tl_core/forms/, channels/formfill/, channels/formplan/; web packages/tl-web/src/tl_web/pages/forms*.py; packs schema/fixtures/packages/co.throughline.{permits,site-forms}@1.0.0.yaml |`

## Gates at DONE
S1 to S11 were gated in the combined tree with P2-KIT (`docs/reports/P2-KIT.md`, Gates): whole suite 27,052 passed, 3 failed, none
from this increment but the owner's `test_compat`. Postgres: forms and permits 1,708 passed; channel 405 passed, 1 skipped;
`tests/confidentiality` 1,006 passed. `p2/siteforms` is not pushed until the owner runs `just compat-update`.

## Learnings
L-P2-SITEFORMS-1 (in `docs/memory/LEARNINGS.md`): a pinned count hides which entry is new; run the whole suite at each
checkpoint. Candidate from T7: none.
