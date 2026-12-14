# Report — P2-MOD3-M3T4B (ticket T4b, plan id M4b-d)

Branch: `p2/mod3-t4b-punch-rfi-inspection`   Commit(s): see the commit on this branch (final sha in the return)

## Deviations
Test fixture only: the ticket test "a reader of the model but not of the scope" is built on a restricted scope record (a stored scope on a restricted document of its own, made with the documents module's `RegisterDocument`), per the ruling on reading (b) of the former Blocked question (S3, ADR-0033 d3: a scope title shows only if that scope row is readable; a restricted LINKED IWP hides the link, not the scope title). A second test pins that case. `create.py` and S3's prefill are unchanged, and the prefill agrees with its own tests. The harness named the report `M3T4B.md`; the ticket names `T4b.md`, which I followed. The inspection tests grant `sue` the awp superuser role so the awp seed can run.

## Changed files
- `packages/tl-tui/src/tl_tui/create_ui.py` — `build_inspection`, the `("PlanInspection", "")` row, `prefill` on the punch row (`area`: `location_text`); import of `PlanInspection`.
- `packages/tl-tui/tests/test_create_ui.py` — the row in `EXPECTED_ROWS` and `VALID_ANSWERS`; `test_only_the_punch_inspection_and_requisition_rows_carry_a_prefill`.
- `packages/tl-web/tests/test_web_create_fragment_rows.py` (new) — punch and RFI fragment tests.
- `packages/tl-web/tests/test_web_create_inspection.py` (new) — inspection form and submit tests.
- `docs/reports/P2-MOD3/T4b.md` (new) — this report.

## Commands and output
```
$ just check
3363 files already formatted / All checks passed! / 0 errors, 0 warnings / licences ok / EXIT 0
$ just gate <the 7 listed files> | tee .gate/summary.txt
part 1: exit 0, 112 passed in 147.18s (0:02:27)
gate: no memory cap (systemd-run unavailable)
gate: PASS
```
Punch `area` prefill: filled with `Plant Hall / Level 2` (model title, scope title) for a readable scope; `Plant Hall` alone when the scope record is restricted for the reader; `Plant Hall / Level 2` with no link when only the linked IWP is restricted. `subject_id` and the other punch fields are not prefilled.

## Tests added
- `test_web_create_fragment_rows.py` — punch form prefill (model and scope titles); a restricted scope gives the model title alone; a readable scope on a restricted IWP gives both titles and no link; punch with one photo writes record, xref, Viewpoint, photo in one unit; `upload_missing` (422) and `too_late` (409) refuse the whole punch create with `X-Refusal-Reason`; RFI form has no prefill; RFI fragment submit writes xref and Viewpoint; hidden and missing model answer alike on punch and RFI, form and submit.
- `test_web_create_inspection.py` — offers IWPs and CWPs readable, prefilled IWP selected; CWA link leaves the field empty; hidden IWP not offered, submit naming it refused and nothing written; fragment submit plans the inspection (`P123-INS-...`) with xref and Viewpoint; `PlanInspection` not in the Models `offline_drafts`; five readers (uma, bob, rob, vera, sue) see byte-equal pages for hidden vs missing model; bot gets 401.

## Learnings (proposed)
- The awp seed (`tl_testkit.awp.awp_world.World.seed`) writes as `sue` for the awp module; a requisitions world's `sue` has only the requisitions superuser grant, so the seed fails with `DefineWbsNode needs the controller access word` unless the awp grant is made first.
- A CWA's key is `awp.cwa@<code>` (not `A1`); a CWP key is `P123-CWP-PIP-0001`. A raw `reqs.record("awp.CWP", ...)` is not offered by `list_cwps`; use the awp seed.
- A scope is hidden only with its model or its own document (`ALSO_SUBJECT_LINKS`), never by a class source of its own: to restrict a scope alone, put it on a restricted document made with `RegisterDocument`.
- The punch `area` prefill uses `location_text` with the separator ` / `, while the xref's `location_text` written on submit is `Plant Hall, Level 2` (comma). Two renderings of one place name.

## Open questions / Blocked
None. The earlier Blocked question is ruled (reading b) and closed.
