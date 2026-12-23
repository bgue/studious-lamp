# P2-SITEFORMS-S13: a permit ends with the shift asked for, readiness judges expiry at the asked moment, pack kinds are compared

kind: piece | tier: builder | review: full | depends: S12 (merged, base `9b9f21e17`) | branch: p2/sf-s13 from p2/sf-r7-plan | status: staged

## Why (three faults, all before a site uses permits)
1. Asked at 19:30 for "this shift": `needed_until` is today, `handlers/permit.py` `_window_end` is the site's
   midnight, so the night permit ends at 00:00, not 06:00, and revalidation is refused.
2. `checks.py` `_answer` judges Lapsed at 00:00 UTC of `today`: a permit that expired later that day still counts.
3. `tl_schema/classify.py` does not look at `permit_kinds`: a pack version that drops or changes a kind is
   auto-adoptable.

## Build
No event schema, table or command model change. `needed_from` / `needed_until` stay dates.

### 1 Window (`shifts.py`, `handlers/permit.py`, `form_source.py`, `actions.py`)
Rule: a date in the window names **the shifts that start on that day** (site clock).
- New `shifts.window_end(conn, scope, day: date) -> datetime`:
  `shift_bounds(conn, scope, sitetime.day_end(conn, scope, day) - timedelta(microseconds=1))[1]`.
- `_window_end` calls it. Issue, revalidate and resume keep their `min(...)` and `until <= at` refusal.
- `form_source.raise_binding`: `this_shift` is the site day of `shift_bounds(conn, scope, now)[0]` (the day the
  shift started: 02:00 gives yesterday), not of `now`. `next_shift` stays.
- A one-day window (`needed_from == needed_until`; every form request is one) is one shift:
  `RevalidatePermit` raises `PermitRuleError("the permit was asked for one shift or one day; request a new one")`
  (after the party and version checks); `ResumePermit` also takes `min` with the permit's current `valid_until`
  (no `valid_until`: refused `MSG_WINDOW_OVER`). `actions.permit_actions` does not offer `RevalidatePermit` for it.
- A permit already issued keeps the end in its event.

Why not less: day `this_shift` and the night `next_shift` asked by day store the same two dates, so dates alone
cannot name the shift; the one-shift rule stops every later extension. Known residual (Q22, do not build): a
day-shift request **issued** only after that shift ended is issued for the later shift that starts the same date.

### 2 Readiness (`checks.py`)
- `PermitsPlanned(clock: Callable[[], datetime] | None = None)`; `None` reads `tl_core.util.utcnow()` at each call
  (call it through the module so a test can patch it). `VERSION` becomes `"2"`. Protocol and engine unchanged.
- Judged moment `at`, with `now = clock()`:
  - `today <= now.astimezone(UTC).date()` (the job's "as of now", and any past day): `at = now`. A past day is
    never judged in the past.
  - `today` later (a plan day): `at = max(now, window_end(conn, iwp.scope, today - timedelta(days=1)))`, the start
    of the first shift of that day. An Active permit counts only if it still runs then.
- Active: `rules.effective_state(state, valid_until, at)`. Approved with
  `at >= window_end(needed_until)` (it can no longer be issued) is shown as Lapsed: blocking, not live, not good.
  Select `p.needed_until` in `_SQL`. A failed clock or setting read answers `unknown` as today.
- Docstrings (module and `evaluate`) state the rule.

Callers, and what each passes as `today` today (none changes):
| Caller | Passes |
|---|---|
| awp `ReadinessKind.prepare` (`readiness/job.py`, built in `worker.py`) via `engine.evaluate`, `run_check` | `engine.now_date()`, the UTC date |
| awp `engine.evaluate_now` | its caller's date; no product caller, only `tl_testkit/accept/s1_world.py` (2026-11-02) |
| `tl_core.readiness.harness.check_readiness_contract` | `ContractWorld.today` |
| permits `tests/test_readiness.py` | fixed 2026-12-01 / 12-02: give the check a clock |

### 3 Pack kinds (`packages/tl-schema/src/tl_schema/classify.py`)
`p2/register` (2784532cb) has `_keyed_section`; bring it here so the branches do not collide:
- `from typing import Literal, cast` (that exact line).
- Copy **byte for byte**, at the same place (between `classify_packages`' `return` and `# --- package ---`), the
  whole block from `# --- keyed sections ---` to the end of `_unordered`, including `_ITEM_TYPE_FREE` and its
  comment (unused on this branch; git then merges the identical text cleanly). Take it from
  `git show p2/register:packages/tl-schema/src/tl_schema/classify.py`.
- Our own lines go elsewhere, away from register's: `_PERMIT_KIND_FREE: frozenset[str] = frozenset({"label"})`
  beside `_ALWAYS`; the call directly **after `_package_level(...)`** (not after `_conformance`):
  `_keyed_section("permits.kinds", "permit_kind", {k.code: k for k in old.permit_kinds}, {... new}, _PERMIT_KIND_FREE, sink)`.
- Check: after the commit `git merge-tree --write-tree HEAD p2/register` names no conflict in `classify.py`.
  If pyright flags `_ITEM_TYPE_FREE` as unused, add one `_ = _ITEM_TYPE_FREE` as the file's last line and report it.

| Kind field | Class of a change |
|---|---|
| `code` | the key: new = `permit_kind_added` (additive), gone = `permit_kind_removed` (deprecation, not auto-adoptable) |
| `label` | free (additive) |
| `gas_test`, `isolation`, `validity` | binding (constraining, loosening too) |
| `forms` (`request`, `issue`, `sign_on`, `hand_back`) | binding |
| a field added to `PermitKindDef` later | binding until listed free |

## Tests (exact moments, injected clock; both databases)
`tests/test_permit_shift_window.py` (site zone = default Toronto, `SITE_ZONE = None`), 2027:
- Winter: asked and issued 19:30 Jan 15 (`2027-01-16T00:30Z`): window `2027-01-15`, `valid_until` `01-16T11:00Z`;
  revalidate refused at 05:59 and 06:00; suspend then resume at 05:59 keeps 11:00Z; at 06:00 `MSG_WINDOW_OVER`.
  Asked at 02:00 Jan 16 (`07:00Z`): window `01-15`. Issue at 07:00 Jan 16 (`12:00Z`) of it: refused.
- Summer: 19:30 Jul 15 (`07-15T23:30Z`): `07-16T10:00Z`. Day shift 07:00 Jan 15: `01-15T23:00Z`, no revalidate.
- Spring change: 19:30 Mar 13 (`03-14T00:30Z`): `03-14T10:00Z`. Fall: 19:30 Nov 6 (`11-06T23:30Z`): `11-07T11:00Z`.
- Second zone (`project.time_zone` America/Vancouver), 19:30 Jul 15 (`07-16T02:30Z`): `07-16T13:00Z`.
- Manual window Jan 15 to 16, issued 07:00 Jan 15: revalidations reach `01-16T11:00Z`, `01-16T23:00Z`,
  `01-17T11:00Z`; the next one past the window is refused.
- `permit_actions` offers no Revalidate for one day, offers it for two.
`tests/test_readiness.py` (add):
- Day permit ending `01-15T23:00Z`, `today` 01-15: clock 22:59Z `ok`, 23:00Z `blocked` (old code: `ok`).
- Night permit ending `01-16T11:00Z`, clock `01-16T01:00Z`, `today` 01-16: `ok`. `today` 01-17: `blocked`.
- Day permit, clock `01-15T12:00Z`, `today` 01-16: `blocked`. `today` 01-10 with clock after the end: `blocked`.
- Approved, `needed_until` 01-15: clock `01-16T10:59Z` `ok`, `11:00Z` `blocked`. A naive clock: `unknown`.
- One case in July and one in Vancouver for the first row.
`packages/tl-schema/tests/test_classify_permit_kinds.py` (new file, so register's test file is untouched): each row
of the field table, on the shipped pack `co.throughline.permits@1.0.0`, asserting code, class and `auto_adoptable`.

Existing assertions that change, and only these (anything else that breaks: report it):
- `test_permit_commands.py` `test_issue_is_capped_by_the_end_of_the_window_when_sooner`: `12-02T06:00`.
- same file `test_needed_until_caps_revalidate_and_resume_as_it_does_issue`: `needed_from="2026-11-30"`; ends are
  `12-02T06:00`; the refused moments become 06:30 on 12-02.
- `test_site_shift.py` `test_the_window_ends_at_midnight_on_the_site`: rename; ends `01-16T11:00Z`.
- `test_readiness.py`: the check gets a clock at the test's day.
Grep `tests/`, `dev/demos/`, `packages/*/tests` for a one-day window followed by a revalidate, and for `permits_planned`.

## Mutants (sentinel plus 5)
(1) `_window_end` back to `day_end`; (2) `this_shift` back to the day of `now`; (3) the one-shift refusal removed;
(4) `at` = 00:00 UTC of `today`; (5) `gas_test` added to `_PERMIT_KIND_FREE`.

## Gates and docs
`just check`; `just gate packages/tl-modules/permits/tests packages/tl-schema/tests packages/tl-core/tests/test_readiness_registry.py
packages/tl-api/tests/test_api_permits.py packages/tl-api/tests/test_module_hooks_api.py tests/services/test_ptw_s2_rules.py`;
`just gate-pg packages/tl-modules/permits/tests`; `just pins`.
Docs: the window and readiness rules in `packages/tl-modules/permits/README.md` (drop the "shift from UTC" limit);
replace the "S12 F3" row of `docs/build-spec/DEFERRED.md` with the Q22 residual; report `docs/reports/P2-SITEFORMS/S13.md`.
Out of scope: the other UTC "today" uses (S14), pack `forms` in classify (Q24), a scheduler.

## What a person on site sees
Before: A permit asked at 19:30 for "this shift" stops at midnight and cannot be renewed, with the night crew still
working. A work package can show an expired permit as in force for hours.
After: That permit runs to 06:00, the end of the shift asked for, and the next shift needs a new request. A work
package shows an expired permit as lapsed whenever its readiness is worked out after the end.
