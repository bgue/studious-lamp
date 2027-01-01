# A-S2: a link from a text opens the record

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s2` | Worktree `/home/user/wt/web-s2` | After A-S0

## Goal
Notices send `/web/p/{project}/records/{KEY}` (`tl_core/channels/notify/send.py` `link_of`, unchanged). Today the record page looks up by
id, so that link is a 404 for everyone, and signed out `next` keeps only scan paths. Fix both.

## Context
`src/tl_web/app.py` (abridged):
```python
SCAN_NEXT = re.compile(r"/web/q/[A-Z0-9]{16}")
def safe_next(value: str) -> str: return value if SCAN_NEXT.fullmatch(value) else ""
def bounce_location(path: str) -> bytes   # used by WebHeadersMiddleware only `if scan and status == 303`
```
The 303 to `/web/sign-in` comes from `tl_api/auth.py` (do not edit); the middleware rewrites its `Location`.
`src/tl_web/pages/record.py` `record_page` (abridged): `record = client.get_record_by_id(record_id)`; `None` or another scope
is `not_found_page`. `src/tl_web/reads.py`: `get_record(scope, key) -> dict | None` (hidden and absent alike).
`templates/sign_in.html` gets `next`. `tests/test_sign_in_next.py` (`BAD` holds `/web/p/P123/rfis`: stays bad).

## Do
1. `record_page`: when `get_record_by_id` is `None`, try `client.get_record(f"project:{project}", record_id)`; if found, 303 to
   `/web/p/{project}/records/{row["id"]}` keeping only a known `tab` and `mode=technical`; else the one 404, as now. Do this after
   the project pattern check. No read for another project.
2. `safe_next`: a closed list, each `fullmatch`. `P` = `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`, `K` = the same class:
   the scan path; `/web/p/P/records/K`; `/web/p/P/today`; `/web/p/P/my-work`; `/web/p/P/assignments/K`; `/web/p/P/travelers/K`;
   `/web/forms/my?project=P`; `/web/forms/t/K?project=P`; `/web/forms/for/K?project=P` with optional `&stage=[a-z_]{1,32}`.
   Any other query (for example `fill=` tokens) is no match.
3. The bounce adds `next` for every listed path (path plus raw query, ASCII only), not only scan. The scan behaviour
   (upper-casing, no-referrer) stays byte for byte. A value that does not match is not echoed.
4. `sign_in.html`: when `next`, under the form `<p><a href="{{ next }}">Already signed in? Open the page</a></p>` (no `id`).
   A strict cookie is not sent on a link from another app; this click is same-site, so it is.
## Allowed paths
`app.py`, `pages/record.py`, `templates/sign_in.html`, `tests/test_sign_in_next.py`, `tests/test_web_deep_links.py` (new),
`docs/reports/P2-WEB/A-S2.md`. Pins in other `tests/test_web_*.py` that break only by this behaviour may be updated and listed.

## Tests
`test_web_deep_links.py`: key redirects to id; restricted key and unknown key give equal status and body; another project's key 404;
every listed `next` round-trips sign-in; probes `//x`, `https://x`, `/web/../x`, `/api/x`, `%2f%2fx`, newline, `fill=` give none; the
sign-in page answer for a hidden key and an unknown key differs only in the echoed key; signed-out record GET bounces with `next`.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just demo P2-QR`.

## Demo
Clause 1.
