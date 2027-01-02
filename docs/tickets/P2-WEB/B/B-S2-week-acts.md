# B-S2: run the weekly plan from the web

Status: ready | kind: piece | agent: builder | review: full, security | Labels: tui, tests | Depends on: B-T03 merged
Branch `p2/register-web-b-s2` off `p2/register` | Worktree `/home/user/wt/web-b-s2` (`uv sync` first)

## Goal
On `/web/p/{project}/weeks`: open this week, commit an IWP, judge it done or missed, close. The same rights and words
as the terminal (`tl_tui/widgets/weekly_screen.py` lines 390 to 582). No new route: replace the two stubs of
`pages/weeks.py` (`week_form`, `week_act`; the POST keeps `Depends(csrf.verify)`).

## Commands (`tl_mod_awp/commands.py` lines 798 to 840)
Run through `tl_api.commands.run_command(ctx, command_spec(name), cmd, principal=, path=)` and nothing else, with
`actor=principal.actor, source="web", scope=f"project:{project}"`. A refusal raised there is rendered by `WebRoute`.
`{command}` is one of `OpenWeeklyPlan`, `CommitIwpToWeek`, `RecordWeekOutcome`, `CloseWeek`; any other is the 404.
Success: `status_fragment(..., "<label>: done", error=False)` with `HX-Refresh: true`.

## Buttons
- Override `_action_views(record_id, actions, version)`; `actions_for` stays `[]`. Closed week: none. Else: `Commit`,
  `Close week` (only if the viewer holds the word), and, when the week shows a commitment, ONE `Done` and ONE `Missed`
  (never a button per commitment: the bar is sticky on a phone).
  Dict keys as `actions.action_views` (`key=""`, `asks=True`); `form_url` =
  `/web/p/{project}/weeks/{week}/do/{command}/form?version=N[&outcome=done|missed]`.
- Word check for Close: `module, word = command_index()["CloseWeek"]`, then `holds_word(conn,
  holder_for_principal(principal), scope=, module=, word=)` (as `uploads.py` line 117). Hiding is not the control:
  the POST is refused by `run_command`.
- Open: a button in `templates/weeks.html` (`extends "log.html"`, block `nav`, `hx-get` form into `#log-panel`), shown
  only when no listed week is not `Closed` and this week is not listed. A project with no week has no row, so it
  cannot be in the action bar.

## Form and POST
Forms use `action_form.html`: `about` = `Week <week>`, `hidden` = `version`, and `outcome` where it applies, `fields`
from `actions.field_views`. Confirm texts: Open `Open week W? It cannot be undone.`; Commit
`A commitment cannot be withdrawn.`; Close as the terminal's. Done is a form too.
- Done and Missed ask the IWP: a `record` field, blank start, options `(iwp_key, "iwp_key · state or outcome")` of
  `plan.commitments`. The POST body carries `iwp` and every POST check below stays; the form GET takes no `iwp`.
- Commit asks IWP (required), hours, foreman (optional line). IWP is a `record` field whose options are
  `(number, "number · title")` of `client.list_iwps(project, state=s, limit=500)` for `Issued` and `In progress`,
  less those whose number is an `iwp_key` of the shown commitments. Foreman label:
  `Foreman (user:name; empty: the IWP's own)`.
- Missed asks the reason: a `record` field, options `(key, humanized label)` of `client.list_miss_reasons` (use
  `weekly_text.reason_labels`). Done sends no reason.
POST order, the form GET the same (a GET takes the values from the query):
1. project name, command name, `week` matching `\d{4}-W\d{2}` ASCII and `date.fromisocalendar(y, w, 1)` valid: else 404.
2. Open: read `list_weekly_plans` first (no view word: the 404 for every week); `week` must be `iso_week(site_today(ctx, project))[1]` (`tl_mod_awp.handlers.week`), else status 409
   `look at the page again`; `week` listed and `Closed`: 409 `This week is closed already.`; any listed week not `Closed`: 409 `A week is open already.` `week_start` = that Monday.
3. Others: `plan = client.get_weekly_plan(project, week)` (missing or hidden raises the one 404). Posted `version`
   (ASCII digits, at most `actions.MAX_VERSION_DIGITS`) must equal `plan.version`, else 409 `the week changed since this
   was shown; look again`; send it as `expected_version`.
4. IWP KEY resolves to an id only among, as the viewer: for `RecordWeekOutcome`, `plan.commitments` (`iwp_key` to
   `iwp_id`); for Commit, the picker list above. Else the one 404. `RecordWeekOutcome` checks only "in the plan".
A pydantic refusal (bad hours) is shown, nothing written.

## Context
`pages/weeks.py`, `log.py` (`_selected_context`, `_action_views`), `actions.py` lines 140 to 190 and 274 to 400,
`templates/{log,action_form,actions}.html`, `static/tl.js` lines 60 to 130 (one form at a time, list inert while
sending: already so), `tl_mod_awp/handlers/week.py`, `tests/test_web_weeks.py`.

## Allowed paths
- `packages/tl-web/src/tl_web/{pages/weeks.py,templates/weeks.html}`, `packages/tl-web/tests/{test_web_weeks_acts.py,
  test_web_weeks.py}` (the second only for its no-button pins), `docs/reports/P2-WEB/B-S2.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_weeks_acts.py packages/tl-web/tests/test_web_weeks.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_plain_walk.py packages/tl-web/tests/test_web_csrf.py -q
```
## Tests to add
A plain user opens, commits, judges done and missed; a controller closes and the PPC shows; a plain user sees no Close
and their POST writes no event; stale version, closed week, second open, wrong week for Open and bad week `2026-W99`
are refused with no event; a hidden IWP key and an unknown one give byte-equal answers on Commit and outcome; an IWP
key of another week's plan is the 404; a missed reason outside the list is refused; no CSRF token is 403.

## Escalation triggers
- Any edit outside Allowed paths (`tl.js`, `log.html`, `action_ui.py`, a route list, `walk.py`): stop.
