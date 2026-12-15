# ADR-0036 — Identity binding and consent for the pilot: signed-in people only, code proof, hashed numbers

Status: proposed
Date: 2026-12-11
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
   `ended`. It names the account, the adapter kind, a keyed hash of the address and the consent state. Pilot: only a
   signed-in account may hold a binding.
2. **Proof of possession in the signed-in web.** The person enters a number on their own profile page; a one-time
   code goes to it; they type it back on the same signed-in page. The code: 6 digits, 10 minutes, 3 attempts, one
   live code per account, a per-account and per-address hourly send cap. Only then is the binding `active`.
3. **The number lives in a purgeable table, events carry a keyed hash.** `ch_address` (operational, the
   `forms_intake_body` pattern) holds the number in E.164 form (for example `+1 555 010 0000`). Events carry the
   binding id and HMAC-SHA256 of the normalised number under a server key in the secret store. Purge deletes the
   row; the ledger keeps nothing reversible. Retention: while bound plus 30 days (FQ6).
4. **Consent is an event before any non-verification send.** `Binding.OptedIn` on activation. `STOP`, `HELP` and
   `START` are handled in core whatever the adapter does; after `STOP` only one confirmation of the opt-out is sent.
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

## Options considered
| Option | For | Against |
|---|---|---|
| An issuer vouches for a number | Fast enrolment | No proof of possession; a typo binds a stranger |
| **Code proof in the signed-in web, signed-in people only (recommended; FQ4)** | Proof tied to a real session; small pilot | Second parties wait for Phase 3 |
| Anonymous intake for everyone (ADR-0032 model) | No enrolment | Nothing can run as a person; only staging |

## Consequences
- Contracts changed: new `channel.Binding` record and events; `ch_address` table; settings `channel.binding_idle_days`,
  `channel.rebind_cooloff_hours`; a new act-as-person path in core.
- Gates affected: schema merge; security review and named approver for d9 and the address hashing (d3).

## Size and dependencies
- Size: about 5 points (binding and proof 2, consent and STOP 1, resolver 1, run-as-person piece 1 plus review).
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

## Not decided here
- Contact bindings on a Party and channel grants for second parties (Phase 3, after external accounts).
- The value of `channel.binding_idle_days` and `channel.rebind_cooloff_hours` (set at the increment plan).
- A PIN as a tier B factor (FQ3 agreed the signed-in link; a PIN is not in the pilot).
