# ADR-0038 — Outbound notices and anti-overload, minimal: fixed templates, safety class, caps, quiet hours, STOP

Status: accepted
Accepted: 2026-12-19 by the owner (the amended draft). Each build piece of this ADR still passes its human gate at merge: schema merge, security review and spend, as named under Deciders.
Date: 2026-12-11
Amended 2026-12-19 (owner decisions 1 and 2: stop wins over the safety class; chat notices and per-kind caps)
Deciders: owner (decides; approver of every gate); orchestrator (draft). New settings and outbound text to people:
a human gate (§25.5, schema merge for the settings and events; security review of the templates' content rule).
Brief sections: §1, §16, §18 (rules and actions), §25.5, §30. Builds on ADR-0017 §6 (rules), ADR-0035, ADR-0036.
Spec: `build-spec/specs/field-channel.md` (slate row ADR-H4; plan check F8 and F11 bind this draft). Owner answer
2026-12-11: FQ5 default agreed (quiet hours 19:00 to 06:00 local, safety always sent; since 2026-12-19 read as "to everyone who has not opted out", d6).

## Context
Slice F1 (notices first, owner-confirmed) builds a notifier with caps, so a minimal H4 is needed before F1 (plan
check F11). The memo's example texts carried titles, places and a second party's name, against the rule that a text
holds an id and a link only (F8). Digests, coalescing windows and the escalation ladder stay in slice F4. Rules that
raise notices exist (`tl_core/integration/rules/`, built); sending rides actions (ADR-0035 d7).

## Decision
1. **Fixed templates only.** Every outbound line is one of a closed set of templates in core, filled with: the record
   key, the record kind (a word from the schema, for example "punch item"), and a link to the record's web page. No
   title, place, name, amount or free text from a record; nothing above `internal`. Example:
   `Throughline: punch item PI-311 needs you. https://tl.example/r/PI-311`. The memo's examples are rewritten to
   this form when the memo is revised.
2. **No agent tool sends a message.** Templates are filled by the notifier; the interpreter (ADR-0037) cannot reach it.
3. **Three classes.** `safety` (stop-work, permit suspension): sent to every recipient who has not opted out (d6),
   no quiet hours, exempt from the spend and volume hard stops (ADR-0037 d13, d16). `blocking` (the person holds the next step): sent within caps and outside quiet hours.
   `fyi`: in the pilot, web feed only (the digest comes in F4).
4. **Per-person caps, per channel kind.** `channel.notices.per_person_per_day` (all classes counted; `safety` still
   capped, at a separate higher `channel.notices.safety_per_person_per_day`); one `blocking` notice per record per
   person per `channel.notices.record_window_minutes`; extra notices go to the web feed. Caps are counted
   **per channel kind** (`sms`, `chat_direct`, `chat_room`, d10), so a busy chat room does not use up a person's text
   allowance and the reverse. A non-safety notice goes to one route, the person's preferred active kind (default
   order: chat direct, then SMS), not to both; a `safety` notice goes to every active kind of an opted-in person.
5. **Quiet hours, per channel kind.** `channel.quiet_hours` per project and channel kind with a person override,
   default 19:00 to 06:00 in the project's local time zone for every kind. `blocking` notices held during quiet hours
   are sent at the end of them, within the cap. A person may set different hours for chat and for text.
6. **STOP and opt-out: stop wins** (owner decision 1, 2026-12-19). Handled in core before any routing (ADR-0036 d4,
   d14): an opted-out binding gets nothing by text or chat, **`safety` included**, and the web feed carries the
   notice. A reserved opt-out word is only an opt-out: exactly one confirmation, then nothing (ADR-0037 d2). This settles the conflict between this decision and d3 of the draft of 2026-12-11: there is no safety
   override of an opt-out. The one line sent at opt-out says so, in a fixed template: it names `START` and tells the
   person that safety notices will then reach them only in the web feed. `HELP` returns one fixed line.
7. **Every notice is also in the web feed**, so a cap, quiet hours, an opt-out, a failed send or the spend stop never
   leaves a person uninformed.
8. **Recipient resolution** uses the resolver of ADR-0036 d8; no match means web feed only.
9. **A safety notice is never silent** (consequence of d6). A `safety` notice is addressed to a set of recipients,
   each judged on their own: the resolved person of the record (d8), the **area supervisor**, the **permit
   authority**, and any other recipient the raising rule names. For each, the notifier records one route:
   `sms`, `chat` or `feed_only` with the reason (`opted_out`, `no_binding`, `safety_cap`, `send_failed`).
   - An opted-in recipient gets it by every active kind (d4). An opted-out recipient gets the feed entry only.
   - The notice does not wait for the originator: it is sent when the act is received, before any confirm (ADR-0037 d9).
   - If the area supervisor or the permit authority ends as `feed_only`, the notifier raises a feed alert to the
     project admins naming the role and the reason ("permit authority reached by feed only: opted out"), so a
     person can call them. A notice whose every text and chat route failed is flagged the same way.
   - The web feed entry is created in the same transaction as the safety act, whatever any route does.
10. **Chat notices use the same fixed templates** (d1). A chat message carries the template text, the key and the
    link; buttons, where the adapter has them, are limited to "Open" (the link) and "Stop notices" (ADR-0036 d14).
    No embed, no preview text, no mention of a person and no record content beyond d1. Channel kinds: `sms`,
    `chat_direct` (a direct message to a bound user id) and `chat_room` (a room explicitly bound for notices,
    ADR-0036 d12). A `chat_room` post may carry `blocking` and `safety` notices of that project only, in the same
    template, because every reader of the room is already a reader of the project; `fyi` never goes to a room.
11. **A thread message is announced, or relayed only under the message relay rules** (ADR-0037 d17; owner,
    2026-12-19). When a message is posted to a record thread, the text or chat that follows by default is one fixed
    template ("record key, new message, link"), class `fyi` (web feed only in the pilot) unless a rule raises it as
    `blocking`. The body of the message never goes into a template. A person may additionally send a thread message
    as text under the relay rules in "Message relay" below (accepted, option B).
12. **Language.** The template set has a language dimension. The pilot sets are English and French, French being
    needed for Quebec (an open item, ADR-0039 legal review questions); a person's language setting picks the set and
    the opt-out confirmation follows it.
    A send refused because the person blocked the bot is an opt-out (ADR-0036 d14), not a failure to retry.

## Options considered
| Option | For | Against |
|---|---|---|
| Notify on every event | Simple | Alert fatigue, cost, opt-outs |
| Subscriptions only | Person chooses | Safety and blocking notices missed |
| **Classes, per-person caps, quiet hours with safety override, STOP; digests later (recommended)** | Smallest set that is safe for F1 | Some `fyi` value waits for F4 |

## Consequences
- Contracts changed: template set in core (including the opt-out line of d6); settings `channel.notices.*`, `channel.quiet_hours` (per channel kind); `Channel.MessageSent`
  carries the template id, class and channel kind; a safety notice also records its recipient routes (d9).
- Gates affected: schema merge (settings); review of the template set against the content rule (d1).

## Size and dependencies
- Size: about 4 points (templates and classes 1, caps and quiet hours per kind 1, feed fallback 1, safety fan-out and admin alert 1). Up 1 from the draft of 2026-12-11.
- Depends on: ADR-0035, ADR-0036; rules of ADR-0017 (built). Digests depend on this.

## Sec rows
| Threat | Control |
|---|---|
| Record content leaks through an insecure channel | Key, kind and link only; `internal` cap (d1) |
| Injection into outbound text | Fixed templates; no agent path (d1, d2) |
| Overload and cost | Per-person caps, record window, quiet hours (d4, d5); spend stop (ADR-0037 d13) |
| Messages after opt-out, safety class included | Core STOP before routing; no override (d6) |
| A stop-work nobody hears because the worker opted out | Other recipients by their own routes; admin alert when the supervisor or permit authority is feed-only (d9) |
| Chat room leaks content to people outside the record's audience | Same fixed templates, project-bound room only, `fyi` never to a room (d10) |

## Not decided here
- Digests, coalescing beyond the record window, the escalation ladder (slice F4).
- Cap values (set at the increment plan; the quiet-hours default is the owner's FQ5; quiet hours stay in each
  project's local time zone, 2026-12-19).
- The French template set and whether Quebec needs both languages in one message (ADR-0039).
- Relay consent text and registration per country (ADR-0039, L7), and the segment cap value (increment plan).
- Notices to second parties without accounts (Phase 3).

## Consequences of "stop wins", in plain words
1. A worker who sent `STOP` gets no stop-work text and no other text, chat or safety notice, until `START`. The web feed
   shows it, and the opt-out line told them so. This is the owner's decision; it is a safety trade, not an oversight.
2. The area supervisor, the permit authority and other opted-in recipients still get the stop-work by their own routes
   (d9). A stop-work does not depend on the worker who opted out.
3. When the supervisor or the permit authority are themselves opted out or unbound, nothing is silent: the admin
   alert of d9 says so and a person can phone.
4. A chat block or leave has the same effect as `STOP` (ADR-0036 d14), so a person who blocks the bot also stops
   safety notices by chat. The fixed notice at welcome says this.
5. Crews are told at binding time that opting out of texts or chat is opting out of the stop-work message too.

## Message relay (ACCEPTED 2026-12-19 as option B)
Owner decision, 2026-12-19: "Sure let's do B". The owner first answered that a thread message is never sent out as
text beyond a fixed notice, then asked why there is not more on sending a thread message out to SMS ("Seems like
we'll need it"). Option B, as written below, is accepted: it is the only way a thread message body goes out as text or
chat. Option A (fixed notices only) remains the rule for every message that is not relayed. Option C is rejected.
Build gates for the relay piece, at merge: schema merge (the settings and the relay opt-in), security review of the
relay path, and spend (ADR-0037 d13, d16). It is built with the notifier, and its nine tests below are required tests
of that piece.

| | A: fixed notices only (the rule for every message not relayed) | B: person-chosen message relay, off by default (**ACCEPTED**) | C: full body relay to everyone on the thread (rejected) |
|---|---|---|---|
| What happens | A thread message is announced by a fixed template and a link (d11); the body is read on the web | Off by default. A **person** (never an agent) chooses "send as text" on a thread message. Each recipient must be a **current reader** of the thread at send time and must have **opted in to message relay** (a separate opt-in from notices; STOP still wins). Only records at `internal` class or below relay; restricted, privileged and hidden-from-recipient records never relay. The text is the body truncated to one or two segments plus a link to the thread. No attachments, no phone numbers, no addresses. Metered, capped and counted against the spend cap and the volume cap (ADR-0037 d13, d16). Logged as `Channel.MessageSent` with ids only. Chat adapters may carry more (no per-message cost, edits possible), within the same reader, class and consent rules | Every message on a thread goes, in full, to everyone on it, as text or chat |
| Recall | Nothing to recall: the web thread holds the body and a retraction works (ADR-0037 d17) | A text cannot be recalled. A retraction hides the thread message but cannot unsend the text, so the person choosing "send as text" accepts that; truncation and the class limit shrink the harm. In chat, an edit may replace the relayed text | Every message is unrecallable on every phone |
| Confidentiality | The text carries no record content (d1); access checks stay at the web | The text leaves the access checks the moment it is sent, so it is limited to `internal`, to current readers, to a short body and a link, and refused for any record a recipient could not read | Whole bodies leave the access checks, over an insecure channel, for everyone including people whose access changes later |
| Authorship | Not an issue: only a template is sent | A person chooses each relay and is the sender of record; a message written by an agent, or pasted in from outside, cannot be relayed | Agent-drafted and pasted text could be sent to many phones with no person choosing it |
| Consent (Canada and the United States) | Notices consent only (ADR-0039 legal review L1, L2) | Relay is a different kind of message from a notice, so it needs its own opt-in and its own place in the legal review (anti-spam consent in Canada; carrier campaign registration and consent in the US); this is a question for the review, not a finding | Same questions, for every message and every recipient, with no per-message choice to point to |
| Cost | Zero beyond the notices | One or two segments per recipient per relay, metered and capped; chat costs nothing per message but the volume cap and rate limits apply (ADR-0037 d16) | Cost grows with every message times every reader; cap hits sooner and safety exempt notices compete with it |

Reading: B keeps the thread as the log and the person as the sender, and gives the field the text-out path the owner
expects to need, while keeping the limits that made A safe. C is rejected because texts cannot be recalled or
redacted, they leave the access checks, and agent-drafted or pasted text could be sent. The settings are
`channel.relay.enabled` (project, default off), the person's relay opt-in (a binding consent, separate from notices),
and the segment cap. `Channel.MessageSent` carries a `relay` flag beside the template id and class, and nothing else
about the body. The relay is a notifier-piece feature; it never uses the safety class.

**Required tests for B** (core, part of the notifier piece, run in the conformance suite of ADR-0035 d13 on both fakes; the piece does not merge without them):
1. A hidden, restricted or privileged record never relays, and a recipient who cannot read the record gets nothing.
2. A reader who loses access between the choice and the send gets nothing, and the check is made at send time.
3. An opted-out recipient gets nothing (STOP wins, d6); a recipient without the relay opt-in gets nothing.
4. The length cap holds: at most two segments plus the link; a longer body is cut, never split into more texts.
5. A message authored by an agent, or marked as pasted from outside, cannot be relayed; an agent has no tool that
   relays.
6. The relayed text carries no attachment, phone number, address or chat user id.
7. A retracted message cannot be chosen for relay, and a relay already sent is recorded as sent.
8. Each relay is metered, counted against the spend and volume caps, and a hard stop stops it (safety exempt does not
   apply to relay).
9. `Channel.MessageSent` for a relay holds ids only, never the body, and the relay is off in a project that has not
   enabled it.

## Owner decisions 2026-12-19
- **Stop wins** over the safety class: d3, d6, d9 and every example here now agree. No safety override of an opt-out.
- **Chat is first class:** chat notices use the same fixed templates, and caps and quiet hours apply per channel kind
  (d4, d5, d10).
- **Accepted 2026-12-19** by the owner. The human gates stay for each build piece at merge: schema merge for the
  settings and events, and review of the template set against the content rule (d1).
- **STOP is only an opt-out** ("Just confirm on reception of STOP"): one confirmation, then nothing (d6). Stop-work
  is `HALT` (ADR-0037 d2); no example in this ADR starts a stop-work with `STOP`.
- **Quiet hours** stay per project, in the project's local time zone (d5). A project in Canada or the United States may
  span zones; the project's zone governs.
- **Discussion log:** a thread message is announced by a fixed template and link, and goes out as text only under the relay rules (d11;
  owner, 2026-12-19; ADR-0037 d17). The owner then asked for more on thread-to-text and chose **option B** ("Sure
  let's do B"): the message relay above is accepted, off by default, person-authored only; A stays the rule for
  every message not relayed, and C is rejected.

## Plan notes 2026-12-19 (P2-FIELD plan check; orchestrator default, owner review pending)
- **d9 (recipients, first slice).** No data names an "area supervisor" or "permit authority" yet. For this slice the notified parties of a stop-work on named permits are the `issued_by` of each permit (standing in for the permit authority) and every project holder of the existing word `permits.suspend` (standing in for the area supervisor), less the sender. `HALT <area>` matches the permit `area` text exactly after normalising (NFKC, case-fold, collapsed spaces); no match means the echo says no permits. The admin alert (d9) fires when an `issued_by` party, or every `permits.suspend` holder, is feed-only. A supervisor and authority per area is a DEFERRED row.
- **Message relay (entry points).** "Send as text" is the command `RelayThreadMessage` with `tl channel relay` and a web button; the relay opt-in is its own command and event; a message that carries `via` (it came in by text or chat) or whose kind is not `message` cannot be relayed.
