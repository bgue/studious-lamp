# P2-UX1-U3a report: RecordPage base, punch and permit on it
Deviations: dev/demos/P2-UX1.sh does not exist on p2/ux1 yet (checked), so no demo run. keymap.py untouched (U4 owns it); `p` reserved, not on the key bar until U5; H1 test `test_the_screen_state_table_is_inside_the_offers` deleted (permit_text.ACTIONS is gone); words live in record_page_text.py; log_screen.py untouched.
What: `widgets/record_page.py` RecordPage (new; Phase 1 RecordScreen untouched) + pure `record_page_text.py`. One off-thread read brings record and offers (punch allowed_actions, permit detail.actions); commands run on U2 run_command; offers without a form read `CLI: Edit, Void`; permit gains forms for IssuePermit (i) and CancelPermit (n).
One not-found text for hidden and missing; F5, Esc, p reserved (clash fails at import); a good read clears its own failed-read note, never a held Working/Done. 6 U3a lint rows fixed and removed.
Pins changed: permit_text.ACTIONS and its test, gas line text and heading (UTC said once), #punch-*/#permit-* ids to #rp-*, 3 OUTSIDE_EXCLUDED rows.
Tests: test_record_page.py, test_record_walk.py (fakes answering as the server; rows are data; real-ledger walk optional in U3b). After a refused command the page is not reread (F5 does).
Mutation: sentinel killed; 5/5 targeted killed (+2 tests).
Gate at fdd1305f: `just gate` PASS, 2781 passed (part 1 exit 0, 29m40s). `just check` at head: exit 0 (licences ok).
