# P2-FIELD report: the field channel, first slice, on two fakes

Status: built on `p2/field` (head `83c3c6a27`); whole-suite gate found 18 failures, all fixed; Postgres demo pending; merge to main waits for the owner packet. Written 2026-12-20 from `docs/tickets/P2-FIELD/STATE.md` and `docs/reports/P2-FIELD/*.md`.
Contract: ADR-0035 to ADR-0038. Plan, decisions and ticket table: `docs/tickets/P2-FIELD/README.md`. Owner packet: `docs/reports/P2-FIELD-owner-packet.md`.

## Objective
A signed-in person binds their own phone number or chat user id by a code. Then a raised punch item reaches the assignee as one fixed notice; `STOP` ends everything; `HALT <area>` suspends the area's permits after one `Y` or press; an addressed text lands in the record thread; a person may relay a thread message as text; quiet hours, caps, spend and volume limits and the kill switch hold, and whatever is not sent still shows in the web feed. No real provider, no network, no inbound route.

## What shipped
- 9 pieces (builder, full review each): S1 contract, registry and fakes' interface; S2a module `channel` (schema, 21 settings, 11 events, 5 access words); S2b six binding commands; S3 notifier (caps, quiet hours, spend, safety fan-out); S4 inbound `receive` and the thread post; S5 relay (3 commands); S6a `act_as_person`; S6b HALT plan and confirm; S7 thread `via` read model and message kind `system`.
- 20 tickets (T01, T02a, T02b, T03, T04a, T04b, T05, T06, T07a, T07b, T08 to T11, T12a, T12 to T14, T15a, T15b); all merged. T07 split in two, T12a and T15a/b added at r5 (D35). Fakes: SMS and chat, 12 provider-shaped fixtures, one conformance suite both fakes pass.
- Fixes: fx1 to fx8 and fx10 merged (fx1, fx2 from the demo drivers; fx3 to fx5 from the final security review; fx6 demo; fx7, fx8, fx10 from the whole-suite gate). No fx9 in the log.
- Surfaces: web page "My text and chat", relay switch and "Send as text" on a thread message; `tl channel bindings|status|relay`; thread text with a `(by text)` / `(by chat)` badge; demo seed section `channel`; testkit door `tl_testkit.channels.inbox` (the only caller of `receive` outside core, Q14).
- Docs: package README and AGENTS for `tl-mod-channel` and `tl_core.channels`, module doc `docs/modules/channel/README.md`, runbooks `channel-kill-switch`, `channel-hash-key`, `field-channel-prelive`.
- Demo `dev/demos/P2-FIELD.sh` (drivers `dev/demos/p2_field_world.py`, `p2_field_demo_a|b|c.py`).

## Gates
- Each piece and ticket: `just check` plus `just gate` (or `gate-pg`) on its paths; reviews in `docs/reports/P2-FIELD/`. Mutation per piece: sentinel plus up to 5 targeted mutants, no survivor reported (S2a 5/5, S4 5/5, fx3, fx4 3/3, fx5, T12, T14).
- Whole-suite gate at DONE: 7 parts red, 18 failures; every one was a hard-coded expectation or a guard, plus one demo driver. None was a product defect.

| Cause | Count | Fix |
|---|---|---|
| tl-schema expectation sets lacked the channel module (feed-policy set, DDL list, view list, generate keys, offline classes, valid-time allow-list) | 9 | fx7: sets extended; 11 channel event classes added to the valid-time allow-list on an orchestrator ruling, reversible |
| tl-tui settings tests: 21 new `channel.*` keys sort first and push `feed.*` off the screen; two snapshots; the phase-2 settings key count sum was 21 short | 4 | fx8: tests filter on the key they mean; snapshots regenerated; `P2_FIELD` term added |
| demo-project order tests said the last section is `models`; `channel` is the roster tail | 2 | fx10: assert the last two sections |
| guards: the `sys.path` guard (the walk imported test worlds by path) and the closed-source-table guard (testkit named core notify) | 2 | fx5 moved four test worlds into `tl-testkit` and listed `dev/demos` with a reason; fx2 typed the notice env as `Any` |
| demo driver: replay ids of the fake chat repeat across clause processes; day cap and live bindings carry over between clauses | 1 | fx6 (driver and its test only) |

- Final security review (`5bfa60ed5..head`, rows Sec-1 to Sec-16): 1 HI, 2 MD, all fixed with tests and mutation proofs. HI F1: STOP or START from a number shared by two accounts reached only one binding (fx3: acts on every binding at the address; START no longer undoes a web opt-out). MD F2: every HALT retold every party (fx4: one safety notice per permit per party in the window; HALT echoes capped per binding). MD: the Sec-1 fence missed the stop-work, relay and opt-out doors and the alias form (fx5). LO: no cool-off oracle across accounts (F5), lost-key warning (F7), HALT echo bounded (F8).
- Earlier review at W4: S6b one HI (sender must hold `permits.suspend`), S3 six MD, S4 three MD, S6a three MD; all fixed in the merges.
- Not run: `gate-pg` on the whole parity suite (phase exit); the confidentiality TEST RUNS (owner, 2026-12-19: pre-live checklist). The existing confidentiality parts passed on sqlite inside the whole-suite gate; the new rows in `tests/confidentiality/test_field_walk.py` are written, not run.
- Postgres ticket gates on touched paths: green except 10 `test_cli_reads.py[postgres]` failures ("not signed in"), which fail the same on the base (pre-existing).

## Demo
Clauses 1 to 10 PASS on sqlite in one full run at fx6 (about 15 minutes). fx4 (HALT dedupe) landed after that run and was reasoned against clause 4, not run. Postgres demo: pending. Run `just demo P2-FIELD` on both backends after the owner's acceptance.

## Owner decisions in force
D1 to D35 in `STATE.md`; defaults D2, D3, D6, D12, D13, D17, D23, D28, D29 stand until answered. Q8 interim: `Binding.Created` stays visible as built (account named, no number). DEFERRED rows: `docs/build-spec/DEFERRED.md`, section "P2-FIELD follow-ups" (about 40 rows).

## Deviations
- S3 about 2,600 lines and S4, S2b, S6b about 2,300 to 2,900: size caps waived by the orchestrator, one block (S3).
- `walk.py` entry and the fence allow-list edited outside ticket paths with the orchestrator's authority (T07b, S6b).
- Four channel test worlds moved to `tl-testkit` (fx5); `inbox.py` docstring still says the fence allows the whole package.

## Learnings
L-P2-FIELD-1 to L-P2-FIELD-6 in `docs/memory/LEARNINGS.md`: guard and expectation tests the ticket gate misses; `uv sync --all-packages` after a pyproject change; one ledger and replay ids across demo clauses; the whole gate length and the ok-key; allow-list globs by file; fixing a guard test.

## What remains
1. Owner acceptance (G0 lines) and the answers in the owner packet.
2. Postgres demo and one rerun of the whole gate on the final head (the ok-key reruns every part after a product change).
3. Held: provider and region, the route, verifier and listener (G8), tranche release, baseline refreshes, `P2-SCH2`, the CI plan.
