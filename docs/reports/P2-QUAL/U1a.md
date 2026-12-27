# P2-QUAL U1a: the `quality.Issue` spine is built

Q3: yes. `kit.yaml` compiles beside the hand-written `spec()`; `test_module_hooks.py` asserts the kit mark only for declared names.

## Built
- `quality.Issue` (schema, table `cur_quality_issue`, `Issue.Raised`/`Issue.Edited`, keys `NCR CAR QSR DEF CAL`), `RaiseIssue`, `EditIssue`, projector, subject link.
- `RaiseIssue` stores the root of the chain as `subject_id` (`require_depth`, then a `named_subject` walk), makes the traveler on the adopted route `issue-<type>`, and names gate inspections on the root.
- Never a root or in the chain: `core.Constraint`, `forms.Submission` (the only type whose subject can change later, `_CHANGEABLE`), types with a second subject.
- Route module: internal `create_traveler(..., plan=)`; direct create or void of an issue traveler refused; step evidence must name the issue.
- Depth test (`tests/confidentiality/test_issue_depth.py`), restricted root: each link type and a constraint, at its own command, on issue, traveler and gate. What is allowed is listed in `ALLOWED` and is hidden from the lowest reader as a missing id is; every other pair is refused; a link type with no writer in the test fails it.

## Deviations
- No offline draft is declared, so `RaiseIssue` is refused offline on site and device (design 2 and 5.2 say draft; the record class is `draft_only`). A later piece declares the draft.
- Outside Allowed paths, each required by an inventory test: `tests/tools/proposable_exclusions.toml`; the tests `traveler_subjects`, `access_words`, `module_role_seams`, `insp_s2_rules`, `subject_declarations`, `old_links`, `hidden_sql_equal_old`, `subject_depth` (core and forms), `depth_lint`, `awp_schema`, `offline_classes`, `quality_schema`, `api_proposals`, `record_subject`; the webhook scenario (two rows, last, so no stream id moves). `tl-mod-quality` now depends on `tl-mod-route` (ruling 6; `uv.lock`).
- `from_issue_id`, `link_kind` and the impact fields are left to U2b. No generic command on an issue. `punch` cannot be raised until U3a. Severity is required for ncr, car, qsr, calibration.
- One redundant count assertion in `test_module_spec.py` now compares with `len(QUALITY_COMMANDS)` (`check-pins` refuses a new literal).

## Reasons for the inventory changes that are not routine
- `UNCLASSED` + `quality.Issue`: the rule guards a type that stops being a chain end. No old chain ended at an issue: at b5466d2c4 no schema or code declares the type, only `RaiseIssue` (new) appends `Issue.Raised`, and `cur_quality_issue` (new) is filled only from it. The type gains no confidential source and has no class of its own (ADR-0050 d4), so the classed set is unchanged.
- Depth lint: an issue's subject is its root, a record naming no subject, never a submission, constraint, traveler or issue; room 0. The `route.Traveler` row is not widened: an issue's traveler is long, and writers refuse it through `is_long_traveler` (the depth test).
- Forms count 22 to 23: the one new link. The walker and the hop bound (2) are unchanged.
- Offline capture: see Deviations; `test_offline_capture` passes unchanged.
- Agents: `RaiseIssue` and `EditIssue` are `excluded:reserved`; an agent gets 403 `agent_must_propose`, and no tool proposes them before U3c. The sum gains `+ 2`.
- Valid time: both events carry an optional `at` (tagged `at`; absent means the recorded time). No command sets it yet. No baseline row.

## Coordinator writes (not refreshed here)
`dev/permissions.snapshot.json`, under `"commands"`, in key order (the file indents each on its own lines; no other section differs):

    "EditIssue": {"delegation": "excluded:reserved", "module": "quality", "word": "quality.issue.edit"},
    "RaiseIssue": {"delegation": "excluded:reserved", "module": "quality", "word": "quality.issue.raise"},

Until then `test_the_permissions_snapshot_is_current` is red.
OpenAPI baseline (release step; `--compat` passes without it): paths `/commands/EditIssue`, `/commands/RaiseIssue`; schemas `EditIssueBody`, `RaiseIssueBody`.
Event-schema baseline (`just compat-update`; `--check` passes, "baseline stale"): `Issue.Raised`, `Issue.Edited`.

## Owner review PENDING (nothing here is approved)
Schema and record type `quality.Issue`; numbering pattern `quality.Issue` (`{project}-{kind}-{seq:4}`, `ISS`, gap free); words `quality.issue.raise`, `.edit` (`user`); the subject link; `Issue.Edited` in `POLICY_EVENT_TYPES`; `_LINKED_SUBJECTS = {quality.Issue}`; hidden-SQL headroom 13,538 of 20,000 bytes (unchanged by the link).

## Gates
- At 7298e42dd: `just check` exit 0. `just gate-pg` of the quality and route tests, `tests/confidentiality` and `tests/kit`: PASS, 2,940 passed, 4 skipped, 8 xfailed (1 h 40 min).
- Hosted run of 76ef24ea3: 23 reds; at this head all pass but the permission snapshot. Full `dev/tests` and `just pins` were not rerun after the fixes; the later hosted runs cover the broad suite.
- Mutants: sentinel killed; 5/5 killed (root walk one step early; `OWN_CLASS_TYPES` refusal removed; link row removed; gate named on the issue; `EditIssue` accepts `subject_id`). The `require_depth` call and the walk's own refusal overlap; both are kept.
