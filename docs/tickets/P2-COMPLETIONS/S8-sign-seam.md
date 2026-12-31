# P2-COMPLETIONS-S8 — the confirm hook: a signature states what it covers

Status: draft until P2-RT2A S7c is merged and Q43 is answered | kind: piece | tier: builder | review: full (security)
Branch: `p2/register-comp-s8` | Stop: 230 production lines. No approval is recorded.

## Goal
A traveler subject may declare `attest`. A signed step of such a traveler is confirmed or waived only with the code the
signer was shown, and the event keeps the code and its counts. No subject declares it yet, so no behaviour changes
(S9 declares it). Contract: ADR-0090 d6, amended by Q43.

## Interface (lines on `01367ed51`; re-check after S7c)
- `tl_core/modules.py:128` `TravelerSubject`: add `attest: Callable[[Connection, str, str], Mapping[str, Any]] | None = None`,
  `(conn, subject id, step key)` to `{"hash": <64 hex>, "counts": {name: int}}`. It reads at the lowest viewer itself.
- `route/commands.py:125,171`: `ConfirmStep` and `WaiveStep` gain `attest_hash: str | None`, 64 hex.
- `schema/modules/route/events.yaml`: optional `attest` (range Any, `tl:json`) on `Step.Confirmed` and `Step.Waived`.
  The key is left out when there is no attest, never null, so existing payload fixtures stay byte-identical.
- New `route/handlers/attest.py` `require_attest(conn, traveler, step, given) -> dict | None`: `None` when the step has no
  `sign` or the subject no `attest`; else compute, compare, return it. Counts are ints, at most 2 KB, else refused.
- Callers: `handlers/confirm.py:376` `handle_confirm_step` (after `check_step`, `:194`), `handlers/acts.py:140`
  `handle_waive_step` (after `check_waive`).
- `assign/handlers/confirm.py:87`: a line whose step has `sign` and whose subject declares `attest` is refused
  (`sign this step on its traveler`): an assignment confirm carries no code. Refuse before anything is written.
- The preview: `route/views.py` `StepRow` (`:80` area) gains `attest: {hash, counts} | None`, filled only by
  `traveler_detail` (`:371`), never by the list, and only for a `done` step with `sign`, a declaring subject and no
  linked hold (`linked_of`). The API model is that dataclass.
- `tl_web/templates/step_confirm.html`: hidden `code` and the counts; `pages/step_confirm.py` posts `attest_hash`.
  `route/cli.py:205` `traveler confirm` prints the counts and sends the code it read. There is no CLI or web waive.

## Rules (`route/tests/test_attest.py`, with `use_modules` and a test subject; both databases for the first four)
| Rule | Fails if |
|---|---|
| a signed step with no code is refused, nothing written | a bare confirm or waive signs |
| a code that moved is refused: `what this signature covers changed; look again` | stale code accepted |
| an `attest` that raises refuses the act, nothing written | error swallowed |
| the event holds exactly the computed hash and counts | the caller's value is stored |
| an assignment confirm of such a step is refused | the second door signs |
| a subject with no `attest`: events byte-identical to today (RT-1 fixtures) | key added as null |
| no refusal text holds a number, key or id | text echoes state |
Mutants (sentinel plus 5): compare skipped; exception swallowed; waive path not guarded; assign path not guarded;
preview filled while a hold stands.

## Allowed paths
`tl_core/modules.py`, `route/{commands,errors,views,cli}.py`, `route/handlers/{attest,confirm,acts}.py`,
`assign/{errors.py,handlers/confirm.py}`, `tl_web/pages/step_confirm.py`, its template, `schema/modules/route/events.yaml`,
`just gen` output, `docs/reference/openapi.json` (generator), route and assign tests, `docs/reports/P2-COMPLETIONS/S8.md`.
Not: `route/handlers/{step,common,create}.py`, `tools.py` of either module, viewers, any baseline or permission snapshot
(list the entries for the owner). Stop if a second surface confirms a step that this spec does not name.

## Gate and demo
`just check`; `just gate` route, assign, completions, tl-web, tl-api; `just gate-pg` route; `just demo P2-RT1`,
`P2-RT2A`, `P2-COMPLETIONS` on SQLite. Demo clause: none of its own (no behaviour change); clause 9 is S9's.
