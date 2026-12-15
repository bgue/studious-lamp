# ADR-0037 — Conversation, interpretation and confirm-before-write, with media, retention and cost caps

Status: proposed
Date: 2026-12-11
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
   `CLEAR <key>`, `HELP`, `START`. Free text goes to the interpreter.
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
   for the named permits as the person; the echo lists the keys; a bare `Y` confirms with no code. The area supervisor
   and permit authority are told on receipt, before the `Y`. Only acts that suspend or stop qualify; resume never does.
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
    setting of the chosen provider (ADR-0039), reconciled monthly against provider receipts.

## Options considered
| Option | For | Against |
|---|---|---|
| Grammar only | No agent risk | Free text unusable; F3 slice dies |
| Agent writes directly | Fewest steps | Breaks confirm-before-write and the exclusion list |
| **Agent proposes, planner re-checks as the person, keyed code to confirm, tier B by link (recommended)** | Reuses ADR-0018 d9 and proposals; one door with the web | A short code is guessable without the attempt cap |
| Media: drop, or attach directly | Simple | Lose evidence, or attach unconfirmed and unscanned files |

## Consequences
- Contracts changed: `ch_session` and quarantine tables; agent account and grants; settings `channel.retention_days`,
  `channel.reply_max_hours`, `channel.spend.*`; `propose_command` must be built (ADR-0027) before raises.
- Gates affected: security review (d5, d8, d9), schema merge, spend (d13).

## Size and dependencies
- Size: about 6 points (grammar 1, interpreter and proposals 2, confirm code and tiers 1, media 1, retention and spend 1).
- Depends on: ADR-0035, ADR-0036; ADR-0018, ADR-0029 (built); ADR-0027 d4 (designed). Needed by ADR-0038.

## Sec rows
| Threat | Control |
|---|---|
| Forged sender confirms | Keyed code with nonce, attempt caps, constant-time compare (d5); tier B link (d8) |
| Prompt injection | Closed command list, proposal only, re-plan as the person, exclusions grammar-only (d3, d4) |
| Hostile media | Quarantine, re-encode, strip, attach on confirm only (d11) |
| Cost runaway or fraud | Hard stop at the cap with safety exempt, per-person caps, kill switch (d13; ADR-0035 d10) |

## Not decided here
- `channel.spend.media_weight` and the per-segment price: set from the chosen provider's price list (ADR-0039).
- The pilot's closed command list per binding (increment plan). Auto-accept of text plans (ADR-0029, row 9).
