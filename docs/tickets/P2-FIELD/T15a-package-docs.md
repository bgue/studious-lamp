# P2-FIELD-T15a: package docs: `tl-mod-channel` README and AGENTS, `tl_core.channels` in the `tl-core` README and AGENTS

Status: ready (r5 2026-12-20; every piece is merged; the facts below were read from the merged tree on `p2/field` `e6dc8d0c2`)
Tier: haiku
Kind: ticket
Review: lite (docs with a provided test)
Labels: docs
Depends on: all pieces and tickets T01 to T14 merged for the final text; it can start earlier on everything but the demo lines (the facts below do not change). T15b is its twin.
Branch: `p2/field-t15a-package-docs`
Worktree: `/home/user/wt/field-t15a`

## Haiku-ability check (`01-tiers.md` section 6), run r5
1 files to read: the two current channel docs, the `tl-core` README (170 lines) and AGENTS, `packages/tl-modules/channel/src/tl_mod_channel/module.py`, this ticket (6): yes. 2 interfaces exist: yes (docs only). 3 a provided test: yes (`provided/test_channel_docs_pkg.py.txt`). 4 about 150 lines of prose in 4 files plus the 72-line test: yes. 5 no core-table row (docs): yes. 6 no schema, dependency or interface change: yes. 7 a reviewer verifies from the diff and the gate: yes.

## Goal
The package docs of the field channel say what is there now, not what S2a declared. `packages/tl-modules/channel/README.md` (rewrite, at most 150 lines; its current text says "no command, no handler" and `CHANNEL_COMMANDS = ()`, now false), `packages/tl-modules/channel/AGENTS.md` (replace the last stale line, add the rules below), `packages/tl-core/README.md` (a new section "Channels (`tl_core.channels`)" of at most 35 lines) and `packages/tl-core/AGENTS.md` (the rules below as at most 8 new lines at the end).

## Facts to write (all confirmed on the merged tree; do not add others, do not paste code)
Module `tl-mod-channel` (entry point `throughline.modules` / `channel`; template `docs/templates/package-readme.md`; keep its sections Public interface, Depends on / used by, Commands, Configuration, Rules, Status):
- Records and events: as the current README (`channel.Binding`, code `BND`, states, consents, the eight `Binding.*` events and three `Channel.*` events, no address, body, record id or key in a payload; seven `ch_*` operational tables; settings `channel.*` of `schema/settings/platform.yaml`, 21 keys; words `channel.view`, `channel.bind`, `channel.relay.send`, `channel.relay.optin`, `channel.end`; reserved source prefix `channel:`). Keep these paragraphs short and link `docs/modules/channel/README.md` (T15b) for depth.
- Nine commands, all self-service, all `delegation: excluded:reserved`, none proposable (`module.py: CHANNEL_COMMANDS`): `StartBinding`, `ConfirmBinding`, `OptOut`, `OptIn`, `EndBinding`, `SetNoticesOnly` (word `channel.bind`; ending another account's binding also needs `channel.end`), `RelayThreadMessage` (word `channel.relay.send`), `OptInRelay`, `OptOutRelay` (word `channel.relay.optin`). No command takes an account: the actor is the person. `StartBinding` and `ConfirmBinding` take no idempotency key.
- Reads: `tl_mod_channel.views.own_bindings(conn, account)` and `all_bindings(conn, actor)` (admin only; the address is never returned, only a masked tail). CLI group `channel` (`tl_mod_channel.cli:channel_app`): `tl channel bindings` (own; `--all` for an admin), `tl channel status` (counts by kind, units and money against the caps, admin only; stands for `tl report channel`), and `tl channel relay send KEY MESSAGE_ID --project P`, `relay optin`, `relay optout` (`--actor` works on a ledger file only, ADR-0009). Web: `/web/me/channels` "My text and chat" (`tl-web`, T07a) with the relay switch and the thread "Send as text" button (T07b).
- Files: `handlers/` (`start`, `confirm`, `consent`, `relay`, `proof`, `hashing`, `phones`, `purge`, `texts`, `common`), `optout.py` (`apply_opt_out`, `apply_opt_in`: core imports no module, so the caller passes these in; `ReceiveEnv.opt_out` and `.opt_in`), `projectors/binding.py`, `views.py`, `report.py`, `cli.py`, `cli_relay.py`, `names.py`.
- Known gaps (one line each, link `docs/build-spec/DEFERRED.md` once T15b's rows exist): the relay column is not cleared by an opt-out (event order governs; `tl channel bindings` can read "relay on" after STOP and START); `get_record`, `get_record_by_id` and `link_trace` still return a Binding row (UI only); `Binding.Created` (account, keyed hash) is served by `record_history`, `/events`, SSE and webhooks to any company reader (owner question Q8); `purge_due` and the `ch_notice` and `ch_meter` purge are not wired into any worker.
- Depends on: `tl-core`, `tl-schema`, `tl-adapters`. Used by: `tl-web` (the page), `tl-cli`, the demo (`dev/demos/p2_field_world.py`), the tests of `tl-core`.
Rules for the module AGENTS (add; keep the first five lines, replace "Module commands, handlers and routes belong to later pieces; S2a has none."): never write a command that takes an account or an address of another person (D12); every channel command is `excluded:reserved` (an agent has no way in); a command that sends (`RelayThreadMessage`) is the last write of its unit, because a rollback after the send repeats it; commands run inbound only through `tl_core.channels.act.act_as_person`, never by importing a handler; the refusal texts are fixed (`handlers/texts.py`) and never name the cause of a hidden or missing record.
Core `tl_core.channels` (README section, then AGENTS):
- Contract and helpers: `types.py` (frozen adapter contract), `registry.py` (`load_channels`, fakes only with the dev flag `TL_CHANNEL_FAKES=1`), `reserved.py`, `grammar.py` (`parse_line`), `limits.py` (pure: `segments`, `cap_state`, quiet hours), `resolver.py` (assignee text to account, exact match), `act.py` (`act_as_person`, the one gated path that runs a command as a bound person), `service.py` (a thin door over `notify`).
- `notify/` (the notifier: `templates`, `classes`, `caps`, `meter`, `send`, `reply`, `fanout`, `feed`, `sources`, `worker`): fixed templates only (key, kind word and link), classes `safety` / `blocking` / `fyi`, per-person and per-record caps, quiet hours, one notice record written and counted before the send, the clock injected; the web feed carries whatever a cap, quiet hours, an opt-out or a failed send stops. `inbound/` (`receive` is the one door; `ReceiveEnv`), `relay/` (option B), `stopwork/` (`HALT`, `Y` or the press, tier A only).
- AGENTS rules to add: `receive` is the only trust boundary and nothing outside `tl_core/channels/` and `tl_testkit` may call it (the fence test `test_channels_inbound_fence.py`, Sec-1); `act_as_person` is the only way an inbound text runs a command; core imports no module, the module's functions are passed in through `ReceiveEnv`; a notice is recorded and counted before it is sent, and `fanout.safety` is called last in its unit (a rollback after a send repeats it); no template holds record text; with `channel.kill_switch` on, an opt-out word is still applied and everything else, `HALT` included, is returned `killed`; nothing reads the wall clock (inject `NoticeEnv.clock`); an address, a body, a record id or a key is never in an event payload.

## Steps
1. Copy `provided/test_channel_docs_pkg.py.txt` byte-identically to `tests/tools/test_channel_docs_pkg.py`.
2. Rewrite and extend the four files from the facts above; run the test; fix the text, never the test (a defect in the test is Blocked).

## Context (read these, nothing else)
`packages/tl-modules/channel/README.md`, `packages/tl-modules/channel/AGENTS.md`, `packages/tl-modules/channel/src/tl_mod_channel/module.py`, `packages/tl-core/README.md`, `packages/tl-core/AGENTS.md`, `docs/templates/package-readme.md`, `docs/tickets/P2-FIELD/provided/test_channel_docs_pkg.py.txt`.

## Allowed paths
`packages/tl-modules/channel/README.md`, `packages/tl-modules/channel/AGENTS.md`, `packages/tl-core/README.md`, `packages/tl-core/AGENTS.md`, `tests/tools/test_channel_docs_pkg.py` (create, from the provided copy), `docs/reports/P2-FIELD/T15a.md`. Not allowed: any source file, `docs/adr/**` (the status lines of ADR-0035 to ADR-0038 ride the owner's G0 acceptance commit), `docs/modules/**` and `docs/runbooks/**` (T15b).

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_channel_docs_pkg.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T15a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T15a.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Tests to add
`tests/tools/test_channel_docs_pkg.py` (provided, byte-identical): no model name, no stale phrase, every cited path exists, the module README names every command and surface and stays at 150 lines, the module AGENTS keep four rules, the core docs name the channel package and its doors.

## Decision envelope
D? the module README is rewritten whole (the S2a text is stale), default yes; D? no code block longer than 5 lines.

## Escalation triggers
Stop and report *Blocked* if: a fact above does not match the merged code; the provided test fails for a reason the text cannot fix; a file outside Allowed paths must change.

## Blocked
(implementer writes here)

## Decision
README D5 (docs ticket T15, split r5 by checklist item 4).
