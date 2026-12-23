# tl-mod-permits

Purpose: permit to work (brief §7.1, §9 M3, §9 M9; ADR-0081). Three record types: `permits.Permit` (`P123-PTW-0001`),
`permits.Isolation` (`P123-ISL-0001`) and `permits.GasTest` (`P123-GAS-0001`). Design:
`docs/build-spec/module-designs/permits.md`. People's steps for kinds and stage forms: the
[forms runbook](../../../docs/runbooks/forms.md).

## Permit kinds are package data
- A kind is a row of the `permits.kinds` section of a schema package: `gas_test`, `isolation`, `validity` and the form
  codes of the stages `request`, `issue`, `sign_on`, `hand_back`. The flags are closed lists; a new kind needs no code.
- The shipped pack `schema/fixtures/packages/co.throughline.permits@1.0.0.yaml` holds six kinds (`hot_work`,
  `confined_space`, `work_at_height`, `excavation`, `loto`, `general`). A project has them after the pack is published in
  the registry and adopted (`tl schema adopt <project> co.throughline.permits 1.0.0`). `co.acme.permits@1.1.0` adds
  `roof_access`.
- A permit pins the package and version of its kind (`kinds.kind_rule`). `tl permit kinds` and `GET /permits/kinds` list
  the kinds in force.
- Publish is refused by lint rules K001 to K007 (`tl_schema.lint`, `tl_mod_schemareg.analysis`). K007: a request, sign-on
  or hand-back form holds no `signature`, `photo` or `record` question, except the request's `for_record`.

## Stages
| Stage | Command and word | Notes |
|---|---|---|
| request | `RequestPermit`, `permits.request` | form pin and answers are optional in the command (see Known limits) |
| issue | `IssuePermit`, `permits.issue` | ticks of the kind's precautions; `guards.issue_guards`; web and CLI only, never by message |
| sign-on | `SignOnPermit`, `permits.signon` (user) | Active only; once per person and shift; recorded and shown, read by no guard |
| hand-back | `HandBackPermit`, `permits.handback` | the requester or a controller |

`form_source.py` offers the stage forms: `raise_binding`, `stage_binding`, `my_rows` (my forms), `message_entry`
(`FILL` by text or chat) and `claims_form` (a stage form is not a general form).

## Window and shifts
- Shifts are on the site's wall clock (`project.time_zone`, `permits.shift_start`, `permits.shift_hours`; `shifts.py`).
- `needed_from` and `needed_until` are dates. A date names the shifts that **start** on that day, so the window ends with
  the last of them (`shifts.window_end`): with the defaults a night permit for 15 January runs to 06:00 on the 16th.
- The request form's "this shift" is the day the current shift started: at 02:00 it is the day before.
- Issue, revalidate and resume are the only commands that set `valid_until`. None goes past the window's end, or past
  the kind's longest validity for revalidate and resume.
- A one-day window (`needed_from` equals `needed_until`; every form request is one) is one shift. After issue,
  revalidate is refused and not offered, and resume never moves the end later.
- Issue is refused until the first shift of `needed_from` has started ("the shift the permit was asked for has not
  started"): "next shift" asked at 19:30 is issued from 06:00. Resume and revalidate need no such check, because they
  follow an issue and `needed_from` never changes. The offered actions still list Issue (they read no clock).
- A permit already issued keeps the end stored in its event.

## Readiness (`permits_planned`)
- A permit is judged at the clock's now. For a plan day later than today's UTC date it is judged at the start of that
  day's first shift on the site (never before now). A past day is judged now.
- An Active permit whose end has passed, and a Requested or Approved one whose window has ended (it can no longer be
  issued), count as Lapsed: blocking, unless another live permit of its type exists.
- A lapsed permit that cannot be revalidated (one day, window ended, longest validity) reads "request a new one".

## Surfaces
CLI `tl permit` (`ls`, `show`, `board`, `export`, `kinds`, `request`, `approve`, `reject`, `issue`, `revalidate`,
`suspend`, `resume`, `handback`, `close`, `cancel`), `tl isolation`, `tl gastest`; API reads `/permits` (`board`, `kinds`,
`export`, `isolations`, `gas-tests`); MCP `list_permits`, `get_permit`, `list_isolations`, `list_gas_tests`,
`propose_permit`. A sign-on has no `tl permit` verb: use `tl form record <key> --stage sign_on`.

## Files
- Schema `schema/modules/permits/`; workflows `schema/fixtures/workflows/permits-{permit,isolation}.yaml`.
- `names.py`, `kinds.py`, `kinds_loader.py`, `commands.py`, `handlers/`, `guards.py`, `projectors/`, `views.py`,
  `stage_pin.py`, `shifts.py`, `form_source.py`, `routes.py`, `tools.py`, `cli.py` and `cli_*.py`.

## Names
Tables `cur_permits_permit`, `cur_permits_isolation`, `cur_permits_gas_test`. Permit states: Requested, Approved, Active,
Suspended, Handed back, Closed, Rejected, Cancelled (Lapsed is derived). Isolation states: Applied, Verified, Removed.

## Known limits
- `RequestPermit` and `HandBackPermit` are accepted without the form a kind names (owner question Q12/N1).
- `my_rows` offers the hand-back to the requester or the person named as holder; the command accepts the requester or a
  controller. A holder who did not request the permit sees a row the command refuses.
- A hand-back is not pinned to a permit version, so one begun before a suspension still goes through.
- A day-shift request that is issued only after that shift ended is issued for the later shift that starts the same date
  (the two store the same dates; owner question Q22).
- The issue check is by date: "next shift" asked during a day shift (tonight) stores the same date as "this shift" and
  can be issued during the day. It then ends with the day shift and cannot be revalidated: request a new one.
- A stored readiness result stays as last evaluated; it does not change when a permit expires until the work package is
  evaluated again (Q25).
