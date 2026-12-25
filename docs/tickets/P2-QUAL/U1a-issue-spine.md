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
