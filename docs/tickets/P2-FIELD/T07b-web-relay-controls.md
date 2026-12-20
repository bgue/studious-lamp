# P2-FIELD-T07b: web relay controls: the relay switch on "My text and chat", the "Send as text" button on a thread message

Status: ready (r5 2026-12-20; S5, S7, T07a, T10 merged; every name below was read from the merged tree on `p2/field` `e6dc8d0c2`; a name that differs is Blocked)
Tier: haiku
Kind: ticket
Review: full (a route that runs a relay command as the signed-in person)
Labels: web
Depends on: S5 (`RelayThreadMessage`, `OptInRelay`, `OptOutRelay`, `RelayResult`), S7 (`ThreadMessageView.via`), T07a (the page), T10 merged. T13 and T14 (clause 6 and 9) use the route this ticket adds.
Branch: `p2/field-t07b-web-relay-controls`
Worktree: `/home/user/wt/field-t07b`

## Haiku-ability check (`01-tiers.md` section 6), re-run r5 against the merged tree
1 files to read besides `AGENTS.md` and this ticket: `pages/channels.py` (T07a), `pages/record_thread.py`, `templates/channels.html`, `templates/record/thread.html`, `tests/test_web_channels.py` (helpers), `tests/test_web_record_tabs.py` (the thread fakes) = 6: yes. 2 every interface exists (below): yes. 3 tests listed: yes. 4 about 110 lines of code, 25 of template, 170 of test, 5 files: yes. 5 no core-table row (forms over merged commands, the access check is the command's and `run_command`'s): yes. 6 no schema, dependency or public-interface change: yes. 7 yes.
Facts that changed since r4: the thread tab is one `<pre>` of text lines built by `tl_web.present.thread_text.message_lines`, not a list of messages, so the buttons are a separate list under it; the POST route cannot live in `record_thread.py` (a tab module is loaded lazily on the first record page and has no `router`), so all three routes live in `pages/channels.py`, which is in `PAGE_MODULES`; the record routes take the record id, not the key; the Sec-1 route fence (`test_channels_inbound_fence.py`, `OWN_BINDINGS_ROUTES`) flags any route constant that contains `/channels` unless listed, so the two new routes are `/me/relay/on` and `/me/relay/off` (no `/channels`) and that test file is not edited; a relay switch cannot read the effective state (see Notes) so it follows the column.

## Goal
On the page of T07a each binding that is `active` with consent `opted_in` gets one relay button: "Turn on relay texts" when `relay_opt_in` is false, "Turn off relay texts" when true. On a record's thread tab, each of the viewer's own web-written messages that may be relayed gets a "Send as text" form below the text; a click runs `RelayThreadMessage` as the signed-in person and returns to the tab with a count. Nothing else on the thread tab becomes a form.

## Brief references (pasted; ADR-0038 B; README D16, D28)
Relay is off by default per project (`channel.relay.enabled`); a person chooses each relay; only the author's own message, written in the web, the TUI or the API (not one that carries `via`), not retracted, kind `message`. The result says how many readers it went to and how many were not sent, never a name. Opt-in to relay needs an `active` binding that has opted in to notices; STOP still wins. The thread page stays read-only for everything else.

## Interfaces (merged; copy, do not rename)
```python
# tl_mod_channel.commands (all extra="forbid"; scope as noted; actor and source come from the principal)
RelayThreadMessage(record_id: str, message_id: str)     # scope "project:<id>" of the record; word channel.relay.send
OptInRelay(binding_id: str | None = None)               # scope "company"; word channel.relay.optin; a named binding that cannot take relay is refused (fixed text)
OptOutRelay(binding_id: str | None = None)              # scope "company"
# tl_mod_channel.handlers.relay
class RelayResult(CommandResult): by_route: dict[str, int] = {}; not_sent: dict[str, int] = {}     # counts only
MSG_OFF = "sending a thread message as text is not switched on for this project"
MSG_NOT_RELAYABLE = "that message cannot be sent as text"      # one text for every other refusal
# tl_mod_channel.views.BindingView: binding_id, key, account, adapter, address_kind, masked_tail, state, consent, relay_opt_in: bool
# tl_core.threads.queries.ThreadPage: enabled, messages: list[ThreadMessageView], kinds: list[str] (same order), seqs, next_before
# ThreadMessageView: message_id, record_id, author ("user:<name>"), body, posted_at, edited, retracted, via: "sms" | "chat" | None   (no kind field, no binding id)
# tl_web.reads.WebReadClient.get_setting(key, *, project=None) -> SettingView; the value is `.effective.value`
# tl_web.app.request_person(request) -> "user:<name>" | None ; tl_web.webroute.status_fragment(request, text, status)
# tl_web.pages.channels (T07a): router, _submit(request, name, fields) -> CommandResult | None (company scope), _by_binding(request, form, name, *, optional), PAGE = "/web/me/channels"
```
`tl_api.commands.run_command` returns the handler's own `RelayResult` (a replay of an idempotency key would return a plain `CommandResult`: count 0 then).

## Steps
1. `pages/channels.py`: (a) `_submit` gets a `scope: str = COMPANY` keyword used in the model data; (b) two routes `POST /me/relay/on` and `POST /me/relay/off` (csrf, `run_in_threadpool`) calling `_by_binding(request, form, "OptInRelay" | "OptOutRelay", optional=False)`; (c) `POST /p/{project}/records/{record_id}/thread/{message_id}/relay` (csrf): check `PROJECT_ID.fullmatch(project)` (from `tl_web.app`, else the 404 page), run `RelayThreadMessage` with `scope=f"project:{project}"` through `_submit`, then answer `303` to `/web/p/{project}/records/{quote(record_id)}?tab=thread&sent=<n>&notsent=<m>` with `n = sum(result.by_route.values())` and `m = sum(result.not_sent.values())` when `isinstance(result, RelayResult)`, else 0 and 0. A refusal is raised, not caught: `WebRoute` shows the command's fixed text through `status_fragment`. The form posts only `csrf`; the ids come from the path.
2. `_block(view)` gets `relay`: `{"path": "/web/me/relay/on" or "/web/me/relay/off", "label": ..., "aria": label + key}` only when `view.state == ACTIVE and view.consent == "opted_in"`, else `None`; `channels.html` draws it as one small form with the hidden `binding_id` and `csrf`, as the other buttons.
3. `pages/record_thread.py::_thread`: after `lines`, find the eligible messages: `kind == "message"` (from `page.kinds`), `message.author == request_person(ctx.request)`, `message.via is None`, `not message.retracted`, and `page.enabled`. Only when at least one is found, read `ctx.client.get_setting("channel.relay.enabled", project=ctx.project).effective.value is True` (so a tab with no such message makes no extra read); when on, return `relay_forms=[{"action": f"/web/p/{project}/records/{record_id}/thread/{message_id}/relay", "when": clock(posted_at), "excerpt": first 40 characters of the body}]` and, from `?sent=` and `?notsent=` (each only when it is 1 to 4 digits), `relay_status="Sent as text to <n> readers. <m> not sent."`; otherwise `relay_forms=[]` and `relay_status=""`. Never put another query value on the page.
4. `templates/record/thread.html`: below the existing lines, `relay_status` as a `<p>` and, per form, a `<form method="post">` with the hidden `csrf`, the `when` and the `excerpt` as text and one `<button type="submit" aria-label="Send as text <when>">Send as text</button>`. Nothing is drawn when `relay_forms` is empty.

## Notes (not for the implementer to change)
The page shows the relay column, which an opt-out does not clear: after `STOP` then `START` a binding reads "relay on" while relay does not reach it (event order governs, S5 deviation 1; DEFERRED row "relay column projector"). Pressing "Turn off" then "Turn on" writes a new opt-in. State this in the report; do not work around it.

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/pages/channels.py`, `packages/tl-web/src/tl_web/pages/record_thread.py`, `packages/tl-web/src/tl_web/templates/channels.html`, `packages/tl-web/src/tl_web/templates/record/thread.html`, `packages/tl-web/tests/test_web_channels.py` (helpers 1 to 60), `packages/tl-web/tests/test_web_record_tabs.py` (the fakes, 100 to 180), `docs/reports/P2-FIELD/{S5,T07a}.md`, `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-web/src/tl_web/pages/channels.py`, `packages/tl-web/src/tl_web/pages/record_thread.py`, `packages/tl-web/src/tl_web/templates/channels.html`, `packages/tl-web/src/tl_web/templates/record/thread.html`, `packages/tl-web/tests/test_web_channels_relay.py` (create), `packages/tl-web/tests/test_web_record_tabs.py` (only if its fake page lacks a field the tab now reads: add the field to the fake, list it in the report), `docs/reports/P2-FIELD/T07b.md`. Not allowed: any command, view, word or fence file, `PAGE_MODULES`, `pyproject.toml`.

## Tests to add (`test_web_channels_relay.py`; the fake SMS injected with `use_services` as `test_web_channels.py` does; no network)
Page: a binding `active` and `opted_in` shows "Turn on relay texts"; after the click it shows "Turn off relay texts" (the page reads the column back); a pending, notices-only, ended or opted-out binding shows no relay button; a non-owner's binding id posted to the route answers like a made-up id (the command's unknown text) and changes nothing; csrf is required on both routes; an agent behind the cookie is refused.
Thread tab (with `WebReadClient.thread_page` and `get_setting` faked as `test_web_record_tabs.py` fakes the reads; pages built from `ThreadPage` and `ThreadMessageView`): relay off: no form; relay on: a form for the viewer's own web message and none for a colleague's, a retracted one, one with `via`, or a `system`, `dispatch` or `reminder` kind; no form and no setting read when the viewer wrote nothing; the tab's only forms are those; `?sent=2&notsent=1` shows the status line, `?sent=x` and `?sent=99999` show none; the `excerpt` is escaped.
Route (real world: threads switched on for the record type through the settings the thread tests use, `channel.relay.enabled` switched on for the project, a message posted with `PostThreadMessage`): the author's click relays to an opted-in reader bound on the fake SMS (one outbox line, at most two segments, ends with the record link) and answers 303 with `sent=1`; a reader without the opt-in is counted in `notsent` and gets nothing; a non-author's POST by hand, a retracted message and a missing message answer the fixed `MSG_NOT_RELAYABLE` text with no outbox line; relay off answers `MSG_OFF`; csrf is required; an agent behind the cookie is refused; a record the viewer cannot read answers as one that does not exist. The status and body are the same for a missing record id and a hidden one.

## Acceptance
```
uv sync --all-packages
just check
mkdir -p .gate && just gate packages/tl-web/tests/test_web_channels_relay.py packages/tl-web/tests/test_web_channels.py packages/tl-web/tests/test_web_record_tabs.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_plain_walk.py packages/tl-core/tests/test_channels_inbound_fence.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T07b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T07b.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? button texts "Send as text", "Turn on relay texts", "Turn off relay texts"; D? status text "Sent as text to n readers. m not sent." (counts only), default yes; D? the three routes live in `pages/channels.py`.

## Escalation triggers
Stop and report *Blocked* if: a name above differs from the merged code; the web test world cannot switch threads on for a record type or post a message with the commands and settings the thread tests use; the thread view cannot say the viewer wrote the message; a file outside Allowed paths must change (the fence test in particular); two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D16, D27 (plan); D28 (S5 defaults); r5: routes in `pages/channels.py`, no fence edit, the column caveat above.
