# Reference: certified schedules, read API

Purpose: the routes, parameters, field dictionary, paging, status rules and errors of the read API over certified schedules, for downstream reporting (P2-SCH2, as built). The read API is read-only: it has no write route. Operator steps (certify, change the kinds list, export, recover after a restore) are in [`docs/runbooks/certified-schedules.md`](../runbooks/certified-schedules.md). The module is described in [`docs/modules/schedule/README.md`](../modules/schedule/README.md).

## Access

| Rule | Meaning |
|---|---|
| Word `schedule.view` (table word `read`) | Every read below needs this word on the project in the path. Every shipped account role derives it. |
| Company admin | Reads by the platform rule: an admin account holds every module word. |
| Agent tokens | Open to agents (owner decision Q9, 2026-12-11): an agent is a principal with its own grants and reads what a person holding `schedule.view` on that project may read. An agent without the word gets the same 403 as a person, before any lookup. The four MCP tools ask the same word on the project before any read. Certifying is not open to agents. |
| Downstream reporting | Signs in through an ordinary account that holds `schedule.view` on the project. A service account with a viewer role on the project works the same way; an agent token reads on the same terms (see above). |

A person without `schedule.view` on the project gets 403 `forbidden` on every route, including for an unknown schedule.

## Routes

All routes are under `/projects/{project}`. `{project}` is the project id, for example `P123`.

| Method and path | Answers |
|---|---|
| `GET /projects/{project}/certified-schedules` | Header rows of the certifications, filtered. |
| `GET /projects/{project}/certified-schedules/{schedule}/{number}` | The header of one certification. |
| `GET /projects/{project}/certified-schedules/{schedule}/{number}/activities` | The activities of one certification, a page at a time. |
| `GET /projects/{project}/certified-schedules/{schedule}/{number}/relationships` | The relationships of one certification, a page at a time. |

### Parameters

| Parameter | Where | Meaning |
|---|---|---|
| `schedule` | list query; path on the other three | The schedule code, for example `MAIN`. On the list, at most 120 characters. An unknown code is 404. |
| `kind` | list query | Only this kind word, at most 32 characters. An unknown kind gives an empty list. |
| `status` | list query | `current` (default), `past` or `all`. Ignored when `as_of` is given. |
| `as_of` | list query | A day, `YYYY-MM-DD`. Gives what was in force on that day. A day that does not exist (`2026-02-30`) is 422. |
| `number` | path | The certification number within the schedule, from 1 to 1000000000. |
| `format` | activities and relationships | `json` (default) or `csv`. |
| `limit` | activities, relationships, list | Rows per page: 1 to 5000, default 1000. A larger or smaller value is 422. It is never clamped. |
| `offset` | activities, relationships, list | Rows to skip, 0 or more. Default 0. |

## Status and the as-of rule

- **Current**: the highest number of each (schedule, kind). It has `status` `current` and no `superseded_by_number`.
- **Past**: every other certification of the same (schedule, kind). It has `status` `past` and `superseded_by_number`, the next higher number of the same kind.
- **As of a day**: for each (schedule, kind), the highest number certified on or before the day. A certification counts on the UTC day it was made, through the end of that day. The data date does not decide it. A day before the first certification gives an empty list, not an error.
- `status` and `superseded_by_number` change when a later certification is made. The activity and relationship rows of a certification never change.
- List order: schedule code, kind, then number descending. For `as_of`: schedule code, then kind.

## Field dictionary

### Header (list rows and the header route)

| Field | Meaning | Null when |
|---|---|---|
| `schedule` | Schedule code. | Never. |
| `number` | Certification number within the schedule. | Never. |
| `key` | `<schedule>#C<number>`, for example `MAIN#C2`. | Never. |
| `kind` | The kind word the certification was made with. | Never. |
| `status` | `current` or `past`. | Never. |
| `superseded_by_number` | Number of the next certification of the same kind. | Current certifications. |
| `certified_by` | The account that made the certification. | Never. |
| `certified_at` | When it was made, ISO 8601 in UTC. | Never. |
| `note` | The note given at certification, trimmed. | No note was given. |
| `snapshot_number` | Number of the certified snapshot within its schedule. | Never. |
| `data_date`, `source_name`, `source_sha256` | Copies of the snapshot's data date, file name and file SHA-256. | The snapshot does not hold the value. |
| `typed_sha256` | SHA-256 of the snapshot's typed rows. | The snapshot does not hold the value. |
| `activity_count`, `relationship_count` | Counts of the snapshot's activities and relationships. | The snapshot does not hold the value. |
| `p6_version`, `p6_project` | P6 version and project named by the file. | The file does not name them. |
| `activities_path`, `relationships_path` | The two table paths of this certification. | Never. |

### Activity columns (`activities`, JSON and CSV)

The CSV header row has these names in this order. Text columns are marked `text`.

| Column | Meaning and unit | Null when |
|---|---|---|
| `activity_id` (text) | The P6 activity id. | Never. |
| `name` (text) | The activity name. | Never. |
| `wbs_id` (text) | The WBS code of the activity. | Never. |
| `wbs_path` (text) | The WBS path of the activity. | Never. |
| `calendar_id` (text) | The calendar id of the activity. | Never. |
| `calendar_name` (text) | The calendar's name. | The calendar is unknown or has no name. |
| `status` (text) | `not_started`, `in_progress` or `completed`, from the file's status. | Never. |
| `target_start`, `target_finish` | P6 target dates, text `YYYY-MM-DDTHH:MM`, no time zone. | The file gives no date. |
| `early_start`, `early_finish` | P6 early dates, same form. | The file gives no date. |
| `actual_start`, `actual_finish` | P6 actual dates, same form. | Not started or not finished. |
| `percent_complete` | Percent complete. 100 when completed, 0 when not started. | Never. |
| `remaining_duration_days` | Remaining duration in days, two decimals. Hours divided by the activity's calendar hours per day (8 when the calendar is unknown). | The file gives no remaining duration. |
| `total_float_days` | Total float in days, same rule. A negative value is erosion. | The file gives no total float. |
| `critical` | `true` when total float is 0 or less and the activity is not completed. | Never. |

### Relationship columns (`relationships`, JSON and CSV)

Rows come in file order.

| Column | Meaning and unit | Null when |
|---|---|---|
| `pred_activity_id` (text) | The predecessor activity id. | Never. |
| `succ_activity_id` (text) | The successor activity id. | Never. |
| `relationship_type` (text) | `FS`, `FF`, `SS` or `SF`. | Never. |
| `lag_hours` | The lag as the file stores it, in hours. It is not converted: the file does not name the lag calendar. | Never. |

## Paging

- Default 1000 rows, maximum 5000. A `limit` above 5000 or below 1 is 422; nothing is cut silently.
- JSON pages carry `total` (rows before the page), `offset`, `limit`, `next_offset` and `rows`. The activities and relationships pages also carry `header`, the certification's header. `next_offset` is null on the last page.
- To walk every row: request `offset=0`, then request again with each `next_offset` until it is null.
- CSV pages carry the same rows with a header row on every page. The paging facts are headers:

| Header | Value |
|---|---|
| `X-Total-Count` | `total`, rows before the page. |
| `X-Offset` | The `offset` asked for. |
| `X-Row-Count` | Rows in this page. |
| `X-Next-Offset` | The next offset; empty on the last page. |

- The CSV body is `text/csv; charset=utf-8` with CRLF line ends.
- Offsets are stable between calls, because a certification never changes.

### CSV text guard

A text column (marked `text` above) whose value starts with `=`, `+`, `-`, `@`, a tab or a carriage return is written with one leading apostrophe. Numeric and boolean columns are never guarded.

## Errors

| Status | Code | When |
|---|---|---|
| 401 | (sign-in required) | No valid sign-in. Anonymous reads answer 401 on every route (`test_anonymous_gets_401_on_every_call` in `packages/tl-api/tests/test_certified_walk.py`). |
| 403 | `forbidden` | No `schedule.view` on the project (a person or an agent). Refused before any lookup. |
| 404 | `schedule_not_found`, text `no such certified schedule` | A missing, other-project or unknown certification, or a list `schedule` filter that names no schedule of the project. Every one of these gives the same bytes, so a caller cannot tell them apart. |
| 409 | `typed_rows_missing` | Activities or relationships only: the snapshot's rows are not in the database (after a restore). The runbook says what to do. The header still answers. |
| 422 | (validation) | `limit` outside 1 to 5000, a negative `offset`, `status` not one of the three words, `as_of` not a real day, a `number` out of range. |

## Not in this API

Late dates, free float, constraints, activity codes, user-defined fields, reporting periods, cost, resource loading, and any display (no graphical or text Gantt). Only the 17 activity columns and 4 relationship columns above are returned.

## Examples

Set the base URL and the token in the shell; the values never appear in a command.

```
curl -s -H "Authorization: Bearer $TL_TOKEN" "$TL_URL/projects/P123/certified-schedules?schedule=MAIN&status=all"
curl -s -H "Authorization: Bearer $TL_TOKEN" "$TL_URL/projects/P123/certified-schedules?as_of=2026-12-02"
curl -s -H "Authorization: Bearer $TL_TOKEN" "$TL_URL/projects/P123/certified-schedules/MAIN/3"
curl -s -H "Authorization: Bearer $TL_TOKEN" "$TL_URL/projects/P123/certified-schedules/MAIN/3/activities?limit=1000&offset=0"
curl -s -D headers.txt -o page2.csv -H "Authorization: Bearer $TL_TOKEN" "$TL_URL/projects/P123/certified-schedules/MAIN/3/relationships?format=csv&offset=1000"
```

The last command writes the CSV page to `page2.csv` and the paging headers to `headers.txt`; read `X-Next-Offset` there to get the next page.
