# ADR-0045 — Selective word grants: one fine access word to one named account, scoped and expiring

Status: proposed (design session for roadmap row 9, 2026-12-20; plan check answered, revised v0.2; the owner decides:
access, core interface, schema)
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
`permits.suspend`, which P2-FIELD found when the stop-work notice reached the whole roster (Q15); this ADR leaves that
as built (d9). The design is
`docs/build-spec/module-designs/selective-grants.md`; the plan is `docs/tickets/P2-GRANTS/README.md`.

## Decision
Add a ledgered **word grant**: one fine word of a closed grantable table, held by one named person on one project,
optionally narrowed by area or kind, with a required window, a reason and a revoke; it adds that word and nothing else.

1. **A grant is its own stream.** `core.WordGrant`, id `grant_id`, events `WordGrant.Granted`, `WordGrant.Confirmed`,
   `WordGrant.Revoked`, projection `cur_word_grant`. Fields: account (kind `person` only), word, `project:<id>` (never
   company, never `*`), zero or more narrowing entries, `not_before`, `expires_at` (required, at most
   `grants.max_days`, 180), reason, granted by, confirmed by. Expiry is computed on read; no expiry event is written. A
   change is revoke plus grant. No record id in a grant (ADR-0029 d1); a reason holding a record id is refused.
2. **Only a closed table of words is grantable.** `schema/settings/grantable-words.yaml` (data, human gate). Each
   word must exist in `access-words.yaml` with table word `controller`, must not be excluded by ADR-0029 d7 reasons
   `admin`, `money`, `access`, `schema`, `setting`, `external`, must be excluded from proposals (an `act` pin), and every
   narrowing key it lists must have a facts hook on the command. A bad row stops start-up (fail closed).
3. **One extra question, asked second, at two seams.** The role path (`effective_roles`, unchanged) answers first. Only
   on "no", only for a grantable word and only for a holder of kind `person` (tested positively; agent, `sim` and
   service answer "not covered"), `grant_covers(conn, holder, scope, word, facts, now)` asks for a confirmed, unrevoked
   grant with `not_before <= now < expires_at` whose project and narrowing equal the command's. The first seam is
   `require_command_access`. The second is the controller gate `RoleAuthorizer._may_control`, which refuses a person
   without the role before the resolver is reached: it gains one coarse lookup (`has_active_grant`, any project), and the
   scoped path B still decides. The accept check (`proposals._require_access`) is named and closed: no grantable command
   is proposable, and the start-up check keeps it so. A grant changes no role answer, no table word, no `granted_holds`,
   no other `RoleAuthorizer` result and no clearance; a property test over both seams pins it. Revocation and expiry act
   on the next call.
4. **The clock is an explicit `now`.** Each entry point reads its unit's injected clock once and passes `now` to the
   resolver; `None` means `utcnow()` read once per call. Not a contextvar (`effective_time` stamps simulated
   `effective_at` and must not steer access). Window times are compared in Python on parsed ISO text, start inclusive and
   end exclusive, so both adapters agree.
5. **Facts come from the module, hidden equals missing.** `ModuleSpec.grant_facts` returns only the narrowing facts of
   the command's record, read under `system_view`; a missing, hidden, other-project or null fact is `None`, which a
   narrowed grant reads as "not covered", with today's one refusal text. Separation rules stay in handlers.
6. **Who grants.** An active platform admin, or the project admin of that project; never to oneself; a second admin
   confirms when the word is flagged `confirm` or the grantee is an external account; the grantee may surrender. Grant,
   confirm and revoke are `access` commands: never proposable, never an agent act.
7. **Agents hold no grant in this ADR.** An agent grantee is refused, as are `sim` accounts and `svc:` actors; an agent
   never certifies and does not file a certification. Agent filing (a confirmed 90-day grant letting an agent file the
   proposal that a person who holds the word accepts) and direct certification are deferred behind their own ADR,
   amending ADR-0029 d7 and ADR-0027 d7, and their own owner gate; they would reverse the `act` pins of
   `CertifyScheduleSnapshot` and `ResumePermit`.
8. **Audit is derived, not written, and says "possible uses".** The uses of a grant are the command events of the table
   row's `events` list written by the grantee in the grant's window, read through the viewer filter of the event's own
   stream before count and LIMIT. The list cannot tell a role pass from a grant pass and never claims to. No write is added
   at the access call sites or the text path. Stamping `via: grant:<id>` on the command event is the owner's choice
   (question G11), default no. The grant stream is hidden in the changefeed, the webhook dispatcher and the lake sync.
9. **Text acts are no wider; suspend and its parties stay as built.** `act_as_person` evaluates inside its own unit and
   keeps the caller's closed `allowed` set; no grantable word is on it. `permits.suspend` remains a `user` word
   (stop-work is a safety rule) and the parties of a HALT are P2-FIELD's, unchanged. A restricted mode and a change of
   the parties are not part of this ADR (deferred).
10. **No migration.** Existing roles and derived roles are untouched (ADR-0034); a grant is additive.

## Consequences
- Contracts changed: `ModuleSpec.grant_facts` (optional), `module_roles.fine_index()`, `require_command_access` path B and
  its `now` keyword, `RoleAuthorizer._may_control` (one coarse lookup), `scoped_holds` gains `holds_fine`,
  `schema/core/auth.yaml` (stream, projection, three events), the three hidden-stream sets (`changefeed/filters.py`,
  `webhooks/dispatch.py`, `tl_lake/sync.py`), the grantable table, setting `grants.max_days`. Unchanged: `check_filing`,
  `agent_scope`, `proposals`, `channels/notify/fanout.py`, `AGENT_MAY_NOT` apart from three new rows.
- Baselines (event catalog and schema pins, webhook delivery, the OpenAPI baseline and compat test, the lake and
  changefeed hiders) are listed in the plan and held by the owner; no ticket refreshes one (gate A-GRT-BASE).
- Tickets re-issued: none. P2-FIELD's Q15 is answered "suspend stays open"; its DEFERRED row "a supervisor and authority
  per area" stays open.
- Deferred, each behind its own gate: a different set of HALT parties, agent filing of certify and resume proposals,
  a restricted mode, the web form, TUI screen, seed and tour.
- Gates affected: `tl_core/auth/`, words, schema and `proposals` paths are OWNER class (approval matrix); seven gates
  across two increments, one security review per increment.

## Alternatives considered
| Option | Why not |
|---|---|
| One company-wide role per expert (ADR-0013 repeated) | Roles multiply and still hold every word of a table word |
| Split `controller` into fine roles in `module-roles.yaml` | Every new word edits the role table; no scope, time or per-person reason |
| A grant row per `(account, module, fine word)` in `cur_account_module_role` | No window, narrowing, confirm or audit; mixes roles and words |
| A grant of an arbitrary word | Opens `admin`, money and access words; the closed table is the review point |
| Single-record grants | A record id in every grant list is a hidden-id leak (ADR-0029 d1) |
| An `Exercised` event per use | A write at five call sites and the text path; the audit can be derived from events that exist |
| Make `permits.suspend` selective now, or restrict it by setting | A mis-set grant could block a stop-work; a restricted mode also changes `effective_roles`, so it is not a pure addition. Deferred |
| Change who is told on a HALT in this ADR | Drops today's recipients, can leave nobody to tell, and edits merged P2-FIELD code and tests. Deferred as a P2-FIELD follow-up |
| Agents certify by themselves | Contradicts ADR-0027 d7 and ADR-0029 d7; needs shadow evidence and its own ADR |
| Agents file under a grant in the first increment | Reverses the `act` exclusion pins of certify and resume and adds a proposal type; no exit-demo word needs it. Deferred behind its own ADR and gate |
| A contextvar clock for grant windows | Hidden state in access code; the existing `effective_time` contextvar is for simulated event time |
