# Selective authorization grants: one fine word to one named account

Purpose: the design of roadmap row 9 ("selective certification grants", owner answer Q9 of 2026-12-11: agents can act and
experts, agents included, certify selectively). From it come the increment plan `docs/tickets/P2-GRANTS/README.md` and
ADR-0045 (proposed). Status: design v0.2, 2026-12-20, proposed; plan check answered (README, F1 to F14). No code here. Brief §8, §11.3, §18.12,
§25.5. Inputs read: ADR-0021 (module roles), ADR-0016 (confidentiality), ADR-0027 and ADR-0029 (agents, delegation),
ADR-0036 d9 (`act_as_person`), `tl_core/auth/{module_roles,module_grants,access_words}.py`, `services/agent_scope.py`,
`schema/settings/{access-words,module-roles}.yaml`, `permits.md`, `technical-register.md`, P2-SCH2 and P2-FIELD (D13, Q15).

## 0. The answer in one paragraph

A **grant** is one ledgered fact: "person A holds fine word W on project P, narrowed to area X or kind Y, from T0 to T1,
because R, granted by G". It adds exactly one fine word and never a role, a table word or clearance. A closed table
`schema/settings/grantable-words.yaml` lists the words a grant may carry (first slice: `schedule.certify`,
`quality.inspection.verify`, `permits.resume`) and, per word, the narrowing it supports. The resolver gains one extra
question, asked only after the role path said no, at two seams (the command check and the controller gate in front of
it). Grants live on a stream of their own, are revoked by a new event, expire by their own `expires_at` (compared in
Python at an explicit `now`, as ADR-0029 computes on read), and are audited by a read that lists the command events the
person ran in the window ("possible uses"; no second write at the access call sites). Only persons hold grants in this
design: an agent holds none and files nothing under one (deferred, section 5.3). `permits.suspend` stays open to every
`user` and the stop-work parties stay as P2-FIELD built them (section 5.1); a restricted mode is not built.

## 1. What exists and the gap

| Fact today | Where | Consequence |
|---|---|---|
| Three table words `read`, `user`, `controller`; a role is a set of table words | `module-roles.yaml` | `schedule.certify` needs `controller`; so does every other controller word of the module |
| A fine word is mapped to its table word once, at start-up, and then forgotten | `access_words.table_word`, `module_roles.command_index` | the check cannot ask "does A hold this one word"; a role holder holds all words of that table word |
| Roles are per account, project and module; an explicit grant replaces the derived roles | `effective_roles` (ADR-0021 d3) | to certify, an expert needs `superuser` of schedule: approve, upload, configure, certify, everything |
| Agents hold `viewer` or `user` only; filing needs an explicit module `user` grant; the command's own word is checked at accept | `agent_roles`, `check_filing` | an agent can never hold `controller`; "agents can certify selectively" (Q9) has no seat |
| The derived `user` role gives every active person `user` in every module, so `permits.suspend` (word `user`) | `derive` block | the whole roster may stop work, by design (P2-FIELD Q15); this design leaves it |
| Two gates stand in front of the scoped check: the controller gate `RoleAuthorizer._may_control` (derived or explicit grant, no project) and, for a proposal, `_require_access` | `auth/provider.py`, `services/proposals.py` | a person without the role is refused before the resolver is reached; both must be named (section 3.1) |
| `act_as_person` runs the command under the person's own words | `channels/act.py` | a text act is only as wide as the person's words and the caller's closed `allowed` set |

The gap is one missing seat between "no word" and "the whole module role": a named word, named scope, named time.

## 2. The grant

### 2.1 Record: stream `core.WordGrant`, projection `cur_word_grant`
| Field | Rule |
|---|---|
| `grant_id` | ULID; the stream id |
| `account_id` | the grantee: kind `person` only. An agent, a `sim` account and a service actor are refused at grant (closed reason `account_kind`; agents are deferred, section 5.3) |
| `word` | one fine word of the grantable table; a table word, `admin`, `company` or an unlisted word is refused |
| `project` | `project:<id>` only. Never `company`, never `*` |
| `narrow` | zero or more `{key, value}` from the keys the word's table row names: `area` (text, folded as permits areas are), `kind` (the record's subtype: a schedule certification kind, an inspection type, a permit type). Scalars only, at most 64 characters |
| `not_before`, `expires_at` | UTC. `expires_at` required, at most `grants.max_days` (180) after the grant. A renewal is a new grant |
| `reason` | 1 to 500 characters, shown to the grantee and the admins only; refused if it holds a ULID-shaped token (a record id); the CLI and web say "do not name records or people: the grantee reads this" |
| `granted_by`, `confirmed_by` | two accounts when the word or the grantee needs it (section 4); never the grantee |
| Events | `WordGrant.Granted`, `WordGrant.Confirmed`, `WordGrant.Revoked` (with a reason). Nothing is edited; a change is revoke plus grant |

No single-record scope in v1: a record id inside a grant makes every grant list a place a hidden id could appear
(ADR-0029 d1 refuses the same). `kind` and `area` carry the real asks ("only baselines", "only unit 3").
Status is derived on read: `pending` (no confirm yet), `waiting` (before `not_before`), `active`, `expired`, `revoked`.
The three account-stream events of ADR-0021 stay as they are; this is a new stream type so a grant has its own id,
window and audit, which a `(account, project, module, role)` row cannot hold.

### 2.2 The grantable-words table (`schema/settings/grantable-words.yaml`, data, human gate to change)
Per word: `label` (plain text, "certify a schedule"), `module`, `narrow` (the keys it supports, with a plain label each),
`events` (the primary event types its command writes, for the audit), `confirm` (second approver always). Load-time
checks, all fail closed at start-up:
- the word exists in `access-words.yaml` and its table word is `controller` (a `user` word is never grantable: a grant of
  a word everyone already holds adds nothing, and the restricted mode that would use it is deferred);
- the command has no mark `delegation: excluded:<reason>` of ADR-0029 d7 with reason `admin`, `money`, `access`,
  `schema`, `setting`, `external`; no command that changes a class, a role, a grant or a setting is ever listed;
- the command is excluded from proposals (an `act` row in `tests/tools/proposable_exclusions.toml`, absent from
  `PROPOSABLE`): a grantable command that became proposable stops start-up, so the accept check (section 3.1, seam 2)
  can never meet a grantable word until the deferred agent gate adds its lookup;
- every listed `narrow` key has a **facts hook** for the command (section 3.2); a word with a key and no hook is a
  start-up failure, never "treated as wide".

| First-slice word | Command | Narrowing (fact read by the hook) | Confirm |
|---|---|---|---|
| `schedule.certify` | `CertifyScheduleSnapshot` | `kind` (baseline, update, recovery) | no |
| `quality.inspection.verify` | `VerifyInspection` (stands in for "sign an ITR" until M8 adds its words) | `kind` = the inspection `point` (hold, witness, review, surveillance); `area` = the inspection's own `area` column (`cur_quality_inspection.area`, nullable, at most 64 characters, indexed) | no |
| `permits.resume` | `ResumePermit` | `kind` (permit type), `area` (the permit's `area`) | yes |
A null fact never matches a narrowed entry (fail closed). Pressure-test certificates and ITR signature words join as rows
when their modules exist: a row plus a facts hook.

## 3. Resolution: one extra question after the role path

### 3.1 Order, the two seams and the clock (the first step that applies decides)
**Seam 1: the command check.** `require_command_access(conn, command, holder, now=None)` today: command to
`(module, table word)`, then `holds_word`. New:
1. Path A, unchanged: `effective_roles` gives the table word. Nothing else is asked; no grant is read.
2. Path B, only if the command's fine word is in the grantable table. It starts with the positive test
   `holder.kind == "person"`; every other kind (agent, `sim`, service) answers "not covered" (fail closed). Then: the
   account is live, and a grant row exists for the account and word with `project` equal to the command's scope, not
   revoked, confirmed where the word or grantee needs it, `not_before <= now < expires_at`, and every `narrow` entry
   equal to the fact the module's hook returns for this command (folded text compare). All other cases: refuse with
   today's one text, `<Name> needs the <word> access word for <module> on <scope>`.
3. A grant never changes `effective_roles`, `holds_word` for any other command, `granted_holds`, `scoped_holds("controller")`
   or any `RoleAuthorizer` result for a command it does not cover: it answers only `grant_covers(conn, holder, scope,
   word, facts, now)`.

**Seam 1b: the controller gate.** The API checks `control.command.<Name>` through `RoleAuthorizer._may_control` before the
endpoint calls the resolver; for a person with no controller role it refuses at once, so path B alone would never be
reached (demo clause 2). `_may_control` gains one coarse lookup after `derived_holds` and `self._granted`: for a person
and a command whose fine word is grantable, `has_active_grant(conn, account_id, word, now)` over any project and any
narrowing. It is a "may be allowed here" answer only, as `granted_holds` is; the endpoint's scoped path B still decides.
The grantable commands are controller-word commands, so they are already in `controller_actions`.

**Seam 2: the accept check.** `proposals._require_access` (fed by `holds_access` with `principal.is_controller`) refuses a
person who lacks the proposal's access before `_require_module_access` runs. All three first-slice commands are `act`
exclusions and not proposable, so no grantable command can be a proposal; the seam is named and closed by the start-up
check of section 2.2, and gets no lookup (it would be unreachable code). The deferred agent-filing gate adds it.

**The clock.** One mechanism: an explicit keyword `now: datetime` (timezone-aware UTC). Each entry point reads its unit's
injected clock once (`clock: Clock = utcnow`, the convention of `auth/accounts.py`; `AuthProvider` already holds one) and
passes the value to `require_command_access`, `grant_covers`, `has_active_grant`, `holds_fine` and the authorizer;
`now=None` means `utcnow()` read once at the top of the call, so one command is judged at one instant. It is not a
contextvar: `tl_core.util.effective_time` is a contextvar that stamps `effective_at` for simulated scopes, and reusing it
would let a client-set instant widen or narrow real access, while a new one is hidden state inside access code that
worker threads inherit. The grant query has no time predicate; Python parses the stored `iso_z` text (`parse_iso`) and
compares `not_before <= now < expires_at` (start inclusive, end exclusive), so sqlite and Postgres cannot disagree.
Tests at 1 microsecond before, at and after both ends, on both adapters, for the five entry points and the text path.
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
`holds_word`/`words` comparison on a grantable fine word outside the resolver and the one authorizer lookup of seam 1b. `command_index()` keeps its shape; a new
`fine_index()` returns `{command: fine word}`.

## 4. Granting, revoking, expiring, listing, auditing
| Act | Who | Rules |
|---|---|---|
| Grant (`GrantWord`) | an active platform admin, or the project admin of that project (P2-UX2-PA1) | never to oneself; grantee must be active; `reason` required; grantee must be a person (an agent, `sim` or service grantee is refused); a word with `confirm`, or an external account (when that role exists) leaves the grant `pending` until `ConfirmWordGrant`; a reason holding a ULID-shaped token is refused |
| Confirm | a second active admin of the same reach, not the grantor, not the grantee; with one admin, the owner account (ADR-0029 d5) | a pending grant covers nothing |
| Revoke (`RevokeWordGrant`) | either approver, the grantor or any admin of that reach, alone and at once | grantee may also revoke their own (`surrender`) |
| Expire | the clock | computed on read; no event; a lapsed grant stays listed as `expired` |
All three are `access` class commands: `excluded:access` for delegation, never proposable, never an agent act (an agent
cannot grant, confirm or revoke, and cannot be the grantor of a confirm).

**List** (`list_word_grants`): an admin sees every grant; a project admin those of their projects (other projects
answer the one refusal of `module_grants.REFUSED`); a person sees their own; everyone else nothing. Status, word label,
scope, window, reason, grantor. **Audit** (`word_grant_uses`, labelled "possible uses"): the command events of the grant's
`events` list written by the grantee in the grant's window, joined to the grant by project and window. The list cannot say
whether a role or the grant allowed a command (that would need role history at event time), so it never says "by role"
and a use the person's role also allowed still appears; it is a lead for review, not proof. Whether to stamp
`via: grant:<id>` on the command event is owner question G11 (default no). No event is written per use, so no access call
site grows a write. The join runs the viewer filter over the **primary event's stream first**, before the count and
before LIMIT; a use of a hidden record is absent and uncounted (an admin is not clearance). Events of the stream are
hidden on `/events`, `/stream` and the feed (`INTERNAL_STREAM_TYPES`), on the webhook dispatcher and in the lake sync
(the three hiders of the README baselines table, fail closed); the filtered read is the only door.

## 5. Interactions

### 5.1 The derived `user` role and `permits.suspend` (P2-FIELD Q15): left as built
Today every active person holds `permits.suspend` through the derived `user` role, and P2-FIELD notifies the project's
holders of a module role. Decision (owner question G1, default as below): **suspend stays open to every `user`**, because
the stop-work rule of `permits.md` (anyone on the job stops work) is a safety rule and a stop-work that a mis-set grant
could block is the worse failure. **Who is told on a HALT is not changed here**: replacing `suspend_holders` by the
`issued_by` and `permits.resume` holders would drop today's recipients and, with no `issued_by` and no controller, notify
nobody; it also edits merged P2-FIELD code and tests. It is a deferred P2-FIELD follow-up (README Deferred), only if the
owner asks. A restricted mode (limiting an open word to role and grant holders) is not designed here; it would change
`effective_roles` and so is not a pure addition. A grant never touches `may_suspend`, `holds_word` of a `user` word or the
HALT plan.

### 5.2 Confidentiality
A grant gives no clearance (ADR-0021 d6, ADR-0016 d2). A grantee who cannot read a restricted snapshot cannot certify it:
the record is missing to them. Grant data carries no record id and no record text (`word`, scope text, reason, ids of
accounts). `reason` is free text by an admin: it is shown only to the grantee and admins and is never put in a feed card,
notice, text or export; the grantee may lack clearance for a record an admin might name in it, so the CLI and web say "do
not name records or people" and the command refuses a reason holding a record id (a ULID-shaped token). The grant list,
the audit and the surfaces over them are new reads: a walking test as five readers (the AGENTS rule) plus a grantee with
no clearance, the filter before any count. The stream is a company-scope account-like stream: redacted and hidden as
account events are.

### 5.3 Agents, simulator accounts, service actors
| Principal | Rule |
|---|---|
| `agent:` | Holds no grant and files nothing under one in this design. `GrantWord` refuses an agent grantee (`account_kind`); path B refuses any holder whose kind is not `person`; `check_filing`, `agent_scope`, `AGENT_MAY_NOT` and the proposable-exclusion pins are unchanged. An agent never certifies and does not file a certification (owner default G3). |
| `sim` | Refused at grant, closed reason `account_kind`; a test world uses a person account |
| `svc:` | Declared access only (ADR-0017 d7); no grant can name a service actor |
| Agent filing and direct agent certification | Deferred behind their own ADR (amending ADR-0029 d7 item 8 and ADR-0027 d7) and owner gate A-GRT-AGENT. That work would reverse the `act` pins of `CertifyScheduleSnapshot` and `ResumePermit`, add a proposal type and an `access_of` row, give `check_filing` a path B, allow a confirmed 90-day agent grant, and add the lookup to seam 2. Shadow evidence first. |
Relation to ADR-0029: one grant model is intended later, two records now. A grant answers "may this person hold word W
here"; a delegation policy answers "may this agent's proposal be accepted without a person". Neither implies the other.

### 5.4 SMS and chat (`act_as_person`, `receive`)
`act_as_person` runs the command under the person's own account, so path A or B is decided inside its unit with that
unit's `now`. The caller's closed `allowed` set is not widened: no grantable word (`schedule.certify`,
`quality.inspection.verify`, `permits.resume`) is on it (tier A is the stop-work act only; sign-offs never cross the
channel), so a text act never reaches path B; a unit test with a test-only widened set proves the unit-time evaluation and
the fixed refusal after a revoke. The words a person holds appear in no text: notices carry a key, a kind and a link
(ADR-0038). `HALT <area>` and its parties are unchanged. Source `channel:<binding>` is kept on the command events.

## 6. Display, plain and technical
Plain (default): "Ana Silva may certify schedules on P200 (update kind only) until 2027-03-01. Granted by J. Roy:
covers the Q1 update." Technical (admin, or `--technical`): grant id, `schedule.certify`, table word
`controller`, narrow keys, event ids, confirmer. Labels come from the table row (`label` and the `narrow` labels), so no
word key reaches a plain screen; the plain walk and `display.find_technical` run over every new screen. All user text
takes one constant `LABEL = "Authorizations"`; the code name is `word_grants` (`tl grant`).
| Face | What |
|---|---|
| CLI | `tl grant add <account> <word> --project --kind --area --until --reason` (with the hint "do not name records or people"), `confirm`, `revoke`, `ls`, `show`, `uses` ("possible uses"), `words <account> <project>` (what a superuser role holds, for narrowing a person down); `tl whoami` gains "You are authorized to ..." |
| API | admin routes for the three commands; reads `GET /admin/word-grants`, `/admin/word-grants/{id}`, `/me/authorizations`; all on `AGENT_MAY_NOT`; no MCP tool |
| Web | People page tab "Authorizations": a read-only list and the grantee's own list. The grant form and revoke, the TUI admin screen, the seed generator and the tour shot are deferred (README) |
| Feed | one low-importance card to the project admins on grant, confirm, revoke; nothing by text or chat |
The `Certify` action shows to the grantee in the logs through `holds_fine` (the same hook as the command check).

## 7. Migration
None (ADR-0034). Roles and derived roles work as today; path A is first, so no existing holder changes. A grant is
additive; to narrow a person an admin revokes their `superuser` grant and grants the words they need (`tl grant words`
lists them). Contracts changed once, with fixtures regenerated, no shim: `command_index` stays, `fine_index` is new,
`ModuleSpec.grant_facts` is new and optional, `RoleAuthorizer` gains one optional lookup, `schema/core/auth.yaml` gains
the stream and projection, one table file, the setting `grants.max_days`. Baselines moved are listed in the README table
and held by the owner; nothing in the SMS or notification code changes.

## 8. Size and slicing
Two increments (README): **P2-GRANTS-A** (spine, two seams, first words: 4 pieces G1a, G1b, G2, G3 and 8 tickets) ends in
a working certify by a granted expert on the CLI; **P2-GRANTS-B** (reads, walks, web list: 1 piece G4 and 6 tickets) adds
the audit and the read surfaces. Five pieces and 14 tickets, about 7 rounds, 7 owner gates; the access and security
classes make every piece an owner gate (approval matrix: `tl_core/auth/` is OWNER).

## 9. Test strategy
Resolver matrix (role / grant / none by narrow hit / miss / hidden / null fact by before / at / after both window ends by
revoked / pending by person / agent running the command / `sim` / service / `act_as_person` / admin), both adapters, an
explicit `now`. Property: a grant never changes any role answer, at `_may_control` and at the accept check (random grants,
byte-equal answers with and without them). AST: five entry points plus the text path, no stray word comparison, every
narrowed word has a facts hook, every grantable command is excluded from proposals. Hide tests: changefeed, webhook
dispatch, lake sync. Walks as five readers plus a grantee with no clearance over list, show, uses, `/me` and the web rows
(written with G4; runs follow the 2026-12-19 reading of deferrals, one sqlite run at G4). Sentinels at G2 (kill-test: a
grant that raises a table word; expiry off by one; revoke ignored; a narrow miss treated as cover; a `sim` or agent
allowed; `_may_control` widened for a command the grant does not name). Demo clauses 1 to 8 of the README.

## 10. Risks
| Risk | Control |
|---|---|
| The seams are access code on every command path: a slip widens access | one function, path A first, a property test over both seams, owner gate on G2, sentinels |
| The controller gate lets a person with any grant of a word reach the endpoint | it is a coarse "may" only; the scoped path B decides; a test per narrowing miss |
| A narrowing key with no hook reads as "wide" | start-up failure; test per table row |
| The UI offers or hides an action the command disagrees with | one `holds_fine` over the same hook; demo clause 2 asserts both |
| Grant text leaks (reason, ids) | no record id; reason shown to grantee and admins only; id token refused; five-reader walk plus a no-clearance grantee |
| The audit is read as proof of use | labelled "possible uses"; no "by role"; owner question G11 for a stamp |
| A grantable command becomes proposable | start-up refuses it |
