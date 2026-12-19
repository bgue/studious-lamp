# ADR-0037 — Conversation, interpretation and confirm-before-write, with media, retention and cost caps

Status: proposed
Date: 2026-12-11
Amended 2026-12-19 (owner decisions 1 and 2: stop wins; confirm, media and cost over chat)
Deciders: owner (decides; approver of every gate); orchestrator (draft). Security-sensitive code (confirm code,
act as a person), a new agent identity and its grants, and spend: a human gate (§25.5), plus a schema merge.
Brief sections: §1, §16, §18.12 (agents propose), §20 (file slots), §22, §25.5, §30 (settings). Builds on ADR-0018
(threads, plan token), ADR-0025 (intent), ADR-0027 (agent-first layer, `propose_command`), ADR-0029, ADR-0032,
ADR-0035, ADR-0036. Spec: `build-spec/specs/field-channel.md` (slate rows ADR-H3 and ADR-H6; plan check F2, F5, F6,
F15, F18 bind this draft). Owner answers 2026-12-11: FQ3, FQ6, FQ7 (pilot cap 100 US dollars per project per
month), FQ8.

## Context
A short text must become a typed command with intent and evidence, echoed in one line, and change nothing until the
person confirms. Built and reused (checked on this branch): the thread planner and its token (`tl_core/threads/
planner.py`, `token_of`; `threads/dispatch.py`; one run per token, 600 s life, ADR-0018 d8, d15); proposals and
`accept_proposal`, which re-plans as the accepting person (`services/proposals.py`, ADR-0018 d9); the filing check
and queue cap (`services/agent_scope.py`: `check_filing`, `check_queue_cap`, setting
`ai.agents.max_pending_per_project`); the agent stop (`services/agent_stop.py`); intent (`tl_core/intent.py`); the
exclusion list (`tests/tools/proposable_exclusions.toml`: `TagScaffoldGreen`, `SuspendPermit`, `VerifyInspection`,
`RecordInspectionResult` are a person's own acts); the pending-upload table (`tl_core/files/uploads.py`,
`PendingUploads`) and photo attach on a create (`files/photo_attach.py`). Designed only: the generic `propose_command`
tool (ADR-0027 d4, no code found). A raise (new punch, receipt) has no host record, so the thread planner cannot plan
it (plan check F5). A code derived from the plan token alone is computable by anyone (F2).

## Decision
1. **Session row.** `ch_session` (operational, not ledgered): binding, record in focus, the pending plan or proposal
   id, nonce, attempts, expiry 10 minutes. A text posts into `thread:<record id>` with `via: sms|chat` and the binding.
2. **Deterministic grammar first** (no agent): record keys, `YES <code>`, `NO`, `EDIT`, `STOP <key or area>`,
   `CLEAR <key>`, `HELP`, `START`. Free text goes to the interpreter. A message that is only `STOP` (or `LEAVE`) is
   the opt-out of ADR-0036 d4 and d14, handled in core before this grammar; `STOP` followed by a key or an area is
   the stop-work act of d9. Carriers may read the first word only (unverified, ADR-0039); if the chosen SMS
   provider does, the stop-work verb is renamed at the increment plan, an owner question (ADR-0039).
3. **The interpreter is `agent:field-interpreter`.** It reads under the bound person's viewer capped at `internal`,
   picks only from the binding's closed command list, and files a proposal, never a write: a record-hosted act by
   `propose_dispatch` (ADR-0018 d9); a raise through a `propose_command` row (ADR-0027 d4). Intent `why` is the
   one-line echo; evidence is the inbound message id and any photo. Commands on the exclusion list are never
   proposed by it: they come only from the grammar (d2), planned as the person.
4. **The YES is ADR-0018 d9.** `YES <code>` is `accept_proposal` by the bound person: it re-plans as them, compares the
   token, and runs as `user:<name>` (ADR-0036 d9), source `channel:<binding id>`, correlation
   `channel:<message id>`. A stale plan answers "that changed" with a new echo; an expired code gets a fresh echo.
5. **The confirm code is keyed.** Code = 4 digits from HMAC-SHA256(server secret, binding id, proposal or plan id,
   token, nonce); the secret sits in the secret store; a new nonce per echo; 3 wrong attempts void the plan, and 10
   per binding per day lock replies until a web sign-in. Compared in constant time.
6. **Filing-check grants.** The interpreter holds explicit module `user` grants (ADR-0027 F1) only on the modules of
   the pilot command list, per pilot project, granted by an admin; never `granted_all_modules`. Stopping it with the
   agent stop silences free text; the grammar keeps working.
7. **Queue-cap counting.** A channel proposal is an ordinary pending proposal and counts toward
   `ai.agents.max_pending_per_project`. At most one pending channel proposal per binding; it is withdrawn when the
   session expires, so it never waits in the review queue.
8. **Assurance tiers.** **A**, facts, raises and tightening acts (punch, receipt, RFI draft): the code reply. **B**,
   sign-offs on the exclusion list (green tag, close, release): a one-time link (80 random bits, 10 minutes, used once,
   hash stored) to a signed-in confirm page (FQ3); no PIN in the pilot. **C**, never over text: money, access,
   schema, settings, workflow definitions, confidentiality class, outgoing correspondence, delegation policies.
9. **Stop-work `Y` is allowed explicitly as a tightening act** (FQ8, plan check F15). `STOP` plans `SuspendPermit`
   for the named permits as the person; the echo lists the keys; a bare `Y` (or one press of the "Suspend" button
   in chat, d14) confirms with no code. The area supervisor and permit authority are told on receipt, before the
   `Y`, by their own routes (ADR-0038 d9). Only acts that suspend or stop qualify; resume never does. A person who
   has opted out cannot start this act by text or chat (their inbound runs nothing but `START`, ADR-0036 d4); the
   web does the same act, and the answer to their message is the single fixed opt-out line at most.
10. **Late and out-of-order replies.** A fact is accepted late with its receipt time; an act on a target that moved is
    refused and re-asked (ADR-0031 d10); past `channel.reply_max_hours` a reply gets one refusal line.
11. **Media quarantine.** Photos land in a quarantine table (the `PendingUploads` pattern), size and type capped,
    re-encoded with metadata stripped, and are attached to the record's slot (§20) only in the confirmed command's unit
    of work; unconfirmed media is purged at session expiry. Staged and inbound text is closed to agents beyond the
    interpreter's one pass (ADR-0032 d12).
12. **Retention.** `channel.retention_days` = 30 for bodies that did not become a record and for quarantine (FQ6);
    events hold MACs only; backups follow the same bound (ADR-0032 d11).
13. **Spend cap: a typed, ledgered setting.** `channel.spend.monthly_cap_usd` (scopes platform, company, project;
    company default, project override; every change a `Setting.Changed` event). Pilot value 100 US dollars per
    project per month (FQ7). Alert at `channel.spend.alert_percent` = 80 to the project admins; at the cap a hard stop:
    non-safety sends cease and fall back to the web feed. Safety-class notices (ADR-0038) are exempt from the hard
    stop, still counted, still under the per-person daily cap. Both directions count. Metering: a segment is 160
    characters, or 70 when the text holds any character outside the basic SMS alphabet (emoji, curly quotes); a photo
    message counts as `channel.spend.media_weight` text segments; cost is segments times the per-segment price
    setting of the chosen provider (ADR-0039), reconciled monthly against provider receipts. A zero-cost adapter
    (chat) follows d16.
14. **Confirm by press over chat** (amended 2026-12-19). Where `capabilities.actions` allows, the echo carries
    buttons ("Yes", "Edit", "No"; stop-work: "Suspend") instead of a typed code.
    - **Buttons.** The button's opaque id is the keyed code of d5 at full length (not typed by a human, so 64 bits
      from the same HMAC input, new nonce per echo, single use). A press arrives as an `InboundInteraction` (ADR-0035
      d12) whose sender is the user id of a verified event; it counts only from the bound person's user id, on
      the echo message the session recorded. It then follows d4: re-plan as the person, compare the token, run. A press on a
      used, expired or stale echo answers "that changed" with a new echo; the old echo is edited to remove its
      buttons (`capabilities.edit`) so a stale press cannot happen twice. Wrong-sender presses count as wrong
      attempts, with the caps of d5.
    - **Reactions** are weaker (any reader may react; no nonce rides on an emoji). A reaction confirms only in a
      direct message, from the bound user id, on the recorded echo message, once, and never for tier B or a
      stop-work act. Where the adapter has neither buttons nor reactions, the typed `YES <code>` of d4 and d5 is the
      fallback, as for SMS.
    - **Tiers unchanged.** Tier A may be confirmed by a press. Tier B still needs the signed-in link (d8); a button
      may carry the link but never confirms the sign-off itself. Tier C never crosses the channel. The attempt caps
      and the 10-per-binding-per-day lock of d5 apply to presses as to typed codes.
    - **Rooms.** In a room, only an explicitly bound room (ADR-0036 d12) may show a tier A confirm, with an echo held
      to the notice form; every other confirm happens in a direct message.
15. **Chat attachments** go through the quarantine of d11 and then some. An attachment on a chat platform is a
    URL to the platform's file host, not bytes in the message. The adapter declares the hosts it may fetch from;
    the fetch runs under the egress check of ADR-0017, only for the bound person's message inside a live session,
    never from a room message of someone else. Size is read from the metadata and enforced again while streaming; the
    type is sniffed, not trusted from the name; only image types on the pilot list are kept; links, link previews,
    embeds, stickers and custom emoji are ignored. The bytes are re-encoded with metadata stripped, then follow d11 and d12 exactly
    (attached on confirm, purged at session expiry, 30 days).
16. **A zero-cost adapter and the spend setting** (amended 2026-12-19). Chat costs nothing per message
    (`channel.spend.price_per_unit` is 0 for a chat adapter; a self-hosted platform's hosting is outside Throughline's
    meter). The rules:
    - Chat sends are **still metered**, as units (one per message, `media_weight` for a file), so reports show
      volume per project and person; cost is 0.
    - The monthly dollar cap of d13 therefore **never trips on chat alone**, and the 80 percent alert never fires
      from chat spend. A dollar cap is no brake on chat.
    - The brakes for chat are the per-person caps, the record window and quiet hours of ADR-0038, the platform's own
      rate limits (ADR-0035 d14), the kill switch (ADR-0035 d10), and a **volume cap**,
      `channel.volume.monthly_cap_units` (platform, company, project; ledgered like d13; value set at the increment
      plan), which applies to every adapter, zero-cost or not, with the same 80 percent alert and the same hard stop:
      non-safety sends cease and fall back to the web feed. Safety-class notices are exempt, still counted.
    - A mixed project (SMS and chat) is capped by dollars on the SMS side and by units on both.

## Options considered
| Option | For | Against |
|---|---|---|
| Grammar only | No agent risk | Free text unusable; F3 slice dies |
| Agent writes directly | Fewest steps | Breaks confirm-before-write and the exclusion list |
| **Agent proposes, planner re-checks as the person, keyed code to confirm, tier B by link (recommended)** | Reuses ADR-0018 d9 and proposals; one door with the web | A short code is guessable without the attempt cap |
| Media: drop, or attach directly | Simple | Lose evidence, or attach unconfirmed and unscanned files |

## Consequences
- Contracts changed: `ch_session` and quarantine tables; agent account and grants; settings `channel.retention_days`,
  `channel.reply_max_hours`, `channel.spend.*`, `channel.volume.monthly_cap_units`; `propose_command` must be built (ADR-0027) before raises.
- Gates affected: security review (d5, d8, d9), schema merge, spend (d13).

## Size and dependencies
- Size: about 7 points (grammar 1, interpreter and proposals 2, confirm code, presses and tiers 2, media 1, retention and spend 1). Up 1 from the draft of 2026-12-11.
- Depends on: ADR-0035, ADR-0036; ADR-0018, ADR-0029 (built); ADR-0027 d4 (designed). Needed by ADR-0038.

## Sec rows
| Threat | Control |
|---|---|
| Forged sender confirms | Keyed code with nonce, attempt caps, constant-time compare (d5); tier B link (d8) |
| Prompt injection | Closed command list, proposal only, re-plan as the person, exclusions grammar-only (d3, d4) |
| Hostile media | Quarantine, re-encode, strip, attach on confirm only (d11) |
| Cost runaway or fraud | Hard stop at the cap with safety exempt, per-person caps, kill switch (d13; ADR-0035 d10) |
| Chat flood with a dollar cap that never trips | Volume cap in units for every adapter, per-person caps, platform rate limits (d16) |
| Reaction or button from a bystander confirms | Press counts only from the bound user id on the recorded echo; reactions DM-only, tier A only; used echoes edited (d14) |
| Hostile or tracking attachment URL | Declared fetch hosts, egress check, no room fetches, size and type enforced, re-encode (d15) |

## Not decided here
- `channel.spend.media_weight` and the per-segment price: set from the chosen provider's price list (ADR-0039). The value of `channel.volume.monthly_cap_units` (increment plan).
- The pilot's closed command list per binding (increment plan). Auto-accept of text plans (ADR-0029, row 9).

## Owner decisions 2026-12-19
- **Stop wins.** A person who opted out cannot start a stop-work by text or chat and gets no confirm echo (d9); the
  web does the same act. The notice of the stop-work reaches the area supervisor and permit authority by their own
  routes (ADR-0038 d9).
- **Chat is first class.** Confirm by button, with reactions as a weaker direct-message fallback and the typed code
  as the last fallback (d14); chat attachments through the same quarantine, fetched only from declared hosts (d15);
  a zero-cost adapter is metered in units and capped by volume, since a dollar cap cannot trip on it (d16). Tests
  and demos of all three run on the fake chat adapter (ADR-0035 d13). Status stays `proposed`; the owner has not yet
  formally accepted this ADR.
