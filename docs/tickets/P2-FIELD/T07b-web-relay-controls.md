# P2-FIELD-T07b: web relay controls: the relay toggle on "My text and chat", the "Send as text" button on a thread message

Status: draft until S5 and S7 and T07a merge (r4 2026-12-19); the names below are copied from the S5 spec, so the first step is to confirm them against the merged code (a stale name is Blocked)
Tier: haiku
Kind: ticket
Review: full (a route that runs a relay command as the signed-in person)
Labels: web
Depends on: S5 merged (`RelayThreadMessage`, `OptInRelay`, `OptOutRelay`); S7 merged (`ThreadMessageView.via`); T07a merged (the page and its template); T10 not required.
Branch: `p2/field-t07b-web-relay-controls`
Worktree: `/home/user/wt/field-t07b`

## Haiku-ability check (`01-tiers.md` section 6), run r4 (re-run when S5 merges)
1 files to read: `pages/channels.py` (T07a), `pages/record_thread.py`, `templates/record/` thread partial, `tl_mod_channel/commands.py` (relay rows), the thread contract view, this ticket (6): yes. 2 the interfaces exist once S5 and S7 are merged: yes then, no now (hence draft). 3 tests listed: yes. 4 about 120 lines of code, 30 of template, 160 of test, 4 files: yes. 5 no builder-table row (a form over existing commands, as T07a): yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
On the page of T07a each binding with consent `opted_in` gets a relay switch (on or off) that runs `OptInRelay` or `OptOutRelay` for that binding. On a record's thread tab, the author's own messages that can be relayed carry a "Send as text" button that runs `RelayThreadMessage` and then shows the count the command returns. Nothing else on the thread tab becomes a form.

## Brief references (pasted; ADR-0038 B; README D16)
Relay is off by default per project (`channel.relay.enabled`); a person chooses each relay; only the author's own message, written in the web, the TUI or the API (not one that carries `via`), not retracted, kind `message`. The relay result says how many readers it went to and how many by each route, never a name. The thread page stays read-only for everything else (`record_thread.py` header).

## Interfaces (S5 spec; confirm first)
```python
RelayThreadMessage(record_id: str, message_id: str)    # word channel.relay.send; scope: the record's project; result: a count by route and reason
OptInRelay(binding_id: str | None = None); OptOutRelay(binding_id: str | None = None)   # word channel.relay.optin; own bindings
# S7: ThreadMessageView.via: Literal["sms", "chat"] | None ; BindingView.relay_opt_in: bool (exists)
```
Whether relay is on for the project: the setting `channel.relay.enabled` read as the page's other settings are (`tl_core.settings` reader; `pages/record.py` shows one example). If it is off, no button is drawn.

## Steps
1. Confirm the three command names and the result shape against `tl_mod_channel/commands.py` and the S5 report; stop if they differ.
2. T07a's page: a relay form per eligible binding (POST `/web/me/channels/relay-on`, `/relay-off`), same pattern as the other POST routes there.
3. The thread tab: a `Send as text` form per eligible message (POST `/web/p/{project}/records/{key}/thread/{message_id}/relay`, csrf, `run_in_threadpool`), answering `303` back to `?tab=thread` with a one-line status of the counts. Eligible means: relay on for the project, the viewer wrote it, `via` is none, not retracted, kind `message` (the list view carries `kinds`).
4. The refusals of the command (off, not the author, marked, retracted) show their fixed text through `status_fragment`.

## Context (read these, nothing else)
`pages/channels.py` (T07a), `pages/record_thread.py`, the thread partial it renders (`grep -rn "thread" templates/record`), `tl_core/threads/contract.py` (365 to 385), `tl_mod_channel/commands.py` (the relay rows), `packages/tl-web/tests/test_web_channels.py` (T07a), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-web/src/tl_web/pages/channels.py` (T07a's file: the two relay routes), `packages/tl-web/src/tl_web/pages/record_thread.py` and its partial template (the button), `packages/tl-web/src/tl_web/templates/channels.html`, `packages/tl-web/tests/test_web_channels_relay.py` (create), `docs/reports/P2-FIELD/T07b.md`. Not allowed: any command, view or word file, `pyproject.toml`.

## Tests to add (`test_web_channels_relay.py`, fakes injected, relay setting switched per project with the settings API the tests use)
Relay off: no button on any message and the relay routes refuse. Relay on: the author sees a button on their own web message and not on a colleague's, a retracted one, a `via` one or a system one; the click relays to an opted-in reader on the fake SMS (one outbox line, at most two segments) and the status shows the counts (no name); a reader without the opt-in gets nothing and the count says so by reason only; the toggle flips `relay_opt_in` (the page reads it back); a non-author POST by hand is refused with the fixed text; csrf required; an agent behind the cookie is refused. The thread page body of another record is unchanged (the only form on the tab is the button).

## Acceptance
```
uv sync
just check
mkdir -p .gate && just gate packages/tl-web/tests/test_web_channels_relay.py packages/tl-web/tests/test_web_channels.py packages/tl-web/tests/test_web_TW1.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T07b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T07b.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? button text "Send as text"; D? status text "Sent to n readers by text or chat" (counts only), default yes.

## Escalation triggers
Stop and report *Blocked* if: a command name or result differs from the spec; the thread view cannot say the viewer wrote the message; relay-on cannot be read without a new helper in a file outside Allowed paths; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D16 (plan); D27 (r4: T7 split).
