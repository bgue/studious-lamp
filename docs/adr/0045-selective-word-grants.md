# ADR-0045 — Selective word grants: one fine access word to one named account, scoped and expiring

Status: proposed (design session for roadmap row 9, 2026-12-20; plan check pending; the owner decides: access,
core interface, schema)
Date: 2026-12-20
Deciders: design session (draft); the owner decides (access words, `tl_core/auth`, schema, agents)
Brief sections: §8, §11.3, §18.12, §25.5; ADR-0009, ADR-0013, ADR-0014, ADR-0016, ADR-0021, ADR-0027, ADR-0029,
ADR-0034, ADR-0036 (d9), ADR-0038

Number note: 0042 is the quality design's; 0045 follows ADR-0044. If the number is taken differently at merge, the
orchestrator renumbers this file and its citations (the design, the P2-GRANTS plan).

## Context
The owner's answer of 2026-12-11 (Q9) says agents can act and experts, agents included, can certify selectively. Today
the smallest thing a person can be given is a module role (ADR-0021): `superuser` of schedule holds every
controller-level word of the module, so certifying a schedule means also approving, uploading and configuring. A fine
word such as `schedule.certify` is mapped to its table word at start-up and then forgotten, so the check cannot ask
for one word. An agent can hold only `viewer` or `user`. And the derived `user` role gives every active person
`permits.suspend`, which P2-FIELD found when the stop-work notice reached the whole roster (Q15). The design is
`docs/build-spec/module-designs/selective-grants.md`; the plan is `docs/tickets/P2-GRANTS/README.md`.

## Decision
Add a ledgered **word grant**: one fine word of a closed grantable table, held by one named account on one project,
optionally narrowed by area or kind, with a required window, a reason and a revoke; it adds that word and nothing else.

1. **A grant is its own stream.** `core.WordGrant`, id `grant_id`, events `WordGrant.Granted`, `WordGrant.Confirmed`,
   `WordGrant.Revoked`, projection `cur_word_grant`. Fields: account, word, `project:<id>` (never company, never `*`),
   zero or more narrowing entries, `not_before`, `expires_at` (required, at most `grants.max_days`, 180, agents 90),
   reason, granted by, confirmed by. Expiry is computed on read; no expiry event is written. A change is revoke plus
   grant. No record id in a grant (ADR-0029 d1).
2. **Only a closed table of words is grantable.** `schema/settings/grantable-words.yaml` (data, human gate). Each
   word must exist in `access-words.yaml` with table word `controller` (a `user` word only if `restrictable`, d9),
   must not be excluded by ADR-0029 d7 reasons `admin`, `money`, `access`, `schema`, `setting`, `external`, and every
   narrowing key it lists must have a facts hook on the command. A bad row stops start-up (fail closed).
3. **One extra question, asked second.** The role path (`effective_roles`, unchanged) answers first. Only on "no", and
   only for a grantable word, `grant_covers(conn, holder, scope, word, facts)` asks for an active grant at the
   injected clock whose project and narrowing equal the command's. A grant changes no role answer, no table word, no
   `granted_holds`, no `RoleAuthorizer` result and no clearance; a property test pins it. Revocation and expiry act on
   the next call.
4. **Facts come from the module, hidden equals missing.** `ModuleSpec.grant_facts` returns only the narrowing facts of
   the command's record, read under `system_view`; a missing, hidden or other-project record returns `None`, which a
   narrowed grant reads as "not covered", with today's one refusal text. Separation rules stay in handlers.
5. **Who grants.** An active platform admin, or the project admin of that project; never to oneself; a second admin
   confirms when the grantee is an agent, the word is flagged `confirm`, or the grantee is an external account; the
   grantee may surrender. Grant, confirm and revoke are `access` commands: never proposable, never an agent act.
6. **Agents hold a grant to file, not to act.** A grant to an agent (word flagged `agent: file`, confirmed, at most 90
   days) lets the agent file the proposal of that command (`check_filing` path B). The accept still needs a person who
   holds the word (ADR-0014). The agent never runs, accepts or certifies by itself; a stopped agent covers nothing.
   Direct agent certification needs a later ADR amending ADR-0029 d7 and ADR-0027 d7. `sim` accounts and `svc:`
   actors are refused as grantees. One grant model with ADR-0029: they share the exclusion marks, two-person confirm,
   stop switch and required expiry; the policy automates an accept, the grant gives the right.
7. **Audit is derived, not written.** The uses of a grant are the command events of the table row's `events` list
   written by the grantee in the grant's window, read through the viewer filter of the event's own stream before count
   and LIMIT. No write is added at the five access call sites or the text path.
8. **Text acts are no wider.** `act_as_person` reads the grant inside its own unit and keeps the caller's closed
   `allowed` set; no grantable word except the stop-work act can run by text.
9. **Suspend stays open; who is told changes.** `permits.suspend` remains a `user` word (stop-work is a safety rule).
   The parties of a HALT become the `issued_by` of the permits plus the holders of `permits.resume` by role or covering
   grant. A project setting `grants.restrict.<word>` may limit a `restrictable` word to role and grant holders; it is
   off by default, needs a second admin, keeps the admin floor, and is built last. Owner question G1 decides whether
   it is built at all.
10. **No migration.** Existing roles and derived roles are untouched (ADR-0034); a grant is additive.

## Consequences
- Contracts changed: `ModuleSpec.grant_facts` (optional), `module_roles.fine_index()`, `require_command_access` path B,
  `agent_scope.check_filing` path B, `scoped_holds` gains `holds_fine`, `schema/core/auth.yaml` (stream, projection,
  three events), `INTERNAL_STREAM_TYPES`, the grantable table, settings `grants.max_days` and `grants.restrict.*`,
  `channels/notify/fanout.py` (`resume_holders` replaces `suspend_holders`).
- Tickets re-issued: none. P2-FIELD's DEFERRED row "a supervisor and authority per area" and Q15 are answered by d9.
- Gates affected: `tl_core/auth/`, words, schema and `proposals` paths are OWNER class (approval matrix); each piece has
  its own gate; one security review per increment.

## Alternatives considered
| Option | Why not |
|---|---|
| One company-wide role per expert (ADR-0013 repeated) | Roles multiply and still hold every word of a table word |
| Split `controller` into fine roles in `module-roles.yaml` | Every new word edits the role table; no scope, time or per-person reason |
| A grant row per `(account, module, fine word)` in `cur_account_module_role` | No window, narrowing, confirm or audit; mixes roles and words |
| A grant of an arbitrary word | Opens `admin`, money and access words; the closed table is the review point |
| Single-record grants | A record id in every grant list is a hidden-id leak (ADR-0029 d1) |
| An `Exercised` event per use | A write at five call sites and the text path; the audit can be derived from events that exist |
| Make `permits.suspend` selective now | A mis-set grant could block a stop-work; the real need (who is told) is solved from data |
| Agents certify by themselves | Contradicts ADR-0027 d7 and ADR-0029 d7; needs shadow evidence and its own ADR |
