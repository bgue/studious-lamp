# Increment plan — P2-GRANTS: selective authorization grants (roadmap row 9)

Status: planning (design v0.2 of 2026-12-20; plan check answered, F1 to F14 below; no unit is dispatched before the owner
answers G1 to G3 and G11 and accepts ADR-0045). Two increments, A then B. Contract: ADR-0045 (proposed); design
`docs/build-spec/module-designs/selective-grants.md`. Integration branch `p2/grants` (cut from trunk after P2-FIELD is
merged and P2-SCH2 is on it); unit branches `p2/grants-<id>`, worktrees `/home/user/wt/grants-<id>`. Process: `process-v3.md`
(demo first, one sitting per unit).

Scope after the plan check (orchestrator rulings): GRANTS adds persons' word grants and nothing else. It does not touch
who is told on a stop-work (P2-FIELD parties stay as built), does not let an agent file or hold a grant, and has no
restricted mode. Those three are DEFERRED rows (see Deferred), each behind its own owner gate.

## Objective
A company authorizes one named person to hold one fine word on one project, narrowed by kind or area and bounded in time,
without the module role. On the P200 demo project an outside scheduler certifies only `update` schedules for 30 days; a
revoked or expired grant refuses at the next call; every grant list, audit and screen answers hidden as missing and speaks
plain by default. An agent never certifies and never files a certification (owner default G3, unchanged).

## Demo (`dev/demos/P2-GRANTS.sh`, `just demo P2-GRANTS`, both backends; the acceptance test of every unit)
1. Base: three published snapshots, person `ana` (user only), agent `sched-bot`. `ana` is refused `certify` (the one text).
2. Admin grants `schedule.certify` to `ana` on P200, kind `update`, 30 days, with a reason. `ana` certifies an `update`
   (the Certify action shows in her log); a `baseline` is refused with the same text as no word; her other controller-level
   schedule commands stay refused; a hidden snapshot gives the same refusal as a missing one.
3. Window and revoke: before `not_before`, at and after `expires_at` (injected clock) and after `RevokeWordGrant` each
   refuse at the next call; the grant stays listed with its derived status; no event is edited.
4. Audit and display (increment B): `tl grant uses` lists `ana`'s certification as a possible use of the grant; plain reads
   "Ana Silva may certify schedules ..."; `--technical` (admin) adds the ids and the word key; the plain walk finds none.
5. Refusals: a grant to `sched-bot` (agent), to a `sim` account, a self-grant, a grant of `admin`, a `user` word or a
   non-table word, and a reason that carries a record id are each refused; a `permits.resume` grant stays pending (covers
   nothing) until a second admin confirms; the agent's token is refused on the three grant routes.
6. Hidden equals missing (increment B): five readers walk list, show, uses, `/me/authorizations` and the web rows; the
   restricted snapshot's use is absent and uncounted; no grant text names a record; a grantee with no clearance reads only
   their own grants.
7. Text path and HALT unchanged: with grants present, `HALT crane zone B` plans and notifies exactly the people it does on
   trunk (a foreman suspends; the parties are P2-FIELD's, not changed here); a text reply cannot certify, resume or verify
   (no grantable word is on the closed `allowed` set).
8. Migration: before any grant, every existing role holder (a document controller certifies) behaves as on trunk and
   `tl grant ls` is empty; a property run shows no role answer changed by any grant, at both seams.

## Prerequisites
| # | Prerequisite | Why |
|---|---|---|
| P1 | P2-SCH2 and P2-FIELD merged to trunk (certify command, `act_as_person`, HALT) | the first word and the text-path pin exist only there |
| P2 | Owner answers G1 to G3 and G11 and accepts ADR-0045 (gate A-GRT-1) | access, core interface, schema |
| P3 | `project_admin` (P2-UX2-PA1) on trunk | who grants on a project |
Safe to start before P2: the grantable table loader and its start-up checks (inside G1a), fixtures (T01), the piece specs.

## Increment A — P2-GRANTS-A: spine, resolver, first words (4 pieces, 8 tickets)
Tier rule: `01-tiers.md` section 6; every piece touches access, schema or a core interface, so every piece is a builder
piece and an owner gate (approval matrix: `tl_core/auth/`, words, schema). G1 is split (plan check F8): G1a is the data
and read side, G1b the access-worded commands.
| Unit | Tier | What | Demo | Review | Gate (approver: owner) |
|---|---|---|---|---|---|
| G1a spine | p | Schema `core.WordGrant` stream, three events, `cur_word_grant`, hidden stream type in the three hiders; grantable-words table loader and the start-up checks (word exists, table word `controller`, not excluded, hook present for every narrow key, every listed command is `act`-excluded from proposals); queries `list_word_grants` and `has_active_grant`; the `ModuleSpec.grant_facts` hook type (optional, lazy) | 8 | full | A-GRT-1 ADR and schema; A-GRT-BASE baselines |
| G1b commands | p | `GrantWord`, `ConfirmWordGrant`, `RevokeWordGrant` with the design section 4 rules (who, self, two-person, person-only grantee, `sim`, window, `grants.max_days`, reason length and no record id); settings `grants.max_days`; the three `AGENT_MAY_NOT` rows | 2, 5 | full | A-GRT-2 access commands |
| G2 resolver | p | `fine_index`, `grant_covers`, the two seams (design 3.1): `require_command_access` path B and `RoleAuthorizer._may_control` coarse lookup; the explicit `now` kwarg; `holds_fine` in `scoped_holds`; the AST tests (six entry points, no stray word comparison), the property test over both seams, the resolver matrix, boundary tests, five sentinels | 2, 3, 8 | full | A-GRT-3 resolver and first words (with G3) |
| G3 first words | p | Table rows and facts hooks for `schedule.certify` (kind), `quality.inspection.verify` (kind = inspection point, area), `permits.resume` (kind, area); the actions of those three logs call `holds_fine`; `access-words` unchanged. Starts beside G2 (it needs only the G1a hook type) and merges after it | 2 | full | A-GRT-3 (one read of G2 and G3) |
| T01 | t | fixtures: world with `ana`, `sched-bot`, three snapshots; a sample table for tests (`tests/fixtures/grants/`) | feeds all | lite | none |
| T02 | t | CLI `tl grant add`, `confirm`, `revoke` (plain output, reason required, hint "do not name records", never a password) | 2, 3, 5 | full | none |
| T03 | t | CLI `tl grant ls`, `show`, `words <account> <project>` | 2, 8 | full | none |
| T04 | t | `grant_text.py` plain and technical text from table labels; `find_technical` clean | 4 | full | none |
| T05 | t | API write routes (three commands) over the G1b commands; the `AGENT_MAY_NOT` rows are G1b's, T05 only wires the routes | 2, 5 | full | none |
| T07 | t | `tl whoami` line "You are authorized to ..." | 4 | lite | none |
| T08 | t | demo driver clauses 1, 2, 3, 5, 7, 8 | 1 to 3, 5, 7, 8 | full | none |
| T09 | t | `dev/demos/P2-GRANTS.sh`, `just demo` wiring, both adapters | all | lite | none |
Waves (at most 2 heavy slots: a builder or a ticket workflow; the supervisor round builds nothing): W0 specs; W1 G1a, T01;
W2 G2, G3 (both from G1a); W3 G1b, G4 (G4 after G2 and G3 merge, see B); W4 workflow T02 T03 T04, workflow T06 T11 T12 (B);
W5 workflow T05 T07 (review A starts when T05 merges), workflow T15; W6 workflow T08 T09, workflow T17 T18.
Merge order A: T01, G1a, G2 and G3 (one gate), G1b, T04, T02, T03, T05, T07, T08, T09. Critical path:
P2 -> G1a -> G2 -> G3 -> G1b -> T05 -> T08.
Gate per unit: `just gate-changed` and the pins the diff moves (`access-words` count, `AGENT_MAY_NOT`, event catalog, module
hooks, exclusions); `just gate-pg` for G1a and G2; whole-suite gate detached at the last merge. Increment A closes on demo
clauses 1, 2, 3, 5, 7 and 8, then security review A.

## Increment B — P2-GRANTS-B: audit, reads, web list (1 piece, 6 tickets)
Starts after G2 and G3 merge (A-GRT-3); it needs the resolver only for fixtures and the grants of G1a's projector.
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| G4 reads and walks | p | `word_grant_uses` ("possible uses": events of the row's `events` list by the grantee in the window; viewer filter on the primary stream before count and LIMIT); the filtered list, show and `/me` reads; the one walk test file (`test_word_grants_walk.py`, five readers over list, show, uses, `/me`, CLI, API, web rows, plus a grantee with no clearance); the hide tests for the changefeed, the webhook dispatcher and the lake sync; the `reason` guard | 4, 6 | full | A-GRT-4 reads and walks |
| T06 | t | API reads `GET /admin/word-grants`, `/admin/word-grants/{id}`, `/me/authorizations`, uses; thin over the G4 queries, the G4 walk test must pass unchanged | 4, 6 | full | none |
| T11 | t | CLI `tl grant uses` (counts after the filter, label "possible uses") | 4 | full | none |
| T12 | t | web People tab "Authorizations": read-only list and a grantee's own list | 4, 6 | full | none |
| T15 | t | plain walk entries for every new CLI and web screen and page (`test_plain_walk`), including the reason hint | 4 | full | none |
| T17 | t | demo driver clauses 4 and 6 | 4, 6 | full | none |
| T18 | t | one docs ticket: `docs/reference/authorizations.md` (plain page, the table of words), runbook `docs/runbooks/authorizations.md`, module README and AGENTS rows, AGENTS.md table row, the DEFERRED rows | all | lite | none |
Merge order B: G4, T06, T11, T12, T15, T17, T18. Critical path: G4 -> T06 and T12 -> T17.
Size of the whole plan: pieces 5 (G1a, G1b, G2, G3, G4), tickets 14 (8 + 6), about 7 supervisor rounds (W1 to W6 and the
close), owner gates 7 (A-GRT-1, A-GRT-BASE, A-GRT-2, A-GRT-3, A-GRT-4, A-GRT-SEC1, A-GRT-SEC2). Before the check: 5
pieces (6 with the G1 split), 19 tickets, 8 to 9 rounds, 10 gates.

## Baselines this plan touches (plan check F7; the owner holds every baseline, a ticket never refreshes one)
| Baseline or hider | Where | Moved by | Rule |
|---|---|---|---|
| Event catalog and event schemas (03 section 8) | `packages/tl-schema/.../generated/catalog/`, `generated/docs/event-catalog.md`, generated schema pins | G1a (`just gen`, committed with the source) | A-GRT-BASE reads the diff |
| Webhook delivery | `tl_core/webhooks/dispatch.py` (hard-coded on `ACCOUNT_STREAM_TYPE`), `filters.py` | G1a adds the grant stream type to the hidden set | G4 hide test: a subscription over all events never receives a grant event |
| Changefeed hidden types | `tl_core/changefeed/filters.py` `INTERNAL_STREAM_TYPES` (also read by `tl_cli/events.py`, `tl_api/routes/events.py` where an admin passes `()`) | G1a | `/events`, `/stream` and the feed hide it for non-admins; G4 hide test |
| Lake sync second copy | `packages/tl-lake/src/tl_lake/sync.py` `INTERNAL_STREAM_TYPES` (`core.Account` only) | G1a adds the grant stream type | G4 hide test: the lake never receives a grant row |
| OpenAPI baseline and compat gate | `docs/reference/openapi.baseline.json`, `packages/tl-api/tests/test_openapi_baseline.py`, `tl_api.openapi --compat` | T05, T06 add routes | the compat check must pass against the existing baseline (routes are additive); the baseline file is the owner's release step, never edited by a ticket; a compat failure goes to the orchestrator |
| Access-word and `AGENT_MAY_NOT` pins | `access-words` count test, `tests/tools/proposable_exclusions.toml`, `AGENT_MAY_NOT` | G1b (three rows), G3 (no new word) | read at A-GRT-2 and A-GRT-3 |

## Security rows (each row belongs to exactly one review)
Review A, at the close of A over `<integration base>..<merge of T05>` (units G1a, G1b, G2, G3, T05): SG1 to SG4, SG6, SG7,
SG8. Review B, at the close of B over `<A-close>..<B head>` (units G4, T06, T12, T15): SG5, SG9.
| Row | What the reviewer proves | Units |
|---|---|---|
| SG1 | A grant adds exactly one fine word: no table word, role, `granted_holds`, `scoped_holds("controller")`, `RoleAuthorizer` answer, workflow guard or clearance changes; the property test covers both seams (`_may_control` with and without a grant; the accept check unchanged) | G2, G3 |
| SG2 | Grantor rules: admin or project admin of that project; not self; second admin where required; only a `person` grantee; unlisted, platform, `admin`, `user`, money, access, schema, setting words refused; start-up refuses a bad table row; a reason with a record id refused | G1a, G1b |
| SG3 | Window and revoke exact at the injected `now` (before, at, after `not_before` and `expires_at`), same unit, both adapters; times compared in Python; no event edited; expiry has no write | G1a, G2 |
| SG4 | Facts hooks fail closed: missing, hidden, other-project, null fact and hook error are all "not covered"; the refusal text, status and shape equal the no-word case | G2, G3 |
| SG5 | Hidden equals missing in list, show, uses, `/me`, web; filter before count and LIMIT; no record id or text in a grant; `reason` shown only to grantee and admins; five readers plus a grantee with no clearance; the three hiders hide the stream | G4, T06, T12 |
| SG6 | Agents hold and exercise nothing: grant to an agent refused; path B tests `holder.kind == "person"` positively (agent, `sim`, service refused); `check_filing` and `agent_scope` unchanged; the proposable-exclusion pins unchanged; no MCP tool; `AGENT_MAY_NOT` rows | G1b, G2, T05 |
| SG7 | Text path: `act_as_person` evaluates path B inside its unit at its own `now`; the `allowed` set is unchanged; no grantable word is on it; HALT parties unchanged | G2 |
| SG8 | Every entry point (five of ADR-0021 d4 plus the text path) reaches `require_command_access` (AST), the authorizer seam is the only other place a grantable word is asked, no word comparison outside the resolver, every narrowed word has a hook | G2 |
| SG9 | Plain screens carry no word key, grant id, event id or table word (`find_technical`); the reason hint is present | T04, T15 |

## Human gates (approver: the owner; each gets an APPROVALS line; the orchestrator never approves them itself)
A-GRT-1 (ADR-0045 accepted before G1a is dispatched, and the G1a schema diff read before merge); A-GRT-BASE (the baselines
table above: generated catalogs, the three hiders, the OpenAPI additions; the owner refreshes the OpenAPI baseline at
release); A-GRT-2 (grant commands, G1b); A-GRT-3 (resolver and first words, G2 and G3 read together at G3, then both
merge); A-GRT-4 (reads and walks, G4); A-GRT-SEC1 and A-GRT-SEC2 (the two security verdicts). Seven gates.

## Deferred (written into `docs/build-spec/DEFERRED.md` by T18)
| Item | Why it waits | Gate when it comes |
|---|---|---|
| Who is told on a HALT: `issued_by` plus `permits.resume` holders instead of the project user roster (`suspend_holders`, P2-FIELD D13 and Q15) | Edits merged P2-FIELD code (`channels/notify/fanout.py`, its fanout test, the seed `SUPERVISOR`, P2-FIELD demo clause 4); with no `issued_by` and no controller the stop-work could reach nobody. Parties stay as built; suspend stays open to every user | A P2-FIELD follow-up piece, only if the owner asks (owner question G1 follow-up) |
| Agent filing of certify and `ResumePermit` proposals (`agent: file`, `check_filing` path B, agent grants of 90 days with confirm, the accept check lookup) | Both commands are `delegation: reserved` (`act`) in `proposable_exclusions.toml`, in `AGENT_MAY_NOT` and absent from `PROPOSABLE`; reversing them contradicts ADR-0029 d7 and ADR-0027 d7. An agent never certifies and does not file (G3 default) | Its own ADR and gate A-GRT-AGENT |
| Restricted mode (`grants.restrict.<word>`, derived `user` gives nothing for a restrictable word) | Default is No; it changes `effective_roles`, so it is not a pure addition (it contradicts SG1) | Only if the owner changes G1 to yes: an ADR amendment and its own gate |
| Web grant form and revoke, TUI admin screen (`F10`), seed generator `dev/seed/demo_project/grants.py`, tour shot (former T13, T14, T16, T19) | The exit demo needs only the CLI, the API and a read-only web list | A later increment after B |
| Stamp the grant on the command event (`via: grant:<id>`) | Owner question G11, default No | If the owner says yes: a small G2 change in the handler envelope and a schema line |
| Single-record scope, per-area supervisor record | Hidden-id leak (ADR-0029 d1); no area-authority record exists | Phase 3 |

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| A G2 sentinel survives, or the property test shows a role answer changed at either seam | stop; the piece goes back; no other unit merges |
| A facts hook cannot read the narrowing fact without a record read | stop; the owner decides drop that key or a column on the record (schema) |
| A command path calls `holds_word` directly for a grantable word and bypasses the resolver | gate-red; fix at the call site, never a second grant check |
| The OpenAPI compat check fails on an additive route | orchestrator; the baseline is never refreshed by a ticket |
| A grantable command becomes proposable (an `act` exclusion removed) | the start-up check refuses to load; this is the agent-filing gate, not a ticket |
| The owner wants agent certification or filing, restricted mode, or changed HALT parties | the Deferred rows above; each needs its own gate; not in this plan |

## Owner questions (each with the written default used if no answer comes)
| # | Question | Gate | Default |
|---|---|---|---|
| G1 | Should `permits.suspend` be selective (P2-FIELD Q15)? | access, safety | No. Suspend stays open to every `user` (the stop-work rule); who is told stays as P2-FIELD built it. No restricted mode is built (Deferred) |
| G2 | Who may grant, and who confirms? | access | An admin or the project admin of that project; never to oneself; a second admin confirms for an external account and for the `confirm` word (`permits.resume`); with one admin, the owner account |
| G3 | May an agent certify, or file a certification, by itself? | access, agents | No and no. An agent holds no grant in this plan. Agent filing and direct certification wait for their own ADR (amending ADR-0029 d7 and ADR-0027 d7) and gate |
| G4 | Scope keys | schema | Project, area, kind (record subtype) and a time window; no single record, no company-wide grant |
| G5 | Maximum length of a grant | settings | 180 days; a renewal is a new grant; `grants.max_days` sets it |
| G6 | First grantable words | words | `schedule.certify`, `quality.inspection.verify` (stands in for "sign an ITR" until M8), `permits.resume`; pressure-test and ITR words join as rows when their modules exist |
| G7 | External experts | access | Grants go to person accounts. An external-role account (designed in `external-parties.md`, not built) may hold a grant only with a second admin's confirm; no external account is created here |
| G8 | Does a grant give clearance? | confidentiality | No. A grantee who cannot read a restricted record cannot certify it; clearance stays a separate admin act (ADR-0016 d2) |
| G9 | Plain-text name and spelling | words | "Authorizations" (one `LABEL` constant; code name `word_grants`, CLI `tl grant`) |
| G10 | Tell the grantee by text or chat? | channel | No. One low-importance feed card to the project admins; nothing by text, chat or notice (ADR-0038: key, kind and link only) |
| G11 | Should each command event record which grant allowed it (`via: grant:<id>`, one payload field stamped by the handler envelope)? | audit, schema | No. The audit list is labelled "possible uses": commands the account ran in the grant's window that the word covers, whether a role or the grant allowed them; nothing says "by role" |

## Plan check
Pending items of the first pass are answered below. Open points the check tested: (1) `ModuleSpec.grant_facts` is enough for
`quality.inspection.verify`: the inspection record has its own nullable `area` column (`schema/modules/quality/inspection.yaml`,
`tl:ix_area`, at most 64 characters) and `point` for the kind, so no schema column is added; a null area never matches an
area-narrowed grant (F14); (2) the two-admin rule on a project with one admin: the owner account confirms (G2); (3) moot,
the parties are not changed; (4) the walk touches no `confidentiality.py` code, so the deferral reading of 2026-12-19
applies (written, not run; one sqlite run at G4).

Checked 2026-12-20 (TL92, planner tier; skill rule 8). Findings F1 to F14, then the designer's answers.
```
4 PLANCHK docs/tickets/P2-GRANTS/README.md
F1 HI seam: two coarse gates refuse before the resolver. RoleAuthorizer._may_control (derived_holds/granted_holds) refuses `control.command.CertifyScheduleSnapshot` for `ana`, and proposals._require_access/holds_access refuses her accept. Plan says RoleAuthorizer unchanged, so demo 2 and 5 cannot pass. Fix: name both seams in G2, add one grant lookup to each, widen SG1 property test over them, A-GRT-3.
F2 HI agent filing: certify is `delegation: reserved`, in proposable_exclusions.toml ("act"), AGENT_MAY_NOT, not in module.PROPOSABLE; `ResumePermit` likewise. Clause 5 (agent files a certify proposal) needs these pins reversed, a proposal type and access_of row, and contradicts commands.py "never delegated", ADR-0029 d7, ADR-0027 d7. Not in G3 or T05. Fix: list it in G3 with its own owner gate, or cut the agent clause and `agent: file` to a later increment (no exit-demo word needs it).
F3 HI clock: require_command_access, effective_roles, scoped_holds, may_suspend have no clock parameter; "injected clock" is unspecified across the five entry points, text path and fan-out. Fix: G2 spec fixes one mechanism (`clock=utcnow` kwarg or contextvar), compares times in Python not SQL for sqlite/pg parity, tests before/at/after boundaries both adapters.
F4 HI parties (G1 default): not safe. suspend_holders today = project holders of a module role (lchen, user); replacing with issued_by + permits.resume holders drops them, and with issued_by NULL and no controller the stop-work reaches nobody ("no one to tell"). Also edits merged P2-FIELD code: fanout.py, test_channels_notify_fanout (supervisor wording, alert text), seed channel.py SUPERVISOR, demo clause 4 (test_demo_p2_field_clauses_b); D13 owner review still pending. Design says "nearly whole roster"; code needs an explicit grant. Fix: decouple. Drop G4 parties, clause 7 fan-out part, A-GRT-7 from GRANTS; default G1 = suspend open and parties unchanged (union resume_holders in only if owner asks, as a P2-FIELD follow-up piece with demo clause 4 and test updates).
F5 MD restricted mode: default is No, yet G5, clause 9, SG10 stay in the plan. Restricted mode changes effective_roles (derived user gives nothing), contradicting SG1. Fix: remove G5, clause 9, SG10 now; keep a DEFERRED row; ADR d9 keeps only the sentence "suspend stays open".
F6 MD audit: uses inferred by event join cannot say role vs grant ("by role" needs role history at event time); role-held passes in the window show as grant uses. Compliance evidence would be a guess. Fix: resolver returns the path and the handler envelope stamps `via: grant:<id>` on the command event (no extra write site; owner decides), or label the list "possible uses" and drop "by role".
F7 MD events and baselines: three events plus stream touch the event catalog (03 §8), webhook catalog (P2-SCH2 D26 needed record_id), OpenAPI baseline `docs/reference/openapi.baseline.json` and compat test, generated schema pins. INTERNAL_STREAM_TYPES has a second copy in tl_lake/sync.py (core.Account only): grant events would sync to the lake. Fix: G1 and G4 specs list each baseline and hider; add owner gate A-GRT-BASE (owner holds baselines); lake and webhook hide test.
F8 MD tiers: G1 is too big (schema, loader, start-up checks, three commands with eight rules, query, settings; over 400 lines). Fix: split G1a schema, loader, queries, `grant_facts` type; G1b commands and settings. T05 carries AGENT_MAY_NOT rows (access list, fails checklist 5): move them to G1b. T06 `/me/authorizations` is a confidentiality read: a ticket only if thin over `list_word_grants` with a provided five-reader test, else into G4. T01-T04, T07-T11 pass; no supervisor-built piece found.
F9 MD waves: no wave over 2 heavy slots (ok), but pieces are serial G1, G2, G3, G4 each behind an owner gate. Fix: `grant_facts` type in G1a lets G3 hooks start beside G2; G4 starts after G2 merges; G3 merges after G2.
F10 MD cost: about 5 pieces (6 after F8), 19 tickets, 8-9 rounds, 10 owner gates. Top three: (1) G2 resolver with coarse gates, pg gate, sentinels: keep, tighten spec; (2) G4 reads, walks, parties: drop parties (F4), one walk test file; (3) web/TUI/seed/tour T12-T16, T19 (6 tickets, about 3 rounds): exit demo clauses need only CLI and API, so defer T13 form, T14 TUI, T16 seed, T19 tour; merge docs T10 and T18; cuts about 6 tickets.
F11 MD gates: ten serial owner gates. Fix: bundle A-GRT-ADR with A-GRT-1, and A-GRT-3, 4, 5 into one resolver gate. Security review B has no commit range: set `<A-close>..<B head>` scoped to SG5, SG7, SG9; SG5 and SG6 list T06 and T05 (in A): assign each row to exactly one review.
F12 LO confidentiality: `reason` is admin free text shown to the grantee, who may not read a record an admin names in it. Fix: CLI and web hint "do not name records"; reason excluded from every other surface (already planned); walk row for a grantee without clearance.
F13 LO path B guard: AccountKind includes `sim`, and require_command_access also gets agent and service holders. Fix: path B tests `holder.kind == "person"` positively (fail closed), agents only via check_filing; matrix rows for sim, agent run, service, act_as_person.
F14 LO owner defaults: safe to proceed on G2, G4 to G10 (additive, off the role path). Not G1 until F4, not G3 until F2 is settled. Open point 1: verify the inspection record has an area field before the G3 spec; open point 3 is moot once parties are dropped.
73 sound: path A first with grant asked only on "no"; closed table with fail-closed start-up; hook returns facts only, hidden = missing; expiry on read, no write; one stream, no migration; at most 2 heavy slots; lite tickets hold no access-word code.
30
```

Answers (designer, 2026-12-20; every finding is fixed or waived, none is open):
- F1 fixed: G2 names both seams. Seam 1, `RoleAuthorizer._may_control` (`auth/provider.py`), gains one coarse lookup after `derived_holds` and `self._granted`: for a person, `has_active_grant(conn, account, fine word, now)` over any project (the authorizer does not know the project yet, as `granted_holds` does not); the endpoint's `require_command_access` path B then asks the scoped question. Seam 2, the accept check (`proposals._require_access` fed by `holds_access`): all three first-word commands (`CertifyScheduleSnapshot`, `VerifyInspection`, `ResumePermit`) are `act`-excluded from proposals and absent from `PROPOSABLE`, so no grantable command can reach it today; it gets no lookup (dead code), and G1a's start-up check refuses a grantable command that is proposable, so the seam stays closed until the deferred agent-filing gate adds its lookup. SG1's property test is widened over both seams; A-GRT-3 reads it. (Deviation from the ruling "one lookup each": seam 2 is named and closed by a check, not given a lookup, because nothing can reach it.)
- F2 fixed: agent filing is removed from the first increment and deferred behind its own ADR and owner gate (A-GRT-AGENT); the proposable-exclusion pins, `AGENT_MAY_NOT` and `check_filing` stay as they are; `agent: file`, clause 5's agent filing and the accept-by-person step are gone; a grant to an agent is refused at grant. Default G3 stays: an agent never certifies and does not file.
- F3 fixed: one mechanism, an explicit `now: datetime` keyword threaded from each entry point's injected clock (the `clock: Clock = utcnow` convention of `auth/accounts.py`; `AuthProvider` already holds `clock`; the unit reads `clock()` once and passes it to `require_command_access`, `grant_covers`, `has_active_grant`, `holds_fine` and `RoleAuthorizer`); `now=None` reads `utcnow()` once at the top of the call. Not a contextvar, because `tl_core.util.effective_time` is a contextvar that only stamps `effective_at` on simulated-scope events, and reusing it would let a client-set instant widen or narrow real access; a new contextvar would be hidden state read inside access code that worker threads inherit. The query selects rows by account, word, project and not revoked with no time predicate; Python parses the stored ISO-Z text (`parse_iso`) and tests `not_before <= now < expires_at`, so sqlite and Postgres agree. Boundary tests at -1 microsecond, 0 and +1 microsecond of both ends, both adapters. Fan-out is not touched (F4).
- F4 fixed: decoupled as ruled. Suspend stays open to every user (G1 default unchanged); the HALT parties stay as built; the parties rework, the clause 7 fan-out part, `resume_holders`, the old A-GRT-7 and the G4 parties work are removed; a DEFERRED row keeps the idea for a P2-FIELD follow-up if the owner asks.
- F5 fixed: restricted mode, G5, clause 9, SG10, the `restrictable` column and the settings `grants.restrict.*` are removed from plan, design and ADR; a DEFERRED row; ADR d9 keeps only "suspend stays open"; the table now admits only `controller` words.
- F6 fixed (default taken): the audit is labelled "possible uses" and says nothing about "by role"; no stamp is written. The owner question G11 asks whether the handler envelope should stamp `via: grant:<id>`; default No.
- F7 fixed: the "Baselines this plan touches" table lists each one (event catalog and generated pins, webhook dispatcher, changefeed hider, lake sync second copy, OpenAPI baseline and compat test, access pins); gate A-GRT-BASE; G4 owns the hide tests for the changefeed, webhook dispatch and lake; no ticket edits a baseline.
- F8 fixed: G1 is split into G1a (schema, loader, queries, `grant_facts` type, hiders) and G1b (commands, settings, `AGENT_MAY_NOT` rows); T05 keeps only the routes; T06 moves to B behind G4's queries and its walk test (the walk test file is G4's, so T06 is thin).
- F9 fixed: waves have at most 2 heavy slots; G3 starts beside G2 on the G1a hook type and merges after it; G4 starts after G2 and G3 merge.
- F10 fixed: T13, T14, T16 and T19 are deferred to a later increment; the docs tickets T10 and T18 are merged into T18; tickets 19 to 14, rounds about 7.
- F11 fixed: gates bundled to seven: A-GRT-1 carries ADR acceptance and schema, A-GRT-3 carries resolver and first words (the filing gate is deferred with the agent work), plus A-GRT-BASE; review A covers SG1 to SG4, SG6, SG7, SG8 over `<integration base>..<merge of T05>`, review B covers SG5 and SG9 over `<A-close>..<B head>`; each row is in one review.
- F12 fixed: CLI and web carry the hint "do not name records or people; the grantee reads this text"; G1b refuses a reason that contains a ULID-shaped token; the reason shows only on the grantee's own list and admin views; G4's walk file has a grantee with no clearance.
- F13 fixed: path B begins with a positive `holder.kind == "person"` test and refuses everything else (fail closed); the resolver matrix has rows for person, agent running a command, `sim`, service and `act_as_person`; agents get no path B at all (the filing path is deferred).
- F14 fixed: the inspection record has an `area` column (nullable, at most 64 characters, indexed) and `point` for the kind; the permit record has an `area` too (`channels/stopwork/plan.py` reads it), so G3 needs no schema; a null area fails closed. G2, G4 to G10 proceed; G1 and G3 defaults are the settled ones above.

## Blocked / Decision
None yet. Owner questions G1 to G3 and G11 above (G4 to G10 are additive defaults).
