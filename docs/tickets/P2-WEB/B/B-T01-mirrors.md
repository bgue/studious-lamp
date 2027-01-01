# B-T01: read mirrors for the office pages

Status: ready | Tier: builder | **merged only after the owner's yes to B-G1 (dependencies)** | review: full | Labels: tui, tests | Depends on: nothing
Branch `p2/register-web-b-t01` off `p2/register` | Worktree `/home/user/wt/web-b-t01`

## Goal
`WebReadClient` has eleven more reads, each calling the JSON route function, and `present` re-exports four text modules.

## Interfaces
Each method is `self._call(<route module>.<function>, ...)` with **every** route parameter passed (a `Query` default is not
a value). Names and parameters match `tl_tui/client.py`; `MIRRORS` maps method name to `operation_id`.
| Method | Route module (`tl_api.routes`) | `operation_id` |
|---|---|---|
| `list_proposals(scope, *, status="pending", all_statuses=False, limit=200)` (`agent=None`) | `proposals` | `list_proposals` |
| `get_proposal(proposal_id, *, scope)` | `proposals` | `get_proposal` |
| `list_weekly_plans(project, *, limit=60)` | `awp_weeks` | `list_weekly_plans` |
| `get_weekly_plan(project, week)` | `awp_weeks` | `get_weekly_plan` |
| `list_miss_reasons(project)` | `awp_weeks` | `list_miss_reasons` |
| `get_awp_look_ahead(project, schedule, *, snapshot=None, weeks=4)` | `awp_weeks` | `get_awp_look_ahead` |
| `list_commercial(project, *, subtype=None, state=None, only_open=False, time_bars_only=False, limit=500)` | `correspondence` | `list_commercial` |
| `get_commercial(project, number)` | `correspondence` | `get_commercial` |
| `list_tags(project, *, ...)` as the client protocol; `class_code`, `status`, `mnemonic`, `area`, `number_status`, `include_ended`, `limit`, `offset` | `engineering` | `list_tags` |
| `get_tag(project, number)` | `engineering` | `get_tag` |
| `list_schedules(project)` | `schedule` | `list_schedules` |
`present.py`: add `commercial_text`, `schedule_text`, `tag_text`, `weekly_text` to the `from tl_tui import (...)` list and
`__all__` (checked 2027-01-01: none imports Textual).
`pyproject.toml`: add `tl-mod-awp`, `tl-mod-correspondence`, `tl-mod-engineering`, `tl-mod-schedule`; `uv lock`.
`get_awp_look_ahead` returns the route's body model; return it unchanged and annotate it so.

## Steps
1. `reads.py` methods and eleven `MIRRORS` rows. 2. `present.py`. 3. `pyproject.toml`, `uv lock`, `uv sync --all-packages -q`;
`tests/test_declared_dependencies.py`: `KNOWN_UNDECLARED = {"tl-mod-documents", "tl-mod-materials"}`.
4. `tests/test_web_reads_mirror.py`: `len(MIRRORS) == 84` becomes 95; `test_any_other_read_raises_unsupported_read` names `get_tag`: use an unmirrored read; `ABSENT` gains the reads of one record the seeded
world does not hold; one comparison case per method as the file does for the others.

## Context (read these, nothing else)
- `src/tl_web/reads.py` (the `MIRRORS` block, `_call`, one method), `src/tl_web/present.py`
- `tests/test_web_reads_mirror.py`; the named functions only in `tl_api/routes/{proposals,awp_weeks,correspondence,engineering,schedule}.py`

## Allowed paths
- `packages/tl-web/src/tl_web/{reads.py,present.py}`, `packages/tl-web/tests/{test_web_reads_mirror.py,test_declared_dependencies.py}`,
  `packages/tl-web/pyproject.toml`, `uv.lock`, `docs/reports/P2-WEB/B-T01.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_declared_dependencies.py -q
```
## Tests to add
The mirror comparison per method; for `list_proposals` and `list_commercial` one case where a plain reader gets fewer rows.

## Escalation triggers
- A route has a guard `guard_action` cannot see (a nested reader), or needs a parameter the request cannot give: stop.
- `uv lock` changes anything but `tl-web`: stop.
