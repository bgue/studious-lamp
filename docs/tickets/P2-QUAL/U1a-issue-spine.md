# P2-QUAL U1a: the `quality.Issue` spine   kind: piece   review: full (SR1)   base: p2/qual (after U0b merged)
Branch `p2/qual-u1a-spine`, worktree `/home/user/wt/qual-u1a`. Implementer: `builder`. Never beside U0b, U2a (route files).
Contract: ADR-0050 decisions 1 to 6, ADR-0051 d5, d7, d10; design `quality-issue-engine.md`; README "Pieces", "Security rows" Q9.
Approver (owner, before merge): schema, record type, numbering, words, `SUBJECT_LINKS`, headroom.

## Step 1: confirm Q3 (kit or hand-written), by reading, then one probe; stop if it fails
Planner's reading: **yes, `quality` can carry a `kit.yaml` beside its hand-written code.** Facts:
- `tl_schema/kit/generate.py` `outputs` compiles every module directory that has `kit.yaml`; `compile.py` `run` compiles only the records, events and commands it lists (no rule that every module class is listed).
- `ModuleSpec.kit` is one field (`tl_core/modules.py`), settable by the hand-written `spec()`; add `KitProjector(KIT, hooks)` to `projectors()` (it handles only the kit's events, `tl_core/kit/projector.py:204-231`) and `command_rows(KIT, ...)` to `QUALITY_COMMANDS`.
- `routes/registers.py:318-328` `kit_commands` already picks only declared names from a mixed module.
- `quality.Issue` cannot be its own kit module: record types start with their module's name (`modules.py` `record_types` comment), so it would be `issue.Issue`, against ADR-0050.
What breaks, and is part of this piece: `tests/services/test_module_hooks.py:108-118` calls `kit.command(row.name)` for every row of a module with a kit and raises on a punch row: assert the kit mark only for names the kit declares.
Hand-written `spec()` does not run `module_spec`'s checks: call the same word and confidentiality checks, or test that `Issue` has its `SUBJECT_LINKS` row.
Probe: `just gen` with a `kit.yaml` holding only `Issue` and `Issue.Raised`; `just check`; `just gate tests/kit`. A conformance case for every kit module, or a compile refusal: stop and report.

## Step 2: measure the headroom before the schema
`uv run python dev/tools/hidden_sql_headroom.py`: 1,217 today. An Issue row is about 927 bytes; the spike's 1,105 includes 178 for a class of its own, which ADR-0050 d4 does not give an issue
(`docs/reports/P2-PROCESS-V3/HSQL-S2-spike.md` section 4). Expected spare about 290 (112 if a class source is added after all: do not add one). Print before and after.
`test_the_alias_saving_keeps_headroom` (1,500 margin) is already red and gets further from green: an owner point (Q31), not loosened here. No HSQL-S2 in this piece.
Over the 20,000 cap: stop.

## Build
1. Schema: class `Issue`, table `cur_quality_issue`, events `Issue.Raised`, `Issue.Edited`; numbering `NCR CAR QSR DEF CAL` (not `PUN`: U3a); words `quality.issue.raise`, `.edit` with the access-words counts.
2. `kit.yaml`: record `Issue`, hidden `with_record` on `subject_id`, **no `slug`** (no register surface before U1b and its walk), commands custom, `delegation: excluded:reserved` (the propose tool is U3c).
3. `RaiseIssue`: root resolution and its refusals (ADR-0050 d4); traveler on the adopted route `issue-<type>`, internal under the quality word (d10); gate inspections name the root (d5); evidence names the issue (d7).
   `EditIssue` never changes `subject_id`, `about_id`, `from_issue_id`, `issue_type`. Projector: `status`, `stage`, `closed_on` from the traveler's events.
4. `("quality.Issue", "cur_quality_issue", "id", "subject_id")` in `SUBJECT_LINKS` (`tl_core/confidentiality.py:173` area); the issue entry in `traveler_subjects`.
5. The Q9 depth test: every type that hangs on an issue is hidden with its root; three-hop chains are refused at their command.
The route YAMLs are tickets t2, t7: tests use a test route package of their own.

## Tests
Each refusal fails without its guard; hidden equals missing for `RaiseIssue` against a restricted record (same text as a missing id); replay gives the same rows; both adapters; RT-1 route hashes and fixtures unchanged.

## Allowed paths
`schema/modules/quality/**`, `packages/tl-modules/quality/**`, generated files, `schema/settings/access-words.yaml`, `schema/fixtures/numbering/patterns.yaml`, `tl_core/confidentiality.py` (the row), `tl_core/feed/cards.py` (`POLICY_EVENT_TYPES` if needed),
`packages/tl-modules/route/src/tl_mod_route/handlers/create.py` (the internal create only), `tests/services/test_module_hooks.py`, pins of README 7.1 that move (`ls` each, list each), `docs/reports/P2-QUAL/U1a.md`.
Permissions snapshot, baselines and the pin manifest: list the needed entry in the report, do not refresh. Not viewer paths, not `tl_mod_models`, not `test_web_imports.py`.
## Gates
`just check`; `just gate packages/tl-modules/quality/tests packages/tl-modules/route/tests tests/kit tests/services/test_module_hooks.py tests/confidentiality/test_rt1_walk.py packages/tl-core/tests/test_hidden_sql_size.py tests/confidentiality/test_hidden_sql_equal_old.py`; `just gate-pg packages/tl-modules/quality/tests`; `just pins`.
## Mutants (sentinel plus 5)
Root walk stops one step early; `OWN_CLASS_TYPES` refusal removed; `SUBJECT_LINKS` row removed; gate inspection named on the issue instead of the root; `EditIssue` accepts `subject_id`.
## Report
`docs/reports/P2-QUAL/U1a.md`, <= 60 lines: the Q3 answer first.

## Rulings after the first run (27c2be6db; they win over the lines above)
Steps 1 and 2 are done (`docs/reports/P2-QUAL/U1a.md`): Q3 is yes. The cap of 20,000 bytes is **not** raised and no test limit is loosened.
1. **Cap.** Only the register's reference lookup goes over. `_HIDDEN_CHUNK` in `tl_core/kit/reads.py` goes from 200 to 100 ids a statement; the
   statement count in `tests/kit/test_s6a_register.py` follows (six: five hidden sets and the references). Print the size of the largest lookup and of the
   largest list statement on both databases. Still over on either: stop. `dev/tools/hidden_sql_headroom.py` also measures this lookup, so its figure is the true one.
   After this row no further `SUBJECT_LINKS` row fits; say so in `DEFERRED.md` (the existing headroom row).
2. **`modules.py`.** Added: a traveler subject may have a `SUBJECT_LINKS` row only when its type is in a fixed set of types whose chain the engine follows whole:
   `quality.Issue` alone. Every other linked type stays refused, fail closed. `tl-core/tests/test_traveler_subjects.py` follows.
3. **Depth.** A traveler on an issue is two hops from the root and that is the most the engine follows. So whatever would hang a third hop on it (an assignment
   line, a form submission or file on the traveler, a gate inspection on the traveler, an `AddStep` cause) is refused at its command or names the issue or the root
   directly. List each type that can hang on a traveler, what happens, and the test that proves it: with a restricted root, the lowest reader gets the same as for a missing id at every one.
   If one cannot be closed inside the allowed paths, stop and report it.
4. **`acts.py`, `step.py`.** Both added. d10: a direct `VoidTraveler` (and a direct `CreateTraveler`) for an issue's traveler is refused with one text. d7: the evidence of a step of
   an issue's traveler names the issue as its subject.
5. The column is `issue_status`; the payload and the texts say "status". One line in ADR-0050 as an amendment.
6. `tl-mod-quality` may depend on `tl-mod-route` (no cycle: route depends on awp). The lock file changes with it; no other dependency.
7. `Issue.Raised` carries no `traveler_id`; the projector takes it from `Traveler.Created`; kit events and traveler events are one projector.
Probe patch to start from: `.gate/u1a-probe.patch` in this worktree (untracked), then `just gen`.
Size: if hand-written production lines pass 600, stop at a clean seam and report what is left.

## Rulings of 2026-12-27 (P2-HSQL, U2a and U2c are merged; they win over everything above)
Base `p2/register`, branch `p2/register-u1a`, worktree `/home/user/wt/register-u1a`.
1. **The cap is no longer a question.** The hidden statement reads `cur_core_subject`; a new link adds 0 bytes. Ruling 1 above and "After this row no further row fits" are void: print the headroom tool's
   line before and after, nothing else.
2. **The link** is `SubjectLink("quality.Issue", "cur_quality_issue", "id", "subject_id")`. The kit record with `with_record` declares it by itself (`ModuleSpec.subjects`); see that it is there once,
   not twice, in the hand-written `spec()`. No line goes into `tl_core/confidentiality.py`. The kit suite's rule `stored_subject` must hold for the issue.
3. **`modules.py`** (ruling 2 above): `resolve_traveler_subjects` accepts a linked type only when it is in a fixed set, `quality.Issue` alone. Fail closed for every other type, `ALSO_SUBJECT_LINKS` included.
4. **Root.** ADR-0050 d4, and also: a `core.Constraint` is refused as the record an issue is raised against and as a root (the statement follows a constraint only as the record under test). Use
   `tl_core.subject_chain` (`chain_depth`), not a second walk of links. The root names no subject at the time of the raise. Say what can give the root a subject later (`_CHANGEABLE` in `subject_chain.py`) and
   that it is refused as a root.
5. **What hangs on an issue or its traveler** (ruling 3 above): U2a and U2c refuse a third hop at every writer (`is_long_traveler`, `require_depth`). Prove it with real issues: a restricted root, an issue, its
   traveler; then every type in the table of `docs/reports/P2-QUAL/U1a.md`, each at its command, and a constraint on the issue and on the traveler. For the lowest reader each answer equals the answer for a
   missing id. A type that a table of link types lists and the test does not is a test failure, so a later module cannot forget it.
6. **Stored rows.** `Issue.Raised` and the traveler's events come in one unit: the stored subject of the issue, the traveler and the gate inspections is right inside the same transaction and after a
   full and an `--only` rebuild.
7. d3 (sign words) and d4 (ready blockers) are U2b's. No route package of the product is published here.
8. `packages/tl-modules/models/**` and the viewers are not touched. Test worlds write rows by commands; a hand-made row uses `tl_testkit.subjects.fill_subjects`.
9. Gates also: `tests/confidentiality` whole on SQLite, its issue and depth files and the kit suite on Postgres, `packages/tl-core/tests`, `dev/tests`. `just sqlite354` is the orchestrator's.
Probe patch of the first run: `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/u1a-probe.patch` (reads the old list; port by hand).
