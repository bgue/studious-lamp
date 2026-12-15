# ADR-0038 — Outbound notices and anti-overload, minimal: fixed templates, safety class, caps, quiet hours, STOP

Status: proposed
Date: 2026-12-11
Deciders: owner (decides; approver of every gate); orchestrator (draft). New settings and outbound text to people:
a human gate (§25.5, schema merge for the settings and events; security review of the templates' content rule).
Brief sections: §1, §16, §18 (rules and actions), §25.5, §30. Builds on ADR-0017 §6 (rules), ADR-0035, ADR-0036.
Spec: `build-spec/specs/field-channel.md` (slate row ADR-H4; plan check F8 and F11 bind this draft). Owner answer
2026-12-11: FQ5 default agreed (quiet hours 19:00 to 06:00 local, safety always sent).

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
3. **Three classes.** `safety` (stop-work, permit suspension): always sent, no quiet hours, exempt from the spend hard
   stop (ADR-0037 d13). `blocking` (the person holds the next step): sent within caps and outside quiet hours.
   `fyi`: in the pilot, web feed only (the digest comes in F4).
4. **Per-person caps.** `channel.notices.per_person_per_day` (all classes counted; `safety` still capped, at a
   separate higher `channel.notices.safety_per_person_per_day`); one `blocking` notice per record per person per
   `channel.notices.record_window_minutes`; extra notices go to the web feed.
5. **Quiet hours.** `channel.quiet_hours` per project with a person override, default 19:00 to 06:00 in the project's
   local time zone. `blocking` notices held during quiet hours are sent at the end of them, within the cap.
6. **STOP and opt-out.** Handled in core before any routing (ADR-0036 d4): an opted-out binding gets nothing, `safety`
   included, and the web feed carries the notice. `HELP` returns one fixed line.
7. **Every notice is also in the web feed**, so a cap, quiet hours, an opt-out, a failed send or the spend stop never
   leaves a person uninformed.
8. **Recipient resolution** uses the resolver of ADR-0036 d8; no match means web feed only.

## Options considered
| Option | For | Against |
|---|---|---|
| Notify on every event | Simple | Alert fatigue, cost, opt-outs |
| Subscriptions only | Person chooses | Safety and blocking notices missed |
| **Classes, per-person caps, quiet hours with safety override, STOP; digests later (recommended)** | Smallest set that is safe for F1 | Some `fyi` value waits for F4 |

## Consequences
- Contracts changed: template set in core; settings `channel.notices.*`, `channel.quiet_hours`; `Channel.MessageSent`
  carries the template id and class.
- Gates affected: schema merge (settings); review of the template set against the content rule (d1).

## Size and dependencies
- Size: about 3 points (templates and classes 1, caps and quiet hours 1, feed fallback 1).
- Depends on: ADR-0035, ADR-0036; rules of ADR-0017 (built). Digests depend on this.

## Sec rows
| Threat | Control |
|---|---|
| Record content leaks through an insecure channel | Key, kind and link only; `internal` cap (d1) |
| Injection into outbound text | Fixed templates; no agent path (d1, d2) |
| Overload and cost | Per-person caps, record window, quiet hours (d4, d5); spend stop (ADR-0037 d13) |
| Messages after opt-out | Core STOP before routing (d6) |

## Not decided here
- Digests, coalescing beyond the record window, the escalation ladder (slice F4).
- Cap values (set at the increment plan; the quiet-hours default is the owner's FQ5).
- Notices to second parties without accounts (Phase 3).
