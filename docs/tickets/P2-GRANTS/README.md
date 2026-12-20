# Increment plan — P2-GRANTS: selective authorization grants (roadmap row 9)

Status: planning (design v0.1 of 2026-12-20; plan check pending; no unit is dispatched before the owner answers G1 to G3
and accepts ADR-0045). Two increments, A then B. Contract: ADR-0045 (proposed); design
`docs/build-spec/module-designs/selective-grants.md`. Integration branch `p2/grants` (cut from trunk after P2-FIELD is
merged and P2-SCH2 is on it); unit branches `p2/grants-<id>`, worktrees `/home/user/wt/grants-<id>`. Process: `process-v3.md`
(demo first, one sitting per unit).

## Objective
A company authorizes one named person, or an agent, to hold one fine word on one project, narrowed by kind or area and
bounded in time, without the module role. On the P200 demo project an outside scheduler certifies only `update`
schedules for 30 days; an agent files a certification proposal that a person with the word accepts; a revoked or expired
grant refuses at the next call; the stop-work notice goes to the people who can lift the stop, not to the roster; every
grant list, audit and screen answers hidden as missing and speaks plain by default.

## Demo (`dev/demos/P2-GRANTS.sh`, `just demo P2-GRANTS`, both backends; the acceptance test of every unit)
1. Base: three published snapshots, person `ana` (user only), agent `sched-bot`. `ana` is refused `certify` (the one text).
2. Admin grants `schedule.certify` to `ana` on P200, kind `update`, 30 days, with a reason. `ana` certifies an `update`
   (the Certify action shows in her log); a `baseline` is refused with the same text as no word; her other controller-level
   schedule commands stay refused; a hidden snapshot gives the same refusal as a missing one.
3. Window and revoke: before `not_before`, after `expires_at` (injected clock) and after `RevokeWordGrant` each refuse at the
   next call; the grant stays listed with its derived status; no event is edited.
4. Audit and display: `tl grant uses` shows `ana`'s certification as a use of the grant; plain reads "Ana Silva may certify
   schedules ..."; `--technical` (admin) adds the ids and the word key; the plain walk finds none.
5. Agent: a grant to `sched-bot` covers nothing until a second admin confirms; then the agent files a certify proposal;
   an accept by a person without the word is refused, by `ana` it certifies as `ana`; the agent running the command, a grant
   to a `sim` account, a self-grant and a grant of `admin` or a non-table word are each refused.
6. Hidden equals missing: five readers walk list, show, uses, `/me/authorizations`, web and TUI rows; the restricted
   snapshot's use is absent and uncounted; no grant text names a record.
7. Text path: `HALT crane zone B` plans and notifies `issued_by` plus `permits.resume` holders (an area grant counts, a
   foreman does not); a grant revoked between the echo and `Y` refuses with the fixed line; no grantable word except the
   stop-work act runs by text.
8. Migration: before any grant, every existing role holder (a document controller certifies) behaves as on trunk and
   `tl grant ls` is empty; a property run shows no role answer changed by any grant.
9. Restricted mode (only if owner G1 is yes): with `grants.restrict.permits.suspend` on, a foreman without the word gets
   the one HALT refusal, a granted foreman suspends, the setting needed a second admin; off again, as on trunk.

## Prerequisites
| # | Prerequisite | Why |
|---|---|---|
| P1 | P2-SCH2 and P2-FIELD merged to trunk (certify command, `act_as_person`, HALT and its parties) | the first word and the text path exist only there |
| P2 | Owner answers G1 to G3 and accepts ADR-0045 | access, core interface, schema |
| P3 | `project_admin` (P2-UX2-PA1) on trunk | who grants on a project |
Safe to start before P2: the grantable table loader and its start-up checks (inside G1), fixtures (T01), the unit specs.

## Increment A — P2-GRANTS-A: spine, resolver, first words (3 pieces, 10 tickets)
Tier rule: `01-tiers.md` section 6; every piece touches access, schema or a core interface, so every piece is a builder
piece and an owner gate (approval matrix: `tl_core/auth/`, words, schema).
| Unit | Tier | What | Demo | Review | Gate (approver: owner) |
|---|---|---|---|---|---|
| G1 spine | p | Schema `core.WordGrant` stream, three events, `cur_word_grant`, hidden stream type; grantable-words table loader and the start-up checks (exists, table word, exclusion marks, hook present); `GrantWord`, `ConfirmWordGrant`, `RevokeWordGrant` with the section 4 rules (who, self, two-person, agent, `sim`, window, `grants.max_days`); queries `list_word_grants`; the settings | 2 (setup), 5 (refusals) | full | A-GRT-1 schema; A-GRT-2 access commands |
| G2 resolver | p | `fine_index`, `grant_covers`, `require_command_access` path B, `check_filing` path B, `holds_fine` in `scoped_holds`, `ModuleSpec.grant_facts` hook type, the AST tests (five entry points, no stray word comparison), the property test, the resolver matrix, five sentinels | 2, 3, 5, 8 | full | A-GRT-3 resolver; A-GRT-4 filing |
| G3 first words | p | Table rows and facts hooks for `schedule.certify` (kind), `quality.inspection.verify` (kind, area), `permits.resume` (kind, area); the actions of those three logs call `holds_fine`; `access-words` unchanged | 2 | full | A-GRT-5 words and hooks |
| T01 | t | fixtures: world with `ana`, `sched-bot`, three snapshots; a sample table for tests (`tests/fixtures/grants/`) | feeds all | lite | none |
| T02 | t | CLI `tl grant add`, `confirm`, `revoke` (plain output, reason required, never a password) | 2, 3, 5 | full | none |
| T03 | t | CLI `tl grant ls`, `show`, `words <account> <project>` | 2, 8 | full | none |
| T04 | t | `grant_text.py` plain and technical text from table labels; `find_technical` clean | 4 | full | none |
| T05 | t | API write routes (three commands) and `AGENT_MAY_NOT` rows | 2, 5 | full | none |
| T06 | t | API reads `GET /admin/word-grants`, `/admin/word-grants/{id}`, `/me/authorizations`, filtered; walk rows written | 4, 6 | full | none |
| T07 | t | `tl whoami` line "You are authorized to ..." | 4 | lite | none |
| T08 | t | demo driver clauses 1 to 5 | 1 to 5 | full | none |
| T09 | t | `dev/demos/P2-GRANTS.sh`, `just demo` wiring, both adapters | all | lite | none |
| T10 | t | `docs/reference/authorizations.md` (plain-language page, the table of words) | none | lite | none |
Order and slots (at most 2 heavy slots): W0 specs and T01; W1 G1; W2 G2 (needs G1), T02, T04; W3 G3, T03, T05; W4 T06, T07;
W5 T08, T09, T10. Merge order: T01, G1, G2, G3, T04, T02, T03, T05, T06, T07, T08, T09, T10. Critical path: P2 -> G1 -> G2 -> G3 -> T08.
Gate per unit: `just gate-changed` and the pins the diff moves (`access-words` count, `AGENT_MAY_NOT`, event catalog, module
hooks); `just gate-pg` for G1 and G2; whole-suite gate detached at the last merge. Increment A closes on demo clauses 1 to 5 and 8.

## Increment B — P2-GRANTS-B: audit, parties, surfaces, restricted mode (2 pieces, 9 tickets)
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| G4 reads and parties | p | `word_grant_uses` (events of the row's `events` list, viewer filter on the primary stream before count and LIMIT); the five-reader walks over list, show, uses, `/me`; `resume_holders` replaces `suspend_holders` in `channels/notify/fanout.py`; `HALT` echo keeps its lines; text-path tests (revoked between echo and `Y`, no certify by text) | 4, 6, 7 | full | A-GRT-6 reads and walks; A-GRT-7 parties (owner reads D13 change) |
| G5 restricted mode | p | `grants.restrict.<word>` setting, resolver rule for `restrictable` words, two-admin confirm of the setting, admin floor, HALT refusal path. **Built only if the owner answers G1 yes**; otherwise dropped and the demo clause 9 is removed | 9 | full | A-GRT-8 restricted mode |
| T11 | t | CLI `tl grant uses` (counts after the filter) | 4 | full | none |
| T12 | t | web People tab "Authorizations": list and a grantee's own list | 4, 6 | full | none |
| T13 | t | web grant form (plain labels from the table) and revoke | 2, 3 | full | none |
| T14 | t | TUI admin screen (`F10`) rows and detail; Certify action for the grantee | 2, 4 | full | none |
| T15 | t | plain walk entries for every new screen and page (`test_plain_walk`) | 4 | full | none |
| T16 | t | generator section and seed `dev/seed/demo_project/grants.py` (a few grants, one expired, one revoked, one pending) | 4, 6 | full | none |
| T17 | t | demo driver clauses 6 to 9 | 6 to 9 | full | none |
| T18 | t | module README and AGENTS rows, runbook `docs/runbooks/authorizations.md`, AGENTS.md table row | all | lite | none |
| T19 | t | tour shot, DEFERRED rows (single-record scope, agent L1, per-area supervisor record) | none | lite | none |
Order: W0 G4 spec; W1 G4, T11, T16; W2 G5 (if yes), T12, T14; W3 T13, T15; W4 T17, T18, T19. Merge order: G4, T11, T16, G5,
T12, T14, T13, T15, T17, T18, T19. Critical path: G4 -> T12 and T14 -> T17.
Counts: pieces 5 (3 + 2, G5 conditional), tickets 19 (10 + 9); about 8 to 9 supervisor rounds across both increments.

## Security rows (one review at the close of A over `<base>..<G3 merge>` on G1 to G3; one at the close of B, rows only)
| Row | What the reviewer proves | Units |
|---|---|---|
| SG1 | A grant adds exactly one fine word: no table word, role, `granted_holds`, `scoped_holds("controller")`, `RoleAuthorizer`, workflow guard or clearance changes; property test | G2, G3 |
| SG2 | Grantor rules: admin or project admin of that project; not self; second admin where required; never an agent or `sim`; unlisted, platform, `admin`, money, access, schema, setting words refused; start-up refuses a bad table row | G1 |
| SG3 | Window and revoke exact at the injected clock, same unit, both adapters; no event edited; expiry has no write | G1, G2 |
| SG4 | Facts hooks fail closed: missing, hidden, other-project and hook error are all "not covered"; the refusal text, status and shape equal the no-word case | G2, G3 |
| SG5 | Hidden equals missing in list, show, uses, `/me`, web, TUI, feed card; filter before count and LIMIT; no record id or text in a grant; `reason` shown only to grantee and admins; five readers | G4, T06, T12, T14 |
| SG6 | Agents: filing needs a confirmed covering grant; accept needs a person holding the word; no agent grants, confirms, runs or accepts; a stopped agent covers nothing; no MCP tool; `AGENT_MAY_NOT` rows | G1, G2, T05, T06 |
| SG7 | Text path: `act_as_person` reads the grant in its unit; the `allowed` set is unchanged; revoke between echo and `Y` refuses; a grantable word other than the stop-work act cannot run by text; fan-out reaches `issued_by` and `resume_holders` and alerts when one is feed-only | G4 |
| SG8 | Five entry points all pass through `require_command_access` (AST), no word comparison outside the resolver, every narrowed word has a hook | G2 |
| SG9 | Plain screens carry no word key, grant id, event id or table word (`find_technical`) | T04, T15 |
| SG10 | Restricted mode cannot be set without a second admin, always leaves the admin able to suspend, and refuses a non-`restrictable` word | G5 |

## Human gates (approver: the owner; each gets an APPROVALS line; the orchestrator never approves them itself)
A-GRT-ADR (ADR-0045 accepted); A-GRT-1 schema; A-GRT-2 grant commands; A-GRT-3 resolver path B; A-GRT-4 filing path B;
A-GRT-5 first words and hooks; A-GRT-6 reads and walks; A-GRT-7 notified-party change; A-GRT-8 restricted mode (if built);
A-GRT-SEC1, A-GRT-SEC2 the two security verdicts.

## Risks and escalation triggers
| Trigger | Action |
|---|---|
| A G2 sentinel survives, or the property test shows a role answer changed | stop; the piece goes back; no other unit merges |
| A facts hook cannot read the narrowing fact without a record read | stop; the owner decides drop that key or a column on the record (schema) |
| A command path calls `holds_word` directly and bypasses the resolver | gate-red; fix at the call site, never a second grant check |
| P2-FIELD changes `fanout.py` before G4 | the orchestrator orders the merge; G4 rebases, never both in one wave |
| The owner wants direct agent certification | new ADR amending ADR-0029 d7 and ADR-0027 d7; not in this plan |

## Owner questions (each with the written default used if no answer comes)
| # | Question | Gate | Default |
|---|---|---|---|
| G1 | Should `permits.suspend` be selective (P2-FIELD Q15)? | access, safety | No. Suspend stays open to every `user` (the stop-work rule). Who is told becomes `issued_by` plus `permits.resume` holders (G4). Restricted mode (G5) is not built unless you say yes |
| G2 | Who may grant, and who confirms? | access | An admin or the project admin of that project; never to oneself; a second admin confirms for an agent, an external account and the `confirm` words (`permits.resume`); with one admin, the owner account |
| G3 | May an agent certify by itself? | access, agents | No. A grant lets an agent file the proposal; a person who holds the word accepts. Direct agent certification waits for an ADR amending ADR-0029 d7 and shadow-mode evidence |
| G4 | Scope keys | schema | Project, area, kind (record subtype) and a time window; no single record, no company-wide grant |
| G5 | Maximum length of a grant | settings | 180 days for a person, 90 for an agent; a renewal is a new grant; `grants.max_days` sets it |
| G6 | First grantable words | words | `schedule.certify`, `quality.inspection.verify` (stands in for "sign an ITR" until M8), `permits.resume`; pressure-test and ITR words join as rows when their modules exist |
| G7 | External experts | access | Grants go to person accounts. An external-role account (designed in `external-parties.md`, not built) may hold a grant only with a second admin's confirm; no external account is created here |
| G8 | Does a grant give clearance? | confidentiality | No. A grantee who cannot read a restricted record cannot certify it; clearance stays a separate admin act (ADR-0016 d2) |
| G9 | Plain-text name and spelling | words | "Authorizations" (one `LABEL` constant; code name `word_grants`, CLI `tl grant`) |
| G10 | Tell the grantee by text or chat? | channel | No. One low-importance feed card to the project admins; nothing by text, chat or notice (ADR-0038: key, kind and link only) |

## Plan check
Pending: a planner-tier read of the design and this plan before any unit is dispatched (process-v3 rule 4).
Open points the check should test: (1) whether `ModuleSpec.grant_facts` is enough for `quality.inspection.verify`'s area
fact or needs a column; (2) the two-admin rule on a project with one admin; (3) the cost of `resume_holders` per HALT
(one query per project, bounded by the 50-permit cap); (4) that no walk touches `confidentiality.py` itself, so the deferral
reading of 2026-12-19 applies (written, not run; one sqlite run at G4).

## Blocked / Decision
None yet. Owner questions G1 to G10 above.
