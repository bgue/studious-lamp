# A-S2: sign-in keeps the address of a linked page

kind: piece | tier: builder | review: full (security) | Branch `p2/register-web-s2` | Worktree `/home/user/wt/web-s2`
**Owner gate A-G2** (the list below): built on the branch, **merged only after the owner's yes**. Depends on nothing.

## Goal
Signed out, a link from a text keeps its address through sign-in. Today only scan paths survive.

## Context
`src/tl_web/app.py` (abridged): `SCAN_NEXT = re.compile(r"/web/q/[A-Z0-9]{16}")`; `safe_next(value)` returns value only on its
`fullmatch`; `bounce_location(path)` is used by `WebHeadersMiddleware` only `if scan and status == 303`. The 303 to
`/web/sign-in` comes from `tl_api/auth.py` (do not edit); the middleware rewrites its `Location`. `templates/sign_in.html`
gets `next`. `tests/test_sign_in_next.py` (`BAD` holds `/web/p/P123/rfis`: stays bad).
The one-use review link is `/web/forms/t/{template}?project={p}&fill={20 hex}`. It is bound to the account: `link.redeem`
(`tl_core/channels/formfill/link.py`) refuses another account and leaves the link unused; `pages/forms.py` `_linked_answers`
passes the signed-in actor. So it may survive sign-in (test `test_web_forms_link.py` line 130 holds that).

## Do
1. `safe_next`: a closed list, each `fullmatch` (the A-G2 block, exactly):
```python
_P = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"  # a project id
_K = _P  # a record key or template id
NEXT_PATTERNS = (
    re.compile(r"/web/q/[A-Z0-9]{16}"),
    re.compile(rf"/web/p/{_P}/records/{_K}"),
    re.compile(rf"/web/p/{_P}/today"),
    re.compile(rf"/web/p/{_P}/my-work"),
    re.compile(rf"/web/p/{_P}/assignments/{_K}"),
    re.compile(rf"/web/p/{_P}/travelers/{_K}"),
    re.compile(rf"/web/forms/my\?project={_P}"),
    re.compile(rf"/web/forms/t/{_K}\?project={_P}(&fill=[0-9a-f]{{20}})?"),
    re.compile(rf"/web/forms/for/{_K}\?project={_P}(&stage=[a-z_]{{1,32}})?"),
)
```
2. The bounce adds `next` for every listed address (path plus `?` plus raw query, ASCII only), not only scan. The scan
   behaviour (upper-casing, no-referrer) stays byte for byte. A value that does not match is not echoed. No read of any record.
3. `sign_in.html`: when `next`, under the form `<p><a href="{{ next }}">Already signed in? Open the page</a></p>` (no `id`).
   The cookie is strict and is not sent on a link from another app; this click is same-site, so it is.

## Allowed paths
`app.py` (not `home`), `templates/sign_in.html`, `tests/test_sign_in_next.py`, `tests/test_web_deep_links.py` (new),
`docs/reports/P2-WEB/A-S2.md`. Pins in other `tests/test_web_*.py` that break only by this behaviour may be updated and listed.

## Tests (`test_web_deep_links.py`)
Every listed `next` round-trips sign-in; `//x`, `https://x`, `/web/../x`, `/api/x`, `%2f%2fx`, a newline, a `fill=` of 19 or 21
characters or with another parameter give none; the sign-in page for a hidden key and an unknown key differs only in the echoed
key; a signed-out record GET and a signed-out `fill=` link bounce with `next`, and the link is still unused afterwards.

## Gate
`just check`; `just gate packages/tl-web/tests`; `just demo P2-QR`.

## Demo
Clause 1 (bounce).
