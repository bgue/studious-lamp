# P2-SITEFORMS-S14c: a lapsed several-day permit that cannot be revalidated says "request a new one"

kind: piece | tier: builder | review: full | depends: S13 | branch: p2/sf-s14c from p2/sf-r8-plan | status: staged | harm: HI

## Why
S13 fixed the one-day case only. A several-day permit past `window_end(needed_until)`, or past `issued_at +
max_days`, still reads "LAPSED - revalidate" (`scan_card.py` `_banner`) and "STOP, revalidate"
(`tl_tui/permit_text.py:34,144-152`); `RevalidatePermit` then refuses (`MSG_WINDOW_OVER`, `MSG_MAX_DAYS`).
The person at the workface is sent to do something that cannot be done.

## Build
- `rules.py`: pure `renewable(one_shift, issued_at, max_days, window_end, at) -> bool`: false when one shift,
  or `window_end` is set and `at >= window_end`, or `issued_at` and `max_days` are set and
  `at >= issued_at + timedelta(days=max_days)`. These are exactly the refusals of the handler that time causes.
- `views.PermitDetail`: new last field `renewable: bool = True`, filled in `permit_detail` with its `now`, from
  `shifts.window_end` and `kinds.kind_rule(...).max_days` of the pinned kind. Kind unavailable: keep the
  one-shift answer and no max-days test. A settings failure must not break the read: no window test, the one-shift and max-days tests stay.
- `scan_card._banner`: "LAPSED - request a new one" when not renewable.
- `permit_text._state_line`: take `detail.renewable`, not `one_shift_window(...)`; rename `ONE_SHIFT_LAPSED`.
- Not changed: handlers, the action offer (`actions.py`: no clock, advice only; the command refuses), events,
  projector. `PermitDetail` is computed on read; the added response field is additive
  (`openapi --compat` must pass). Do not edit `openapi.json` or its baseline (owner-held, already stale).

## Tests (extend `permits/tests/test_scan_card.py`, `tl-tui/tests/test_permit_text.py`; default Toronto)
General kind (days:7), window 2027-01-15..16, issued 07:00 Jan 15 (12:00Z, ends 01-16T00:00Z):
- 01-17T10:59Z "LAPSED - revalidate" (revalidate accepted); 11:00Z "request a new one" (refused, window).
Window 2027-01-15..30, issued 12:00Z Jan 15: 01-22T11:59Z revalidate; 12:00Z new one (refused, max days).
Hot work (shift, 1 day), same window: 01-16T11:59Z revalidate; 12:00Z new one.
02:00 local 01-17 (07:00Z) of the first case: revalidate.
Spring: window 03-12..13 2027: 03-14T09:59Z revalidate, 10:00Z new one. Fall: window 11-05..06:
11-07T10:59Z revalidate, 11:00Z new one. Max days across spring: issued 2027-03-10T12:00Z, window to 03-30:
03-17T11:59Z revalidate, 12:00Z new one.
Each "new one" moment also asserts the command refuses, each "revalidate" moment that it does not refuse for
window or days. One-day cases of S13 stay as they are.

## Mutants (sentinel plus 4)
(1) window term removed; (2) max-days term removed; (3) `>=` to `>` on the window; (4) card back to one-shift.

## Gates
`just check`; `just gate packages/tl-modules/permits/tests packages/tl-tui/tests/test_permit_text.py
packages/tl-tui/tests/test_permit_screens.py packages/tl-tui/tests/test_fakes_permits.py
packages/tl-api/tests/test_api_permits.py packages/tl-api/tests/test_openapi_baseline.py`;
`just gate-pg packages/tl-modules/permits/tests`; `just pins`. Report `docs/reports/P2-SITEFORMS/S14c.md`.

## Allowed paths
`permits/src/tl_mod_permits/{rules,views,scan_card}.py`, `tl-tui/src/tl_tui/permit_text.py`,
`tl-testkit/src/tl_testkit/tui/fakes_permits.py`, the permits and permit-text tests above,
`packages/tl-modules/permits/README.md` (one line; then add `dev/tests` to the gate), the report.
No overlap with `p2/register*`.

## What a person on site sees
Before: "LAPSED - revalidate", and revalidating is refused.
After: "LAPSED - request a new one".
