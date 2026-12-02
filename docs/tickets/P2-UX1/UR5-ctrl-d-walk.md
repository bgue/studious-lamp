# P2-UX1-UR5: Ctrl+D walk comparison fails locally

Finding: the release full gate on p2/ux1 6abbfa7d is green except tl-tui-3:
`packages/tl-tui/tests/test_plain_walk.py::test_admin_ctrl_d_walk_shows_technical_text_then_hides_it`
fails at "Ctrl+D off does not give back the plain screens" (f7 and f12 on RecordScreen). It passes on CI.

Goal: find what differs between the plain walk and the back-off walk, and fix the cause.
- Time-dependent text or state the first walk changes in the shared world(): fix the test so it compares
  what Ctrl+D controls (pinned clock or fresh world per walk). Never weaken the technical-text assertions.
- A real product bug (cached technical rendering): fix the product with a focused test.
- Explain why CI passes and local fails.

Gate: just check; the test file alone twice green; bash dev/gate.sh --part tl-tui-3 once.
Report: docs/reports/P2-UX1/UR5.md.
