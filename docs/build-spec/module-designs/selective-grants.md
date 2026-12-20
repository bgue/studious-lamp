# Selective authorization grants: one fine word to one named account

Purpose: the design of roadmap row 9 ("selective certification grants", owner answer Q9 of 2026-12-11: agents can act and
experts, agents included, certify selectively). From it come the increment plan `docs/tickets/P2-GRANTS/README.md` and
ADR-0045 (proposed). Status: design v0.1, 2026-12-20, proposed; plan check pending. No code here. Brief §8, §11.3, §18.12,
§25.5. Inputs read: ADR-0021 (module roles), ADR-0016 (confidentiality), ADR-0027 and ADR-0029 (agents, delegation),
ADR-0036 d9 (`act_as_person`), `tl_core/auth/{module_roles,module_grants,access_words}.py`, `services/agent_scope.py`,
`schema/settings/{access-words,module-roles}.yaml`, `permits.md`, `technical-register.md`, P2-SCH2 and P2-FIELD (D13, Q15).

## 0. The answer in one paragraph

A **grant** is one ledgered fact: "account A holds fine word W on project P, narrowed to area X or kind Y, from T0 to T1,
because R, granted by G". It adds exactly one fine word and never a role, a table word or clearance. A closed table
`schema/settings/grantable-words.yaml` lists the words a grant may carry (first slice: `schedule.certify`,
`quality.inspection.verify`, `permits.resume`) and, per word, the narrowing it supports. The resolver gains one extra
question, asked only after the role path said no. Grants live on a stream of their own, are revoked by a new event,
expire by their own `expires_at` (computed on read, as ADR-0029), and are audited by a read that joins the command
events the account ran in the window (no second write at the five access call sites). An agent holding a grant may
**file** the proposal; a person who holds the word accepts it (ADR-0014: a proposal gives no more than its decider holds).
`permits.suspend` stays open to every `user` (owner question G1); a project setting that restricts an open word to grant
holders is designed and built last, off by default.

## 1. What exists and the gap

| Fact today | Where | Consequence |
|---|---|---|
| Three table words `read`, `user`, `controller`; a role is a set of table words | `module-roles.yaml` | `schedule.certify` needs `controller`; so does every other controller word of the module |
| A fine word is mapped to its table word once, at start-up, and then forgotten | `access_words.table_word`, `module_roles.command_index` | the check cannot ask "does A hold this one word"; a role holder holds all words of that table word |
| Roles are per account, project and module; an explicit grant replaces the derived roles | `effective_roles` (ADR-0021 d3) | to certify, an expert needs `superuser` of schedule: approve, upload, configure, certify, everything |
| Agents hold `viewer` or `user` only; filing needs an explicit module `user` grant; the command's own word is checked at accept | `agent_roles`, `check_filing` | an agent can never hold `controller`; "agents can certify selectively" (Q9) has no seat |
| The derived `user` role gives every active person `user` in every module, so `permits.suspend` (word `user`) | `derive` block | the whole roster is a "supervisor" for a stop-work (P2-FIELD Q15, D13 as built) |
| `act_as_person` runs the command under the person's own words | `channels/act.py` | a text act is only as wide as the person's words and the caller's closed `allowed` set |

The gap is one missing seat between "no word" and "the whole module role": a named word, named scope, named time.

## 2. The grant

### 2.1 Record: stream `core.WordGrant`, projection `cur_word_grant`
| Field | Rule |
|---|---|
| `grant_id` | ULID; the stream id |
| `account_id` | the grantee: kind `person` (an agent is allowed, section 5.3; a `sim` account never, closed refusal) |
| `word` | one fine word of the grantable table; a table word, `admin`, `company` or an unlisted word is refused |
| `project` | `project:<id>` only. Never `company`, never `*` |
| `narrow` | zero or more `{key, value}` from the keys the word's table row names: `area` (text, folded as permits areas are), `kind` (the record's subtype: a schedule certification kind, an inspection type, a permit type). Scalars only, at most 64 characters |
| `not_before`, `expires_at` | UTC. `expires_at` required, at most `grants.max_days` (180; agent 90) after the grant. A renewal is a new grant |
| `reason` | 1 to 500 characters, shown to the grantee and the admins |
| `granted_by`, `confirmed_by` | two accounts when the word or the grantee needs it (section 4); never the grantee |
| Events | `WordGrant.Granted`, `WordGrant.Confirmed`, `WordGrant.Revoked` (with a reason). Nothing is edited; a change is revoke plus grant |

No single-record scope in v1: a record id inside a grant makes every grant list a place a hidden id could appear
(ADR-0029 d1 refuses the same). `kind` and `area` carry the real asks ("only baselines", "only unit 3").
Status is derived on read: `pending` (no confirm yet), `waiting` (before `not_before`), `active`, `expired`, `revoked`.
The three account-stream events of ADR-0021 stay as they are; this is a new stream type so a grant has its own id,
window and audit, which a `(account, project, module, role)` row cannot hold.

### 2.2 The grantable-words table (`schema/settings/grantable-words.yaml`, data, human gate to change)
Per word: `label` (plain text, "certify a schedule"), `module`, `narrow` (the keys it supports, with a plain label each),
`events` (the primary event types its command writes, for the audit), `confirm` (second approver always),
`agent` (`file` or `none`), `restrictable` (section 5.1). Load-time checks, all fail closed at start-up:
- the word exists in `access-words.yaml` and its table word is `controller` (a `user` word is grantable only if
  `restrictable`; a grant of a word everyone already holds adds nothing);
- the command has no mark `delegation: excluded:<reason>` of ADR-0029 d7 with reason `admin`, `money`, `access`,
  `schema`, `setting`, `external`; no command that changes a class, a role, a grant or a setting is ever listed;
- every listed `narrow` key has a **facts hook** for the command (section 3.2); a word with a key and no hook is a
  start-up failure, never "treated as wide".

| First-slice word | Command | Narrowing | Confirm | Agent |
|---|---|---|---|---|
| `schedule.certify` | `CertifyScheduleSnapshot` | `kind` (baseline, update, recovery) | no | `file` |
| `quality.inspection.verify` | verify (stands in for "sign an ITR" until M8 adds its words) | `kind` (inspection type), `area` | no | `file` |
| `permits.resume` | `ResumePermit` | `kind` (permit type), `area` | yes | `none` |
Pressure-test certificates and ITR signature words join as rows when their modules exist: a row plus a facts hook.

## 3. Resolution: one extra question after the role path

### 3.1 Order (the first step that applies decides)
`require_command_access(conn, command, holder)` today: command to `(module, table word)`, then `holds_word`. New:
1. Path A, unchanged: `effective_roles` gives the table word. Nothing else is asked; no grant is read.
2. Path B, only if the command's fine word is in the grantable table: the holder is a live person, or an agent whose
   grant is `agent: file` and the call is a filing (5.3); the account is not stopped (P2-X2); and a grant row
   exists with `status = active` at the **injected clock**, `project` equal to the command's scope, and every
   `narrow` entry equal to the fact the module's hook returns for this command (folded text compare). All other
   cases: refuse with today's one text, `<Name> needs the <word> access word for <module> on <scope>`.
3. A grant never changes `effective_roles`, `holds_word` for any other command, `granted_holds`, `scoped_holds("controller")`
   or `RoleAuthorizer`: it answers only the new `grant_covers(conn, holder, scope, word, facts)`. A property test
   draws random grants and asserts every role answer is byte-equal with and without them.
Revocation and expiry act on the next call: the row is read each time, as `effective_roles` is. No cache, no session end.

### 3.2 Facts hooks and the hidden-record rule
`ModuleSpec` gains `grant_facts: {CommandName: callable}` (lazy reference, as P2-X4 hooks). The hook gets the command and
a `system_view` read, and returns only the narrowing facts (`{"kind": "update"}`), never a record. A missing record, a
hidden record and a record of another project all return `None`, which is "not covered" for a narrowed grant. So a grantee
of `kind=update` asking about a hidden or missing snapshot gets the word refusal in both cases (same text, status and
timing class); a grantee whose grant has no narrowing passes the word check and meets the handler's `require_visible`,
which answers "no such record" for both. Hidden equals missing holds on both routes. The same hook feeds `allowed_actions`
(`holds_fine(word, row facts)`), so a log shows "Certify" to the grantee exactly when the command would pass.
Separation rules stay in the handlers (never the requester, never the person who applied it): a grant adds a word and
removes no rule.

### 3.3 Seams that must not drift
Entry points are the five of ADR-0021 d4 (API command endpoint, typed runner, proposal accept, CLI, embedded TUI) and the
text path: all call `require_command_access`; the AST test that counts them is extended, and a second AST test fails any
`holds_word`/`words` comparison on a grantable fine word outside the resolver. `command_index()` keeps its shape; a new
`fine_index()` returns `{command: fine word}`.

## 4. Granting, revoking, expiring, listing, auditing
| Act | Who | Rules |
|---|---|---|
| Grant (`GrantWord`) | an active platform admin, or the project admin of that project (P2-UX2-PA1) | never to oneself; grantee must be active; `reason` required; grantee kind `agent`, a word with `confirm`, or an external account (when that role exists) leaves the grant `pending` until `ConfirmWordGrant` |
| Confirm | a second active admin of the same reach, not the grantor, not the grantee; with one admin, the owner account (ADR-0029 d5) | a pending grant covers nothing |
| Revoke (`RevokeWordGrant`) | either approver, the grantor or any admin of that reach, alone and at once | grantee may also revoke their own (`surrender`) |
| Expire | the clock | computed on read; no event; a lapsed grant stays listed as `expired` |
All three are `access` class commands: `excluded:access` for delegation, never proposable, never an agent act (an agent
cannot grant, confirm or revoke, and cannot be the grantor of a confirm).

**List** (`list_word_grants`): an admin sees every grant; a project admin those of their projects (other projects
answer the one refusal of `module_grants.REFUSED`); a person sees their own; everyone else nothing. Status, word label,
scope, window, reason, grantor. **Audit** (`word_grant_uses`): the command events of the grant's `events` list written
by the grantee in the grant's window, joined to the grant by project and window. No event is written per use, so no
access call site grows a write. The join runs the viewer filter over the **primary event's stream first**, before the
count and before LIMIT; a use of a hidden record is absent and uncounted (an admin is not clearance). A use covered by
both a role and a grant reads "by role". Events of the stream are hidden on `/events`, `/stream` and the feed
(`INTERNAL_STREAM_TYPES`, fail closed); the filtered read is the only door.

## 5. Interactions

### 5.1 The derived `user` role and `permits.suspend` (P2-FIELD Q15)
Today every active person holds `permits.suspend` through the derived `user` role, and D13 as built notifies "every active
person with any grant who effectively holds it". Decision (owner question G1, default as below):
1. **Suspend stays open.** The stop-work rule of `permits.md` (anyone on the job stops work) is a safety rule; a stop-work
   that a mis-set grant could block is the worse failure. `permits.suspend` is not made selective by default.
2. **Who is told is fixed separately and from data:** the `issued_by` of each named permit plus every project holder of
   `permits.resume` (role or covering grant; an area grant counts for permits of that area), less the sender. These are
   the people who can lift the stop, so they are the ones who must hear it. `suspend_holders` is replaced by one call,
   `resume_holders`; D13's "nearly the whole roster" ends. A DEFERRED row from P2-FIELD ("a supervisor and authority per
   area") is closed by it.
3. **Restricted mode (designed, built last, off):** a `restrictable` word may be limited by project setting
   `grants.restrict.<word>` to role holders and grant holders. Derived `user` then gives nothing for that word on that
   project. Safety floor: an admin always holds it; the setting is refused unless a second admin confirms it and the
   project has at least one active grant or controller holder who covers every area with a permit; the HALT
   refusal for a sender without the word is the one fixed line already built. No other word is restrictable.

### 5.2 Confidentiality
A grant gives no clearance (ADR-0021 d6, ADR-0016 d2). A grantee who cannot read a restricted snapshot cannot certify it:
the record is missing to them. Grant data carries no record id and no record text (`word`, scope text, reason, ids of
accounts). `reason` is free text by an admin: it is shown only to the grantee and admins and is never put in a feed card,
notice, text or export. The grant list, the audit and the surfaces over them are new reads: a walking test as five
readers (the AGENTS rule), the filter before any count. The stream is a company-scope account-like stream: redacted
and hidden as account events are.

### 5.3 Agents, simulator accounts, service actors
| Principal | Rule |
|---|---|
| `agent:` | May hold a grant of a word with `agent: file`, only `confirm`-ed by a second admin, at most 90 days. The grant lets the agent **file** the proposal of that command (the filing check of `agent_scope` gains path B); the command's word is checked again at accept, and the **person who accepts must themselves hold the word** (path A or B). The agent never runs the command, never accepts, never certifies by default: with no grant the proposal is refused as today. A stopped agent (`Agent.Stopped`) covers nothing |
| `sim` | Refused at grant, closed reason `account_kind`; a test world uses a person account |
| `svc:` | Declared access only (ADR-0017 d7); no grant can name a service actor |
| Direct agent certification ("agent L1") | Not built. Needs an ADR that amends ADR-0029 d7 item 8 and ADR-0027 d7, shadow evidence first (owner question G3) |
Relation to ADR-0029: one grant model, two records, shared rules. A grant answers "may this account hold word W here";
a delegation policy answers "may this agent's proposal be accepted without a person". They share the exclusion marks,
the two-person confirm, the stop switch and the required expiry; neither implies the other. A later live policy over a
grantable word would need both.

### 5.4 SMS and chat (`act_as_person`, `receive`)
`act_as_person` runs the command under the person's own account, so path A or B is decided inside its unit from the grant
row read there: a grant revoked or expired between the echo and the `Y` refuses with the existing fixed text. The caller's
closed `allowed` set is not widened: a grant of `schedule.certify` or `permits.resume` cannot be exercised by text (tier A
is the stop-work act only; sign-offs never cross the channel). The words a person holds appear in no text: notices carry a
key, a kind and a link (ADR-0038). `HALT <area>` plans only permits whose `SuspendPermit` the sender passes (today's
`may_suspend`), unchanged by default and grant-aware under restricted mode. Source `channel:<binding>` is kept on the
command events, so the audit shows a text act as a text act.

## 6. Display, plain and technical
Plain (default): "Ana Silva may certify schedules on P200 (update kind only) until 2027-03-01. Granted by J. Roy:
covers the Q1 update." Technical (admin, `Ctrl+D`, or `--technical`): grant id, `schedule.certify`, table word
`controller`, narrow keys, event ids, confirmer. Labels come from the table row (`label` and the `narrow` labels), so no
word key reaches a plain screen; the plain walk and `display.find_technical` run over every new screen. All user text
takes one constant `LABEL = "Authorizations"`; the code name is `word_grants` (`tl grant`).
| Face | What |
|---|---|
| CLI | `tl grant add <account> <word> --project --kind --area --until --reason`, `confirm`, `revoke`, `ls`, `show`, `uses`, `words <account> <project>` (what a superuser role holds, for narrowing a person down); `tl whoami` gains "You are authorized to ..." |
| API | admin routes for the three commands; reads `GET /admin/word-grants`, `/admin/word-grants/{id}`, `/me/authorizations`; all on `AGENT_MAY_NOT`; no MCP tool |
| Web | People page tab "Authorizations": list, grant form (word list from the table, plain labels), revoke; the grantee's own list on their profile |
| TUI | admin screen (`F10`) row group and detail; the actions bar shows the granted action to the grantee |
| Feed | one low-importance card to the project admins on grant, confirm, revoke; nothing by text or chat |

## 7. Migration
None (ADR-0034). Roles and derived roles work as today; path A is first, so no existing holder changes. A grant is
additive; to narrow a person an admin revokes their `superuser` grant and grants the words they need (`tl grant words`
lists them). Contracts changed once, with fixtures regenerated, no shim: `command_index` stays, `fine_index` is new,
`ModuleSpec.grant_facts` is new and optional, `schema/core/auth.yaml` gains the stream and projection, one table file,
settings `grants.max_days` and `grants.restrict.*`. The SMS notified-party rule changes in one function.

## 8. Size and slicing
Two increments (README): **P2-GRANTS-A** (spine, resolver seam, first words: 3 pieces, 10 tickets) ends in a working
certify by a granted expert on the CLI; **P2-GRANTS-B** (reads and walks, restricted mode: 2 pieces, 9 tickets) adds the
surfaces and the Q15 answer. Both under the 5-piece and 20-ticket lines; no plan-check line is crossed, but the access
and security classes make every piece an owner gate (approval matrix: `tl_core/auth/` is OWNER).

## 9. Test strategy
Resolver matrix (role / grant / none by narrow hit / miss / hidden by before / in / after window by revoked / pending by
person / agent / sim / service / admin), both adapters, injected clock. Property: a grant never changes any role answer.
AST: five entry points, no stray word comparison, every narrowed word has a facts hook. Walks as five readers over list,
show, uses, `/me`, web and TUI rows (written with the piece; runs follow the 2026-12-19 reading of deferrals, one
sqlite run at G4). Sentinels at G2 (kill-test: a grant that raises a table word; expiry off by one; revoke ignored; a
narrow miss treated as cover; a `sim` allowed; an agent accepting its own proposal). Demo clauses 1 to 9 of the README.

## 10. Risks
| Risk | Control |
|---|---|
| The seam is access code on every command path: a slip widens access | one function, path A first, a property test, owner gate on G2, sentinels |
| A narrowing key with no hook reads as "wide" | start-up failure; test per table row |
| The UI offers or hides an action the command disagrees with | one `holds_fine` over the same hook; demo clause 2 asserts both |
| Grant text leaks (reason, ids) | no record id; reason shown to grantee and admins only; five-reader walk |
| Restricted mode silences a stop-work | off by default, admin floor, second confirm, built last; owner decides G1 |
| An agent's grant is read as authority to certify | L0 only; the accepting person holds the word; direct run refused; demo clause 5 |
