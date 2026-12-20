# P2-FIELD-T07a: the web page "My text and chat": bind, confirm, opt out, opt in, end, crew phone

Status: ready (r4 2026-12-19; S2a and S2b merged; the supervisor added the `tl-mod-channel` line to `packages/tl-web/pyproject.toml` and `uv.lock`)
Tier: haiku
Kind: ticket
Review: full (a route that runs six access-worded commands as the signed-in person and shows binding rows)
Labels: web
Depends on: S2b merged (`StartBinding` ... `SetNoticesOnly`, `own_bindings`). The relay toggle and the "send as text" button are T07b (they need S5).
Branch: `p2/field-t07a-web-bind-page`
Worktree: `/home/user/wt/field-t07a`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files to read: `tl_web/preferences.py`, `pages/assignment_acts.py` (the command run), `templates/preferences.html`, `tl_mod_channel/views.py`, `tl_mod_channel/commands.py`, this ticket (6): yes. 2 every interface is in the tree: yes. 3 the tests are listed below: yes. 4 about 200 lines of code, 40 of template, 220 of test, 4 files: yes. 5 no builder-table row: it grants nothing, adds no word and no command; the commands' own checks decide (the route is a form over existing commands, precedent `assignment_acts.py`): yes. 6 no schema, no interface change, no dependency (the pyproject line was added at r4 by the supervisor): yes. 7 yes.
Run `uv sync` first (the installed metadata of `tl-web` must show the new line; `test_declared_dependencies.py` reads it).

## Goal
`GET /web/me/channels` shows the signed-in person's own bindings (adapter, kind word, masked tail, state word, consent word) and the forms to change them; `POST` routes run the six S2b commands as that person with source `web`. Nothing names another person; no address or code is ever echoed after the form.

## Brief references (pasted; README D12, D15; ADR-0036 d1, d5)
Self-service only: a signed-in person binds their own account; an admin may not bind for another and the form has no account field. The address is shown only as `own_bindings` returns it (kind and a masked tail, two characters). A wrong, expired or voided code, and any refusal, show the fixed texts of the module (`tl_mod_channel.handlers.texts`); `ConfirmBinding` returns a result with `events == []` for every failure, and the page treats that as `MSG_BAD_CODE` (no raise). `StartBinding` and `ConfirmBinding` take no idempotency key.

## Interfaces (in the tree)
```python
# tl_mod_channel.views
def own_bindings(conn, account: str) -> list[BindingView]   # BindingView: id, adapter, address_kind, tail, state, consent, relay_opt_in, ...
# tl_mod_channel.commands (all extra="forbid"; scope "company")
StartBinding(address_kind, address, adapter_instance); ConfirmBinding(code); OptOut(binding_id=None); OptIn(binding_id=None)
EndBinding(binding_id); SetNoticesOnly(binding_id)
# tl_web (as preferences.py and assignment_acts.py)
request_person(request) -> str | None ; render(request, name, status=200, **values) ; run_command(ctx, spec, built, principal=, path=) ; command_spec(name) ; csrf.verify ; status_fragment(request, text, status=200, error=...)
```
Adapters the form offers: `tl_core.channels.load_channels()` keys with their `capabilities().address_kind` (a dev run loads the fakes with `TL_CHANNEL_FAKES=1`; with none installed the form says "No text or chat service is set up." and offers nothing).

## Steps
1. `pages/channels.py` (a `web_router()` like `preferences.py`, registered by one line in `routers.py` `PAGE_MODULES`): `GET /me/channels`; `POST /me/channels/start|confirm|opt-out|opt-in|end|notices-only`, each with `dependencies=[Depends(csrf.verify)]`, run in `run_in_threadpool`.
2. Each POST builds the command with `model_validate({"actor": principal.actor, "source": "web", "scope": "company", ...})` from the form (`address_kind` and `adapter_instance` come from the chosen adapter, never typed), runs `run_command`, then answers `303` to the page. A `ValidationError` answers `status_fragment` 422 with the fixed text `Check the form.` (no value echoed). A refusal the commands raise is shown as the mapped text (`WebRoute` does it, as `assignment_acts.py`).
3. `ConfirmBinding`: if the result has no events, show `MSG_BAD_CODE`; else redirect.
4. `templates/channels.html` (extends `base.html`): one block per binding with the six facts as `label: value` lines and the buttons that fit its state (`pending`: the code form; `active`: Stop notices, Notices only, End; opted out: Start again, End; `ended`: none); then the "Add a text number or chat user" form. No JavaScript.
5. A mounted page needs no rail link (as preferences).

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/preferences.py`, `pages/assignment_acts.py` (1 to 60), `templates/preferences.html`, `packages/tl-modules/channel/src/tl_mod_channel/views.py` and `commands.py` (1 to 100), `packages/tl-web/tests/test_preferences_page.py` (the harness use), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-web/src/tl_web/pages/channels.py` (create), `packages/tl-web/src/tl_web/templates/channels.html` (create), `packages/tl-web/src/tl_web/routers.py` (the one row), `packages/tl-web/tests/test_web_channels.py` (create), `docs/reports/P2-FIELD/T07a.md`, `packages/tl-web/tests/test_web_imports.py` (one line in `PAGE_MODULES`, coordinator 13). Not allowed: `pyproject.toml`, `uv.lock`, any command, view, word or other module file.

## Tests to add (`test_web_channels.py`, the `fresh_world` fixture; the fakes injected with `use_services(adapters=lambda: {...})`, clock injected)
Signed out: the sign-in redirect. Signed in as a person: the empty page lists no binding and offers the form; Start with `fake-sms` and a number sends one code to the fake outbox and shows a pending block with a code form and no number; Confirm with the code activates (state `active` shown); three wrong codes void it and show `MSG_BAD_CODE` each time; Stop notices, Start again, Notices only and End change the shown state; an `agent` account behind the cookie is refused (the middleware's 401); a field named `account` or `actor` in the form changes nothing (the command takes the principal); no response body holds the number, the code or a binding id of another account (scan); a second person's page shows only their own bindings; a missing CSRF token is refused; a refusal text is the module's fixed text (one case). The page works with no adapter installed.

## Acceptance
```
uv sync
just check
mkdir -p .gate && just gate packages/tl-web/tests/test_web_channels.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_preferences_page.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T07a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T07a.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the page title and button words: "My text and chat", "Add", "Confirm", "Stop notices", "Start again", "Notices only", "End"; D? opt-out without a binding id (all of the person's live bindings), default yes.

## Escalation triggers
Stop and report *Blocked* if: a command needs a field the form cannot supply; the route would need an access word that does not exist; `run_command` cannot run a module command for a web principal (say what it raises); a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D12, D15 (plan); D27 (r4: T7 split).
