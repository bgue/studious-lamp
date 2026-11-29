# V3-FG report: P2-FORMS v3 whole-suite DONE gate

Goal: make the P2-FORMS v3 pilot's whole-suite DONE gate green.

Result: green. The per-directory resumable run covered 50 directories and finished 2026-11-29 15:12 UTC, on heads 690db44c then c2276483. Total: 19,505 passed, 0 failed, 3 skipped. tests/bench, tests/ext_demo and tests/golden collect nothing (exit 5, counted as pass). tests/perf runs separately.

Fix commits on p2/v3-fg-gate:
- b0be8383: the tl-api conformance walk is loaded by path.
- 61e37864: role-seam tests cover the quality table, forms, permits and qr. The require_generic admin call now tolerates a module state guard only. Check: a mutant of _require_user_word in tl_core/modules.py that refused the access word (scope P-NONE) failed 12 and passed 2 in tests/services/test_module_role_seams.py -k require_generic. The mutant was reverted, so a refused access word still fails the test.
- 0fc7a7f4: the webhook scenario and contract match the forms and qr events.
- d466c221: the schema generators release the SchemaView caches. Peak memory fell from over 9 GB to 2.1 GB.
- 85204885: D44. Submission.DraftSaved and DraftDiscarded were never delivered by webhook. Fixed in the dispatch filter, with tests/webhooks/test_draft_events.py.

Base-red items, fixed on their own branches and merged in. Each was red at the pilot base 316c5a02.
- V3-BR (2193ab26): four stale tl-api pins. Settings 34 to 53 (three tests); activity selects 15 to 16.
- V3-CE (82d521f8): the quality Inspection.Verified example date.

Draft history finding: after submit, DraftSaved events and draft answers were readable by non-authors through record_history, GET /events and SSE (the filter_events path). Owner decision D45 (2026-11-29): author only, before and after submit. Fixed by unit V3-FH on its own branch.

Earlier run note: tl-sim test_cli.py showed 19 failures. They pass on the pilot base and on this branch in isolation. The failures came from a disturbed run (container restart, two concurrent heavy runs), not from the pilot.

Fix round (review F1-F4): `never_delivered(row)` in dispatch.py holds the account, integration-internal and D44 draft checks; `receives` (dispatch) and `_replay` (replay, replay_between, so `tl webhook replay`) both call it. Other paths: `redrive` only re-queues existing dead deliveries (a draft never has one); `send_test` sends a synthetic ping, not an outbox row. The draft test now submits first and runs dispatch and replay, 4 cases; with DRAFT_EVENT_TYPES emptied locally all 4 fail (restored). Seams test catches ServiceError, not Exception; Inspection.Verified scenario override dropped. Webhooks, contract, parity, seams, tl-core and tl-cli webhook tests green.
