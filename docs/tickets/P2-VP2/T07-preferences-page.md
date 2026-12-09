# P2-VP2-T07 — the "My preferences" page and the three Sec8 fixes

Status: ready (r7). S3 merged at d237acb8; Sec8 review done (F1 F2 F3 LO).
Tier: haiku
review: full
Labels: web, core, tests
Depends on: S3 merged (done)
Branch: `p2/vp2-t07-preferences-page`
Approver: none (gate 2 A2 line and the navigation line are present)

## Goal
`GET /web/me/preferences` draws the person's two switches and posts them to the route S3 built (`POST /web/me/preferences`, 303 back here). Plus the three LO findings of the Sec8 review, all in the files this ticket already touches. The rail menu is T07b; the browser storage is T07c.

## Brief references (pasted, abridged)
- ADR-0033 decision 10: the page "My preferences" holds the switch `ui.web.viewer_pane` ("Show the model pane"); it is shown fixed, with one line, when the company locked it. The second switch `ui.web.viewer_navigation` ("Follow records in the model and find records from the model") is drawn only where the pane exists at all for the person: a valid viewer origin, `viewer.pane.allowed` true and the person's own pane switch on; shown fixed when locked. Fixed text: `That setting is fixed by your company.` (`tl_web/preferences.LOCKED`).
- Core (S3, `tl_core/viewer/pane.py`): `user_of(person)`, `configured_origin(conn)`, `value_of`/`resolve` from `tl_core.settings.resolver` (`resolve(conn, key, user=<id>)` has `.value` and `.locked`), constants `KEY_ALLOWED`, `KEY_PERSON_PANE`, `KEY_PERSON_NAVIGATION`; `set_preferences(uow, person, *, pane, navigation)`; `PreferenceLockedError`. `tl_web` may import `tl_core.viewer` but not `tl_core.settings`: so the page reads one new core function.
- Web: `tl_web.app.request_person(request)`; `render(request, template, **vars)`; the pattern of `tl_web/pane.py` (`with request.app.state.ctx.backend(readonly=True) as uow: uow.conn()`); a form posts the hidden field `csrf` (see the sign-out form in `base.html`).

## Build
1. `pane.py`: add `@dataclass(frozen=True) class PreferenceView: pane: bool; pane_locked: bool; navigation: bool; navigation_locked: bool; offer_navigation: bool` and `preference_view(conn, person) -> PreferenceView | None` (`None` for no person). `pane`/`navigation` are the person's resolved values (`resolve(conn, key, user=user)`), `*_locked` its `.locked`, `offer_navigation` = `configured_origin(conn) != ""` and `value_of(conn, KEY_ALLOWED) is True` and `pane`.
2. **F1** (`set_preferences`): before the first write call `require_layer_writer(uow.conn(), person, f"user:{user}")` (`tl_core.settings.permission`), so the own-layer rule is checked in the function and not only in `set_setting`. `set_setting` does not check who writes (its callers do: `settings/service.py` docstring), so this call is the check; `ForbiddenError` is let through (the route's existing error mapping answers it). The test pins that the check runs before any write.
3. `preferences.py`: `GET /me/preferences` (`render` of new `templates/preferences.html`; no project in the path, so no rail). The page: `<h1>My preferences</h1>`, one `<form method="post" action="/web/me/preferences">` with the hidden `csrf`, a radio pair (On, Off) for `viewer_pane` and, when `offer_navigation`, a second pair for `viewer_navigation`, one Save button. A locked switch is drawn as plain text ("Show the model pane: On" and the fixed line) with no input, and its field is not posted. A person who is not signed in gets the existing redirect; an agent the existing 401.
4. **F2** (`_save`): the unreachable no-person branch answers `status_fragment(request, "Sign in first.", 401)`, not the company-lock text.
5. **F3** (`_save`): also catch `SettingLockedError` (the race between the lock check and the write; `tl_core.services.errors`, line 247) and answer the same fixed 403 text as `PreferenceLockedError`.

## Context (read these, nothing else)
`packages/tl-core/src/tl_core/viewer/pane.py`; `packages/tl-web/src/tl_web/preferences.py`; `packages/tl-web/src/tl_web/pane.py`; `packages/tl-web/src/tl_web/templates/base.html`; `packages/tl-web/tests/test_preferences.py`; `docs/reports/P2-VP2/S3.md`
may explore: `packages/tl-core/src/tl_core/settings/permission.py` (one function)

## Allowed paths
- `packages/tl-core/src/tl_core/viewer/pane.py`; `packages/tl-web/src/tl_web/preferences.py`; `packages/tl-web/src/tl_web/templates/preferences.html` (create)
- `packages/tl-web/tests/test_preferences.py` (one test only, orchestrator decision r7: `test_the_route_is_post_only_and_out_of_the_openapi_schema` is renamed `test_the_route_is_get_and_post_and_out_of_the_openapi_schema` and expects verbs `{"GET","POST"}`; the openapi-absence half stays; nothing else in the file changes)
- `packages/tl-core/tests/test_viewer_pane.py` (add); `packages/tl-web/tests/test_preferences_page.py` (create)
- `docs/reports/P2-VP2/T07.md` (create)

## Acceptance
```
just check
just gate packages/tl-core/tests/test_viewer_pane.py packages/tl-web/tests/test_preferences_page.py packages/tl-web/tests/test_preferences.py packages/tl-web/tests/test_preferences_walk.py packages/tl-web/tests/test_pane.py
just gate-pg packages/tl-core/tests/test_viewer_pane.py
```
Expected: clean, `gate: PASS` each. Once each.

## Tests to add
`test_viewer_pane.py`: `preference_view` for a new person (pane on, navigation off, no lock), personal off, locked on and locked off (value and `locked`), `offer_navigation` over origin unset, `allowed` false and pane off, `None` for no person and for an agent; F1: `set_preferences` for a non-person actor still raises `SettingScopeError`, and the layer check is called before a write (a person with a locked key still gets `PreferenceLockedError` with nothing written). `test_preferences_page.py`: the page for a new person (two switches, forms carry the csrf), pane not offered navigation when the pane is not allowed, a locked switch is text with the fixed line and no input, the saved value shows after the redirect, another person's page is unchanged, signed out is the redirect, an agent is 401, a post that loses the lock race (monkeypatch `set_preferences` to raise `SettingLockedError`) answers the fixed 403 and not a 409, the no-person branch answers 401 with "Sign in first." (call `_save` with a request without a person).

## Escalation triggers
Stop and write *Blocked* if: `require_layer_writer` refuses a person for their own user layer (say what it needs); the page needs a `tl_core` import outside `tl_core.viewer` that `test_web_imports.py` does not allow; any path outside Allowed would change.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: Sec8 F1 F2 F3 LO folded here (they sit in `pane.py` and `preferences.py`, which this ticket edits; a separate ticket would collide). F1 is one call of an existing check, not new permission code; the reviewer reads it. The T07 of the plan is split by the section 6 check into T07 (page), T07b (rail menu), T07c (storage keys, width, sign-out).
