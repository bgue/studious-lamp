# P2-UX2-WO1 · work-order screen not-found text
kind: ticket · review: middle · branch `p2/ux2-wo1` · base `p2/ux2`.
`tl_tui/widgets/work_order_backlog.py` `WorkOrderScreen`: its not-found text must be the same plain text other record
screens use, byte-equal for a hidden and a missing work order. Add a test that opens both and compares the screens.
Gate: `just check`; the work-order screen tests. Report `docs/reports/P2-UX2/WO1.md` ≤8 lines. Prefix `P2-UX2-WO1:`.
