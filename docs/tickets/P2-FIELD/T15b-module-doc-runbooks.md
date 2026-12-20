# P2-FIELD-T15b: module doc `docs/modules/channel/README.md` and runbooks (pre-live checklist, kill switch, hash-key pointer)

Status: ready (r5 2026-12-20; facts read from the merged tree on `p2/field` `e6dc8d0c2`)
Tier: haiku
Kind: ticket
Review: lite (docs with a provided test)
Labels: docs
Depends on: none to start; the final text should be read once T07b is merged (only the "Surfaces" line about the relay buttons). T15a is its twin and is disjoint.
Branch: `p2/field-t15b-module-doc-runbooks`
Worktree: `/home/user/wt/field-t15b`

## Haiku-ability check (`01-tiers.md` section 6), run r5
1 files to read: `docs/modules/quality/README.md` (format), `docs/runbooks/channel-hash-key.md`, `docs/templates/runbook.md`, `schema/settings/platform.yaml` (the `channel.*` keys), this ticket (5): yes. 2 interfaces exist: yes (docs only). 3 a provided test: yes (`provided/test_channel_docs_runbooks.py.txt`). 4 about 250 lines of prose in 4 files plus the 72-line test: yes. 5 no core-table row: yes. 6 no schema, dependency or interface change: yes. 7 reviewable from the diff and the gate: yes.

## Goal
The operator and the owner can read, without the code, what the field channel does, what is not built, and what must be true before a live provider is connected.

## Files
1. `docs/modules/channel/README.md` (new, at most 200 lines, in the format of `docs/modules/quality/README.md`: Purpose, Record types, Events, Commands, Visibility, Surfaces, Settings, Not built yet, Related).
2. `docs/runbooks/field-channel-prelive.md` (new; template `docs/templates/runbook.md`: Purpose; When to use; Before you start; Steps; Verify; Roll back; Related). The G8 pre-live checklist.
3. `docs/runbooks/channel-kill-switch.md` (new, same template, at most 50 lines).
4. `docs/runbooks/channel-hash-key.md` (edit: add one line to "Related" pointing at `docs/runbooks/field-channel-prelive.md`; nothing else).

## Facts (confirmed on the merged tree; use no others)
Module doc:
- Purpose: self-service text (SMS) and chat bindings for people, fixed-template notices, a short inbound grammar, HALT for tier A, and an option-B relay of a thread message. The brief and ADRs: `docs/adr/0035` to `0038` accepted; `docs/adr/0039` (provider and region) proposed.
- One record type `channel.Binding` (code `BND`); the address is never stored in clear (keyed hash plus a masked tail, hash-key runbook); the eight `Binding.*` and three `Channel.*` events carry no address, body, record id or key; seven `ch_*` operational tables.
- Commands (nine, all `excluded:reserved`): `StartBinding`, `ConfirmBinding`, `OptOut`, `OptIn`, `EndBinding`, `SetNoticesOnly`, `RelayThreadMessage`, `OptInRelay`, `OptOutRelay`. Words: `channel.view`, `channel.bind`, `channel.relay.send`, `channel.relay.optin`, `channel.end`.
- Visibility: a person sees only their own bindings; an admin sees masked rows; hidden, unknown and missing keys all get the same fixed text "no record was found for that key".
- Surfaces: `tl channel bindings|status|relay`, `/web/me/channels` (My text and chat), the thread "Send as text" button and the relay switch (T07b), the notice lines a stop kept from sending (read by `tl_core.channels.notify.feed`, shown on the record), inbound `receive` (no route yet: G8).
- Settings: list every `channel.*` key of `schema/settings/platform.yaml` in one table (key, default, one-line meaning); the test checks that each key appears.
- Not built yet (one line each): the provider route, verifier and listener (G8); `purge_due` and the notice and meter purge are not wired into a worker; the relay column does not follow STOP and START (event order governs); the per-address reply limit; send-after-commit; tier B; a stop button on notices; a role-addressed admin alert; relaying a colleague's message; the CLI thread text. Link `docs/build-spec/DEFERRED.md` for the rows.
Pre-live runbook (title "Field channel: before a live provider"):
- Purpose: the checklist to finish before any real number receives a text. Nothing here is run by the build; the confidentiality walk rows are written, not run: `tests/confidentiality/test_field_walk.py` has the rows, run them on both databases at G8 (say "not run" where they have not been).
- Steps (numbered): 1 Postgres suite: `just gate-pg` on the touched directories, then the whole parity suite on a quiet slot, and the field walk on Postgres. 2 Provider and region: pick under `docs/adr/0039`, record the region and data location, legal questions L1 to L7 of that ADR answered by the owner. 3 Hash-key custody: `docs/runbooks/channel-hash-key.md`, owner question Q8 (who holds the key, rotation, backup); the key is never in the repo. 4 G8 route preconditions: the provider route, the signature verifier and the listener merged and security reviewed; the route must not acknowledge the provider for a message `receive` returned as `killed` (so the provider retries after the switch is off) and must not run on the web; the per-address reply limit row and the send-after-commit row are closed or accepted by the owner. 5 Kill switch rehearsal: `docs/runbooks/channel-kill-switch.md`; the verifier checks that STOP is still applied while killed. 6 Caps: set `channel.notices.per_person_per_day`, `channel.spend.monthly_cap_usd` and `channel.volume.monthly_cap_units` for the project; check the alert at `channel.spend.alert_percent` reaches the admin. 7 Dry run with the fakes only, then one owner number.
- Verify: each step has one command or one file to look at; Roll back: set `channel.kill_switch` on; Related: ADRs 0035 to 0039, hash-key runbook, kill-switch runbook, module doc.
Kill-switch runbook:
- The setting is `channel.kill_switch` (platform layer). While on: opt-out words (`STOP` and its words) and the `stop` press are still applied and get no reply; everything else, `HALT` included, is returned `killed` and nothing is stored; killed notices are not replayed when it is turned off; the feed still carries the notices a stop kept from sending. The route must not acknowledge the provider for `killed` (G8). To turn off: set the setting back; check by sending a harmless word from a bound number.
- The words STOP, HALT, killed and feed must all appear (the test checks).

## Phrases the test needs (exact, lower case where shown)
Prelive runbook: `test_field_walk.py`, `Postgres`, `provider`, `region`, `hash key`, `kill switch`, `per-address reply limit`, `send after commit` (no hyphens), `verifier`, `listener`, `killed`, `L1`, `not run`, `G8`. Kill-switch runbook: `channel.kill_switch`, `STOP`, `HALT`, `killed`, `feed`. Module doc: every `channel.*` key (20 in the file), every command name, the three runbook paths, `docs/adr/0035` and `docs/adr/0038`. Cite only paths that exist (the test checks each).

## Steps
1. Copy `provided/test_channel_docs_runbooks.py.txt` byte-identically to `tests/tools/test_channel_docs_runbooks.py`.
2. Write the four files; run the test; fix the text, never the test (a defect in the test is Blocked).

## Context (read these, nothing else)
`docs/modules/quality/README.md` (format only, first 40 lines), `docs/templates/runbook.md`, `docs/runbooks/channel-hash-key.md`, `schema/settings/platform.yaml` (`channel.*` keys), `docs/tickets/P2-FIELD/provided/test_channel_docs_runbooks.py.txt`.

## Allowed paths
`docs/modules/channel/README.md`, `docs/runbooks/field-channel-prelive.md`, `docs/runbooks/channel-kill-switch.md`, `docs/runbooks/channel-hash-key.md` (one Related line), `tests/tools/test_channel_docs_runbooks.py` (create, from the provided copy), `docs/reports/P2-FIELD/T15b.md`. Not allowed: any source file, `docs/adr/**` (the status lines ride the owner's G0 acceptance commit), `docs/build-spec/**`, package READMEs (T15a).

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_channel_docs_runbooks.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T15b: <summary>` with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T15b.md` (deviations first, at most 60 lines).

## Tests to add
`tests/tools/test_channel_docs_runbooks.py` (provided, byte-identical).

## Escalation triggers
Stop and report *Blocked* if: a fact above does not match the merged code or settings; a required phrase of the test does not fit the text; a file outside Allowed paths must change.

## Blocked
(implementer writes here)

## Decision
README D5 (docs ticket T15, split r5 by checklist item 4).
