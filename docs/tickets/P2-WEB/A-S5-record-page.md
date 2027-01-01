# A-S5: the record page takes a key, and never says a lapsed permit is Active

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s5` | Worktree `/home/user/wt/web-s5`
After A-T02 (`client.get_permit`), A-T08 (`webroute.page_now`). No owner gate.

## Goal
Notices send `/web/p/{project}/records/{KEY}` (`tl_core/channels/notify/send.py` `link_of`, unchanged). The record page looks up
by id, so every such link is a 404 today. And its state line and Details "Status" row print the stored workflow state: a permit
whose validity has passed reads "Active" (Lapsed is derived only in `tl_mod_permits.views`).

## Context: `src/tl_web/pages/record.py` (abridged)
`record_page`: `record = client.get_record_by_id(record_id)`; `None` or `record["scope"] != f"project:{project}"` is
`not_found_page`. Later `parts = present.record_text.header_parts(record, badges, technical=technical)` (frozen dataclass
`HeaderParts(identity, status, version, mark, rest)`; `replace` is imported). `_details(ctx)` already drops the `Status` row
for `quality.Issue` (line 162). `client.get_record(f"project:{project}", key)` returns the row or `None` (hidden = absent).
`client.get_permit(project, key).row.state` is the shown state; without `permits.view` it raises `ForbiddenError`.

## Do
1. When `get_record_by_id` is `None`, after the project pattern check, try `client.get_record(f"project:{project}", record_id)`.
   None: the one 404, as now. Found: 303 to `/web/p/{project}/records/{row["id"]}` keeping only a known `tab` and
   `mode=technical`. No read for another project.
2. A found row of type `forms.Distribution` (by key or by id; the "form is due" text): 303 to `/web/forms/my?project={project}`.
3. Type `permits.Permit`: the state line's status is `"{state} · as of YYYY-MM-DD HH:MM UTC"` from `get_permit(project,
   record["key"]).row.state` and `webroute.page_now()` (call it as `webroute.page_now()`). If the read raises a mapped error
   (`body_for(exc)` is not None) the status is `""`: no status without the word. The Details rows drop `Status` for permits.
   The stored status appears nowhere on the page's header or Details.

## Allowed paths
`pages/record.py`, `tests/test_web_record_links_by_key.py` (new), pins in `tests/test_web_record_*.py` that break only by this
(list them), `docs/reports/P2-WEB/A-S5.md`.

## Tests (new file)
- `test_a_lapsed_permit_does_not_read_active_on_the_record_page` (F1): an issued permit with `valid_until` in the past, opened
  by id and by key: header says Lapsed with "as of", the page holds no "Active". A reader without `permits.view`: no state word.
- key redirects to id; a restricted key and an unknown key give equal status and body; another project's key is 404; a
  distribution key redirects to `forms/my`.
World: `tl_testkit.permits.permit_world.World` (as `packages/tl-modules/permits/tests/conftest.py`), an app as
`tests/test_registers.py` builds one.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just demo P2-QR`.

## Demo
Clause 1 (key link), clause 4 (lapsed).
