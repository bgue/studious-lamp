# ADR-0036 — Identity binding and consent for the pilot: signed-in people only, code proof, hashed numbers

Status: accepted
Accepted: 2026-12-19 by the owner (the amended draft). Each build piece of this ADR still passes its human gate at merge: schema merge, security review and spend, as named under Deciders.
Date: 2026-12-11
Amended 2026-12-19 (owner decisions 1 and 2: stop wins; chat is first class, so a binding may be a chat user id)
Deciders: owner (decides; approver of every gate); orchestrator (draft). A new way to act as a person and a change
to the permission model: a human gate (§25.5, "security-sensitive code, permission model changes ... always need a
named human reviewer"), plus a schema merge.
Brief sections: §1, §16 (confidentiality), §18.11, §22, §25.5. Builds on ADR-0009 (accounts), ADR-0016, ADR-0032
(purgeable body table, claims are not identity), ADR-0035. Spec: `build-spec/specs/field-channel.md` (slate row
ADR-H2; plan check F4, F9, F10, F18 bind this draft). Owner answers 2026-12-11: FQ4 and FQ6 defaults agreed.

## Context
A text arrives from a number, not a person. The channel needs to know which account a number speaks for, prove it,
record consent, and survive shared phones, changed numbers and SIM swaps. The owner agreed (FQ4) that a second party
without an account does not act by text in v1, so the pilot binds signed-in people only; contact bindings on a Party
and channel grants wait for Phase 3 external accounts. Two record fields name a responsible person as free text,
not an account (plan check F9), checked on this branch:
- `schema/modules/quality/punch_item.yaml`, `assignee`: "an actor text or a name, at most 120 characters".
- `schema/modules/scaffold/scaffold.yaml`: no responsible-person field. `ScaffoldInspection.inspector` is actor text;
  `Scaffold.request_id` points at a `requisitions.ScaffoldRequest` whose `requester` is actor text
  (`schema/modules/requisitions/requisition.yaml`).
`Party` and `ContactRole` exist (`schema/modules/correspondence/party.yaml`, built); `ContactRole` has name and email,
no phone. The purgeable-body pattern is `forms_intake_body` (`schema/modules/forms/intake_body.yaml`, built).

## Decision
1. **A `channel.Binding` record per address and account** (designed): states `pending`, `active`, `notices_only`,
   `ended`. It names the account, the adapter instance, the address kind (`phone_e164` or `chat_user_id`, ADR-0035
   d12), a keyed hash of the address and the consent state. A phone number and a chat user id are both "an address";
   d2 to d10 apply to both, and d11 to d15 add what is chat-only. Pilot: only a signed-in account may hold a binding.
2. **Proof of possession in the signed-in web.** The person enters a number on their own profile page; a one-time
   code goes to it; they type it back on the same signed-in page. The code: 6 digits, 10 minutes, 3 attempts, one
   live code per account, a per-account and per-address hourly send cap. Only then is the binding `active`.
3. **The address lives in a purgeable table, events carry a keyed hash.** `ch_address` (operational, the
   `forms_intake_body` pattern) holds the number in E.164 form (for example `+1 555 010 0000`) or, for chat, the
   adapter instance id and the platform's user id (an opaque id, never a display name or handle). Events carry the
   binding id and HMAC-SHA256 of the normalised `<address kind>:<adapter instance>:<address>` under a server key in
   the secret store. Purge deletes the row; the ledger keeps nothing reversible. Retention: while bound plus 30
   days (FQ6), the same for both kinds.
4. **Consent is an event before any non-verification send.** `Binding.OptedIn` on activation. `STOP`, `HELP` and
   `START` are handled in core whatever the adapter does. A message whose first word is a reserved opt-out word
   (`STOP`, `STOPALL`, `UNSUBSCRIBE`, `CANCEL`, `END`, `QUIT`; ADR-0037 d2) is **only** an opt-out: core sends exactly
   one confirmation of the opt-out and then nothing, and nothing else in the message is read or run. No stop-work
   grammar starts with an opt-out word (stop-work is `HALT`, ADR-0037 d9).
   **Stop wins** (owner decision 1, 2026-12-19): from the opt-out event on, the binding receives nothing by text or
   chat, the safety class included (ADR-0038 d6); only `START` or a signed-in re-opt-in reverses it. Chat has its own
   forms of the same act (d14); each ends in the same `Binding.OptedOut` event.
5. **Shared numbers.** One address binds to at most one account for writes. A further account on the same address
   may bind only as `notices_only` (a crew phone); a reply from a `notices_only` address runs nothing.
6. **Changed and recycled numbers.** Rebinding needs fresh proof (d2). A binding idle for
   `channel.binding_idle_days` drops to `notices_only` until re-proved. Every binding change is told to the old
   address (if still opted in) and to the person's web feed.
7. **SIM-swap stance.** No carrier swap signal is assumed. After any bind or rebind, tier B acts (ADR-0037) wait
   `channel.rebind_cooloff_hours`; tier B always needs the signed-in link, so a swapped SIM alone cannot sign off.
   A provider swap signal, where the chosen provider offers one, is an option for ADR-0039, not a requirement.
8. **The resolver: record text to binding** (designed). One function maps a responsible-person text to at most one
   active binding, read as the sender of the notice: (a) an actor text `user:<name>` resolves to that account;
   (b) a name resolves only on an exact, unique match of an account's display name in the project; (c) anything else,
   or more than one match, resolves to none and the notice goes to the record's web feed with "no text contact".
   Scaffold: the request's `requester`, then the latest inspector. A Party-contact step (assignee text to Party to
   contact binding) is added when contact bindings exist (Phase 3); no new field is added to either schema here.
9. **Run as the person: a Sec builder piece.** A confirmed text runs a command as `user:<name>` with no web session,
   source `channel:<binding id>`. This is a new authentication path: one function, reachable only from the channel
   worker after the confirm checks of ADR-0037, refusing an ended, `notices_only` or opted-out binding, a disabled
   account, and any `agent:` account. Built as a piece with a security review and a named human approver, never a
   ticket (plan check F4).
10. **Hidden equals missing.** A key the person cannot read gets the same line as an unknown key (ADR-0016,
    `tl_core/confidentiality.py`); an unknown number gets one fixed reply and no lookup.

11. **Chat binding by user id** (amended 2026-12-19). The address is the platform's user id plus the adapter
    instance (and, where the platform scopes users to a server, the server id), as the verified inbound event gives
    it. Names, handles and avatars are never keys: they change and can be copied. A chat user id belongs to one
    account for writes, as a number does (d5).
12. **Shared rooms and direct messages.** A direct message with the bot is the personal channel. A room (a
    channel with many people) is shared:
    - a room carries **notices only** by default, in the fixed templates of ADR-0038 d1, with no personal content
      beyond key, kind and link;
    - a room may carry a **confirm** only when an admin has bound it explicitly (`channel.Binding` of kind `room`,
      a gated act recorded as an event, per project, with the room's purpose) and only a tier A confirm (ADR-0037
      d14), whose echo is held to the notice form (key, kind, link); the confirm counts only when the press comes
      from the user id of the person the plan is for;
    - tier B and any stop-work confirm come only in a direct message or the signed-in link; a room never carries them;
    - an inbound room message from a user who holds no active binding gets no reply in the room, and one fixed line
      by direct message at most.
13. **Bots and webhooks never bind or act.** An inbound with `sender_is_bot` (ADR-0035 d12), or a webhook author,
    is dropped before routing; an `agent:` account never holds a chat binding.
14. **Opt-out in chat.** Each of these writes `Binding.OptedOut` and has the same effect as `STOP` (d4):
    - the person types a reserved opt-out word or `LEAVE` in the direct message, or presses the "Stop notices" button that every
      welcome and notice carries where the adapter has buttons;
    - the person blocks the bot, or closes direct messages from it: the adapter reports the send refusal and core
      treats it as an opt-out with reason `blocked`, not as a retryable failure;
    - the person leaves the server or room: a room binding ends for that user; the direct binding stays unless the
      platform also refuses direct sends.
    `HELP` and `START` have the same words in chat. The fixed confirmation line is sent once if the platform still
    allows it, then nothing.
15. **Proof of possession for a chat user id.** Same shape as d2: on the signed-in profile page the person gives the
    platform and their user id (the page shows how to find it, or the person approves a short consent prompt in the
    platform if the adapter offers a verified lookup); the bot sends the one-time code by direct message; the
    person types it back on the same signed-in page. Limits as d2: 6 digits, 10 minutes, 3 attempts, one live code
    per account, hourly send caps. Where the platform will not let the bot message that user first (no shared
    server, direct messages closed), the **reverse proof** is allowed: the page shows a code and the person sends
    it to the bot; the signed inbound event then carries the user id, which core compares with the one on the page.
    Either way the user id that counts is the one in a verified event, never one typed without proof. Account
    takeover on a chat platform is treated like a SIM swap (d7): tier B always needs the signed-in link, and a
    rebind starts the cool-off.

## Options considered
| Option | For | Against |
|---|---|---|
| An issuer vouches for a number | Fast enrolment | No proof of possession; a typo binds a stranger |
| **Code proof in the signed-in web, signed-in people only (recommended; FQ4)** | Proof tied to a real session; small pilot | Second parties wait for Phase 3 |
| Anonymous intake for everyone (ADR-0032 model) | No enrolment | Nothing can run as a person; only staging |

## Consequences
- Contracts changed: new `channel.Binding` record and events (kinds `person` and `room`); `ch_address` table
  (number or chat user id, keyed by address kind); settings `channel.binding_idle_days`,
  `channel.rebind_cooloff_hours`; a new act-as-person path in core.
- Gates affected: schema merge; security review and named approver for d9 and the address hashing (d3).

## Size and dependencies
- Size: about 6 points (binding and proof 2, consent and STOP 1, resolver 1, run-as-person piece 1 plus review, chat binding and room rules 1). Up 1 from the draft of 2026-12-11.
- Depends on: ADR-0035; ADR-0009, ADR-0016, ADR-0032 (built). Needed by ADR-0037 and ADR-0038.

## Sec rows
| Threat | Control |
|---|---|
| Binding a number the person does not hold | Code proof on a signed-in page, attempt and send caps (d2) |
| Number as personal data in the ledger | Keyed hash in events, number in a purgeable table (d3) |
| Shared or recycled phone acts for someone | One writer per address, idle drop, change notices (d5, d6) |
| SIM swap signs off a safety act | Cool-off and signed-in link for tier B (d7) |
| Wrong person resolved from free text | Exact unique match or none; never a guess (d8) |
| Session-less act as a person | One gated function, closed refusals, review (d9) |
| A chat name or handle used as identity | Only the platform's user id from a verified event is a key (d11) |
| Chat user id typed without proof, to bind someone else | Code by direct message or reverse proof, user id from a verified event (d15) |
| A confirm or personal text read by a whole room | Rooms carry notices only; confirms in an explicitly bound room, tier A, echo held to notice form (d12) |
| A bot or webhook posts as a person | Dropped before routing; no `agent:` binding (d13) |
| Chat account takeover signs off | Tier B needs the signed-in link; cool-off after rebind (d15, d7) |
| A block or leave ignored and sends continue | Block and leave map to `Binding.OptedOut`, stop wins (d14, d4) |

## Not decided here
- Contact bindings on a Party and channel grants for second parties (Phase 3, after external accounts).
- Contact bindings for second parties on chat (Phase 3, with phone contacts).
- The value of `channel.binding_idle_days` and `channel.rebind_cooloff_hours` (set at the increment plan).
- A PIN as a tier B factor (FQ3 agreed the signed-in link; a PIN is not in the pilot).

## Owner decisions 2026-12-19
- **Stop wins.** An opted-out person receives nothing by text or chat, safety included (d4, d14). This ADR is the
  source of the opt-out event; ADR-0038 d6 sets what routing does with it.
- **Chat is first class.** A binding may be a chat user id, proved by a code, ended by a leave command, an opt-out or a
  block, and held in the same purgeable table with a keyed hash in events (d1, d3, d11, d14, d15). Shared rooms
  follow d12.
- **Accepted 2026-12-19** by the owner. The human gates stay for each build piece at merge: schema merge, and
  security review for d9, d15 and the address hashing (d3).
- **STOP is only an opt-out** (owner: "Just confirm on reception of STOP and change the stop work keywords"): one
  confirmation, then nothing (d4). The stop-work keyword is `HALT` (ADR-0037 d2, d9).
- **Pilot countries Canada and the United States:** a phone binding is allowed only for numbers in CA and US
  (`channel.countries`, ADR-0039 d6). The consent evidence per binding is the `Binding.OptedIn` event with the consent
  text version and the time; it is the input to the legal review questions of ADR-0039.
- **Discussion log:** a bound, opted-in person's addressed message is appended to the record thread (ADR-0037 d17).
  The thread never receives an address or a phone number; only the binding id and `via`.

## Plan notes 2026-12-19 (P2-FIELD plan check; orchestrator default, owner review pending)
- **d1, d5, d9 (who may bind).** For the first slice a signed-in person binds only their own account; a project admin may end a binding but may not bind for another person; a crew phone is bound `notices_only` by its own account holder. Accounts of kind `agent` and `sim` are refused at bind (not only in the run-as-person path). The run-as-person path (`act_as_person`) is its own gated piece (S6a), built before the inbound piece posts to a thread.
- **d4.** `ARRET` joins the reserved opt-out words (ADR-0037 d2).
