# P2-SCH2-T01 — Certified schedule views (the reads every surface returns)

Status: dispatched r3 (re-read against merged S1, S2, T02 at p2/sch dedd65ee; Haiku checklist item 2 passes)
Tier: haiku
Kind: ticket
Review: full
Labels: core, views
Depends on: S1, S2 (rules, hooks, `ScheduleWorld.certify`), T02 (column lists): all merged on `p2/sch`
Branch: `p2/sch-t01-certified-views`
Worktree: `/home/user/wt/sch/t01` (from `p2/sch`)

## Goal
`tl_mod_schedule/certified.py` holds the view models and four read functions of the certified schedule API. The routes,
the MCP tools and the CLI only call these; none decides what is current, past or in force.

## Brief references (pasted)
> Every read takes the project scope and finds a schedule only within it; a code in another project finds nothing.
> Days are hours divided by the work hours of the activity's own calendar (8 when the calendar is unknown), two decimals
> (`views.float_trend`, `compare.py`). A page never cuts silently: it carries `total` and `next_offset`.
> A missing, other-project or unknown certification is one `ScheduleNotFoundError("no such certified schedule")`.

## Interfaces (verbatim from S1 and S2 at the branch point; the first four are frozen there)
```python
# registry.py (merged): CertificationRow(id, scope, key, schedule_id, schedule_code, number, snapshot_id, snapshot_number,
#   kind, note, certified_by, certified_at, data_date, source_sha256, typed_sha256); no source name, counts or p6 facts
#   (those come from the snapshot: get_snapshot(conn, snapshot_id) -> SnapshotRow with source_name, activity_count,
#   relationship_count, p6_version, p6_project)
# find_schedule(conn, scope, code) -> ScheduleRow | None (.id); get_certification(conn, schedule_id, number);
#   certifications_of(conn, schedule_id) (number ascending, every kind); list_certifications(conn, scope, *, schedule_id,
#   kind, limit, offset) (schedule code, kind, number desc; the page cannot know status, so call it with no limit);
#   activity_page(conn, snapshot_id, *, limit, offset) -> (total, [ActivityRow]) in file order; relationships(conn, snapshot_id)
#   -> all, file order (no page: slice in Python, or add nothing); day_hours(conn, snapshot_id) -> {calendar_id: hours};
#   DEFAULT_DAY_HOURS (8.0). ActivityRow carries *_hr hours, percent_complete, critical, calendar_id; RelationshipRow.lag_hr.
# certified_rules.py (merged; all pure): current_numbers(rows) -> {kind: n}; status_of(row, rows); superseded_by(row, rows)
#   -> int | None; in_force_on(rows, day, *, kind=None) -> [row] sorted by kind (ValueError on a bad day). `rows` is the
#   certifications of ONE schedule, so group by schedule_id before calling.
# certified_csv.py (merged): ACTIVITY_COLUMNS, RELATIONSHIP_COLUMNS (tuples of names)
# orphans.require_rows(conn, snapshot: SnapshotRow)  # TypedRowsMissingError when the typed rows are missing after a restore
# errors.py: ScheduleNotFoundError
# testing.py: ScheduleWorld.certify(snapshot_id, kind="update", note=None, *, at: datetime | None, who, check=True)
#   (at must be timezone-aware; certified_at is then "...+00:00"); world.publish(id); two_published/published_pair in
#   tests/test_certify.py and tests/test_views.py show how a world is built; a third snapshot is another make_xer upload
This ticket creates:
```python
MAX_ROWS = 5000
DEFAULT_ROWS = 1000

class CertifiedScheduleView(BaseModel):   # one header
    schedule: str; number: int; key: str; kind: str; status: Literal["current", "past"]
    superseded_by_number: int | None; certified_by: str; certified_at: str; note: str | None
    snapshot_number: int; data_date: str | None; source_name: str | None
    source_sha256: str | None; typed_sha256: str | None
    activity_count: int | None; relationship_count: int | None; p6_version: str | None; p6_project: str | None
    activities_path: str; relationships_path: str     # "/projects/{project}/certified-schedules/MAIN/3/activities"

class CertifiedList(BaseModel):  total: int; offset: int; limit: int; next_offset: int | None; rows: list[CertifiedScheduleView]
class ActivityRowOut(BaseModel): ...   # fields exactly certified_csv.ACTIVITY_COLUMNS, in order
class RelationshipRowOut(BaseModel): ...  # fields exactly certified_csv.RELATIONSHIP_COLUMNS
class ActivityTable(BaseModel):  header: CertifiedScheduleView; total: int; offset: int; limit: int; next_offset: int | None; rows: list[ActivityRowOut]
class RelationshipTable(BaseModel): same shape with RelationshipRowOut

def certified_list(conn, scope, *, schedule: str | None = None, kind: str | None = None,
                   status: Literal["current", "past", "all"] = "current", as_of: str | None = None,
                   limit: int = DEFAULT_ROWS, offset: int = 0) -> CertifiedList
def certified_header(conn, scope, schedule: str, number: int) -> CertifiedScheduleView
def certified_activities(conn, scope, schedule: str, number: int, *, limit: int = DEFAULT_ROWS, offset: int = 0) -> ActivityTable
def certified_relationships(conn, scope, schedule: str, number: int, *, limit: int = DEFAULT_ROWS, offset: int = 0) -> RelationshipTable
```
Rules: a `limit` above `MAX_ROWS`, below 1, or an `offset` below 0 or above 10**9 is a `ValueError` (never clamped); `as_of`
set means `status` is ignored and each (schedule, kind) contributes what `in_force_on` returns (a bad day is a
`ValueError`); the unknown schedule code and the unknown number give the same not-found text; rows are in file order
(`seq`); `status`, `superseded_by_number` come from the rules over all of that schedule's certifications; `certified_list`
orders by schedule, kind, number descending and `total` counts after filtering and before the page; `next_offset` is
`offset + len(rows)` when more remain, else `None`. Days: `remaining_duration_days`, `total_float_days` from the hours
column and the activity's calendar `day_hr` (8 when unknown), `round(x, 2)`; `calendar_name` from `sched_calendar`
(add `registry.calendar_names(conn, snapshot_id) -> dict[str, str]` over `CALENDAR_TABLE` columns `calendar_id`, `name`, one query
per page, not per row; an unknown calendar gives `calendar_name` None). `DEFAULT_DAY_HOURS` and `day_hours.get(id) or DEFAULT` is the
days rule `views.float_trend` and `compare.py` use: reuse it, do not write a second one. Only the certified snapshot's rows are
read, with `require_rows(conn, get_snapshot(...))` first. Header facts: hashes, data date from the certification row; source
name, counts, p6 version and project from `get_snapshot`. Listing (D16): resolve `schedule` with `find_schedule`; an unknown or
other-project code is the same `ScheduleNotFoundError` as the header (not an empty list). Load the scope's certifications with
`list_certifications` (no limit), group by `schedule_id`, apply the rules per group (status, `superseded_by_number`, `in_force_on`),
then filter, then slice. Keep the SQL order for the result; `as_of` sorts by schedule code then kind.

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/views.py` (models, `float_trend` for the days rule)
- `packages/tl-modules/schedule/src/tl_mod_schedule/registry.py` (the S1 reads, `activity_page`, `day_hours`)
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_rules.py`, `certified_csv.py`
- `packages/tl-modules/schedule/src/tl_mod_schedule/testing.py` (`ScheduleWorld.two_weeks`, `certify`)
- `packages/tl-modules/schedule/tests/test_views.py` (how a view test builds a world)
may explore: (none)

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified.py` (create), `registry.py` (add `calendar_names` only)
- `packages/tl-modules/schedule/tests/test_certified_views.py` (create)
- `docs/reports/P2-SCH2/T01.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule
uv run ruff check packages/tl-modules/schedule
uv run pyright packages/tl-modules/schedule
just gate packages/tl-modules/schedule/tests/test_certified_views.py
just gate-pg packages/tl-modules/schedule/tests/test_certified_views.py
```

## Tests to add (`test_certified_views.py`, shared `world` fixture, both adapters)
1. Three snapshots, certifications C1 baseline, C2 update, C3 update: `status=current` gives C1 and C3, `all` gives three with
   C2 `past` and `superseded_by_number` 3, `past` gives C2; filters by schedule and kind; `total` before the page.
2. `as_of` (days made with `world.certify(..., at=<aware datetime>)`; `certified_at` is `+00:00` ISO text): the day of C2, the day before C3, the end of C3's day, a day before C1 (empty list, no error); a bad day is a `ValueError`.
3. Header facts equal the snapshot's (data date, hashes, counts) and the paths are right.
4. Activities: every column filled from the typed rows; days equal `float_trend`'s days for the same activity; a calendar-less
   activity uses 8; paging by `next_offset` visits every row once; last page `next_offset` is `None`; `limit=5001` and `offset=-1` raise.
5. Relationships likewise, lag in hours unchanged.
6. Twin: another scope, an unknown code (header, activities, relationships and the list's `schedule` filter) and an unknown number give the same message; another scope's certification never appears in a list.
7. Rows missing after a restore: the existing "rows missing" error, not an empty page.
8. Field names of both row models equal the CSV column tuples.

## Report requirements
Standard report. Say which existing function you reused for days.

## Escalation triggers
- Stop and write *Blocked* if S1 or S2 names differ from this text; do not adapt silently.
- Do not touch `views.py`, `registry.py` beyond `calendar_names`, or any pyproject.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
