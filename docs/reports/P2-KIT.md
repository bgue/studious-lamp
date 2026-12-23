# P2-KIT: the module kit (increment report)

Deviations: S13, K1, LM1 and LM2 were not in the plan. E4 is proven in parts, and the last whole-suite run is of the tree before
the final merges (see Gates). Branch `p2/kit`. Owner gates are pending; nothing here is an owner approval.

A module declares its records, fields, commands, lists and pages in `schema/modules/<m>/kit.yaml` and its events in LinkML. The
kit gives it tables, commands, projections, reads, API routes, client methods, command line, agent tools, terminal and web.
Hand-written code is left for the module's real rules (`hooks.py`). Decision: ADR-0046. Grammar: `docs/build-spec/module-kit.md`.
How to start one: `tl new module NAME --kit`.

## Pieces (reports in `docs/reports/P2-KIT/`, approvals in `docs/reports/APPROVALS.md`)
| Piece | What |
|---|---|
| S1 to S4 | compiler, projector, engine, reads |
| S5, S6, S7 | API and clients, command line and agent tools, shared presentation |
| S8 | the scaffold module runs on the kit |
| S9, S10 | registers in the terminal and on the web |
| S11, S12 | conformance suite and generator; lists that repeat the schema became checks |
| K1 | what the technical register needs: reference filter, `export` and `export_word`, verbs in a module's own group |
| S13 | fixes of the security review |
| LM1, LM2 | two terminal faults the suite exposed: a log blank after an outage, a stuck connection banner |

## Exit criteria
| Id | Result |
|---|---|
| E1 | met: the compiled `_kit.py` is checked in and `just check` fails on drift |
| E2 | met: the recorded script gives the same events, rows and answers on both databases. Intended differences: a scaffold offers its actions; two references a reader may not read show nothing (S8) |
| E3 | met: 301 lines of at most 350 (before: 1,119 as counted in S8) |
| E4 | in part: a generated module runs in the API, command line, in-process client and agent list with no edits outside its package but the lines the tool prints (S11); a second register declared in a test opens in the terminal and on the web (S9, S10). A generated module in both screens and a real install were not tried; P2-REGISTER is the first |
| E5 | met in tests: hidden equals missing in reads, forms, pickers, actions and exports; the suite repeats it for each kit module |
| E6 | met: `openapi.json` would gain five register paths and seven schemas; none is removed or changed |
| E7 | met but for the owner's baselines (below) |

## Gates
- Whole suite at `3f340a1b8`: 27,052 passed, 15 skipped, 3 failed: `test_compat` and `test_openapi` (baselines only the owner
  refreshes) and `test_web_imports` (the register page imported `tl_core.kit`; fixed in `f2c15e121`, the test unchanged).
- After that LM1, LM2, the web fix, and documents and one demo line of P2-SITEFORMS were merged (`aa3a3582e`). Run again there:
  terminal, web, integration, kit and the forms terminal walk, 4,987 passed, 2 skipped. The other parts were not run again.
- Postgres: kit, scaffold and load tests; quality, forms, permits, channel; and all of `tests/confidentiality` (1,006 passed,
  3 skipped, 8 expected failures: four known older leaks on two databases, listed in `tests/confidentiality/twin_channels.py`).
  Two tests that failed in the first hour after midnight UTC were fixed.
- `just check` steps on `aa3a3582e`: clean but for `tl_schema.compat` and `openapi --check`, both owner-held.

## Security
One review of the wave: no HI, four MD, seven LO. S13 fixed nine; F6 (Q7) and F11 (Q8) are owner questions.

## Owner items (all pending)
- Gates KIT-1 to KIT-5; `just compat-update` and the openapi baseline.
- Q6 scaffold events make feed cards though the text says they do not. Q7 the old scaffold routes answer agents, the register does
  not. Q8 a reviewed list for `agent_read` and `hidden: open`. Q9 `range: Ulid` on `Scaffold.Registered.for_record_id`.

## Learnings
L-P2-KIT-1 to L-P2-KIT-3 in `docs/memory/LEARNINGS.md`.
