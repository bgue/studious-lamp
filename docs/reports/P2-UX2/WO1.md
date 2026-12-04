# P2-UX2-WO1 · work-order screen not-found text

- Old text: a missing or hidden work order showed "This work order could not be read." plus a status line "! no work order 'KEY'" (names the key).
- New text: a missing or hidden work order shows `NOT_READ` ("This record could not be read.", `tl_tui.record_page_text`) and no status line, as the punch, permit, inspection and requisition record pages do.
- Test: `test_a_hidden_and_a_missing_work_order_read_the_same_screen` renders both screens and asserts the full screen text is identical; the hidden case is a local `FakeClient` subclass (no hide helper exists for work orders in the fake).
- Result: `just check` exit 0; `uv run pytest -q packages/tl-tui/tests/test_work_order_screens.py` 5 passed.
