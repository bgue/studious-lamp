# P2-REQ1 C3: a link that a readiness check reads is not removed by a plain user   kind: piece   review: full + security   tier: builder

Base `p2/register-req1-c2` (C2), branch `p2/register-req1-c3`, worktree `/home/user/wt/register-req1-c3`.
Read: ADR-0010 (addenda), ADR-0024 with its amendments, `tl_core/services/links.py` (`_act`, `_require_owner_allows`, admin commands), `tl_core/modules.py` (`ModuleSpec`, `CORE_OWN_COMMANDS`,
`require_generic`), `tl_core/constraints/handlers.py` (the word checks at 187 and 199), and the `readiness.py` of documents, correspondence and scaffold.

## The hole (proved in the C2 review)
IWP pinned to rev A, rev B issued: `documents_current` blocks, the system raises hold CON-0001. A plain `user` runs `RetractLink` (or `FlagLink status=broken`) on the pin: the check says "no documents pinned" (n_a),
`svc:awp` clears the hold, the IWP goes Ready. No waive word. By reading the same holds for IWP->RFI `references` (active only) and IWP->scaffold `requires` (not retracted). The pin's link source is `manual`, so the rule-link protection skips it.
The proof script: `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/req1c2-review/probe.py`.

## Decisions
- D20 Taking such a link away needs the word that waives a check's hold, `core.constraint.waive`, whether or not a hold stands now (else one removes the link before the check runs). Owner gate A-REQ1-7, logged PENDING; a different word is one constant.
- D21 The rule is declared by the module whose check reads the link and enforced once in core. No awp or readiness contract changes.

## Build
1. `ModuleSpec.held_links: frozenset[HeldLink] = frozenset()`; `HeldLink(from_type, relation, to_type)` (frozen dataclass, `modules.py`). Declared: documents (`awp.IWP`, `references`, the document type), correspondence (`awp.IWP`, `references`, the technical item type), scaffold (`awp.IWP`, `requires`, the scaffold type). Use each module's own names; a type of another module as a string, as `watches` does.
2. `links.py`: `Link.Flagged` and `Link.Retracted` by a person's command on a link that matches a row: the word `core.constraint.waive` on the link's scope, through the function the constraint handlers use. After the hidden check and `require_generic`, before the state check. Text: "a readiness check reads this link: removing it needs the core.constraint.waive access word". `ForbiddenError`.
   `by_module`, `MarkPinsStale` and the two admin commands stay as they are.
3. Links of a type in `CORE_OWN_COMMANDS`: (a) a `rule` link that starts there is not flagged, retracted or re-pinned by a person (as for module types; re-pinning a module's own rule link: refuse too unless a test or caller needs it, then say so);
   (b) every link command that starts at a constraint asks `core.constraint.edit` on its scope (today an account whose project role is `viewer` may add a false `blocks` link from a hold to another IWP: proved).
4. `RepinLink` on a held link: show by test what it can reach that `PinIwpDocument` cannot (a code that is no issued revision, null). Refuse whatever goes further than that command; the same acts stay allowed.
5. Sweep: every readiness check (`grep` the readiness entry point) and `awp/handlers/signoff.py`: list in the report what rows each reads, and which a plain `user` can remove, void or change by a generic command or by a `user` word of another module so that a hold ends without its cause being solved. Fix only links; report the rest as F<n>.
6. A walk test: every readiness check whose SQL reads `cur_links` has a `held_links` row (parse the plugin's source or run it with a statement listener; a new check without a row fails).
7. ADR-0010 and ADR-0024: one amendment line each (2026-12-27, P2-REQ1-C3). `docs/runbooks/iwp-readiness.md`: one row (removing a pin, an RFI or a scaffold from a package).

## Tests (both databases)
`packages/tl-modules/awp/tests/readiness/test_held_links.py`: the reviewer's proof for each of the three relations, by a plain user: refused, link and hold unchanged, IWP not Ready; by a holder of the word: runs; before any evaluation: refused as well; an unrelated link (`references` to a document from a CWP, a `relates` link from the IWP): still removable by a user; the module's own path (new revision, scaffold ended) unchanged.
Core: step 3 (a) and (b), hidden before refusal, an agent refused. API and CLI: one refusal each, same text. Existing tests that retract such a link as a plain user: change the actor, never the assertion, and list them.

## Allowed paths
`tl_core/modules.py`, `tl_core/services/links.py`, `module.py` of documents, correspondence, scaffold; tests of core, awp, documents, correspondence, scaffold, api, cli, `tests/services`; the two ADR lines, the runbook row, `docs/reports/P2-REQ1/C3.md`.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, viewer pages of `tl-web`, `test_web_imports.py`, schema, access words, baselines, pin manifest, permission snapshot. A models readiness check that reads links: report it, change nothing.

## Gates
`just check` (under `flock /tmp/claude-0/tl-pyright.lock`); `just gate packages/tl-core/tests packages/tl-modules/awp/tests/readiness packages/tl-modules/documents/tests packages/tl-modules/correspondence/tests packages/tl-modules/scaffold/tests tests/services`;
`just gate-pg` on the new test files and `packages/tl-core/tests/constraints`; `just pins`. Mutants (sentinel plus 5): a row of each module dropped, the word check dropped, step 3 (b) dropped.
## Stop and report
A shipped flow where a plain user must remove such a link; a schema or access word change; a leak.

## Round 2: a split drops no hold (review F1, proved: a blocked IWP split in two gives two IWPs that go Ready)
`awp/handlers/scope.py` `handle_split_iwp` copies active pins only: stale pins, RFI and scaffold links and open constraints are lost. Rule D23, checked before anything is made:
1. An open constraint of the source that no check raised: `ScopeRuleError` for everybody, "clear or withdraw the open constraints of this package first" (count and keys as the reader sees them elsewhere).
2. An open constraint that a check raised: the word `core.constraint.waive` (`ForbiddenError`, text of the held link rule's kind). With the word: the split runs and the source's check constraints are closed through the module path with the reason "split into <keys>"; the docstring says what happens.
3. Every new package gets every held link of the source (`held_links()` rows for `awp.IWP`): a pin with its pin text and its state (a stale pin stays stale, so the check blocks again), RFI `references`, scaffold `requires` (a suggested one stays suggested). Use the declarations, never a list of modules in awp.
4. A held link to a record the actor may not read is carried too and named to nobody: not in the result, the message or a count. Today such a pin is dropped in silence. If the result or the feed would show it, stop and report.
5. The new packages are evaluated by the usual path; none is Ready before its own evaluation.
Tests (both databases): the reviewer's `test_split` for document, RFI, scaffold; a manual hold; a module hold; a check hold as user and as controller; a split with no hold still runs as a user; a hidden pinned document; `materials_reserved` or `permits_planned` blocked at the source (their rows stay with the source: rule 2 is the guard).
F2: the walk test maps each check to its expected (relation, target type) and compares with `held_links`, keyed by check, not by package; the reviewer's two cases (`needs_crew`, all rows `nonsense`) must fail.
F3: a link whose target row is missing matches on from type and relation (fail closed). F4: the report names the agent's proposal. The sweep table gets the split; `VoidDraft` also takes an RFI in internal review.
Allowed besides: `awp/handlers/scope.py`, `awp` tests, `tl_testkit/awp/s2_checks.py` when a check pins the old split, the runbook row for a split. Mutants: rule 1, rule 2, stale pins left out, hidden pin dropped.

## Round 3 (re-check: rounds 1 and 2 hold)
1. The split looks at the source itself: before anything is made it evaluates the source's checks read-only (nothing is written, no hold raised or cleared). When a check that does not pass (`blocked` or `pending`, and one that fails to answer) names a `resolve_via` record that is not the target of a carried link,
   the split needs `core.constraint.waive`, with the text of rule 2. No list of modules. A split of an early package (for example `labour_requested` with no requisition: it names no record) stays free. The clock is the one the usual evaluation uses.
2. The source's holds are closed under the split's correlation id, so the clear event leads to the person who split.
3. Tests, both databases: `permits_planned` (Requested and evaluated; Rejected and not evaluated) and `materials_reserved` at the source, as user (refused, nothing written) and as controller; an early split as user still runs; no check result or event is stored by a refused split; the statement count does not grow with the scope.
4. The sweep table: `RemoveIwpScope`, `CreateIwp`, `AddIwpScope` by hand gives a new package with nothing pinned: named acts, the old package keeps its hold; intended (D24). The line on an agent's proposal: the builder's reading was right.
