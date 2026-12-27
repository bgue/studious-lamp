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

## Fix round of the security review (cdb0829fb; no leak and no stored-shape fault was found)
- F1: `due_on` took days no calendar has (2026-02-31, 0000-00-00); `RaiseIssue` and `EditIssue` now refuse them before a write.
- F2: tests added that fail without each guard: edit of a hidden issue answers as missing; party hidden, of another type, of another scope, voided; a person owner must be a person; a refused confirm does not pass the step; a void of the traveler voids the issue (the route guard is lifted in the test) and rebuilds the same. F4: the misnamed test is dropped. F5: two packages with the route have their own text.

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
- At 1d3d1ba48: `just check` exit 0 (it first failed on one type annotation in a new test; fixed). At cdb0829fb, one test annotation before the head: `just gate` of the quality tests and the depth test 318 passed; `just gate-pg` of the same 550 passed; `just gate dev/tests` and `just pins`: one red each, the permission snapshot (473 and 251 passed). Headroom 13,538.
- Mutants at this head: sentinel killed; 10/10 killed (edit reads under the system view; party hidden, type, scope, voided; person kind; refused confirm passes; void ignored; raise's day check removed; two-package refusal removed). First round: 5/5 killed. The `require_depth` call and the walk's own refusal overlap; both are kept.
- Earlier runs, for the record. SQLite, 14:01 at 76ef24ea3 (quality, route, module hooks, core, confidentiality, services): RED, 10 failed, 6,928 passed; the ten were inventory rows, fixed in a8444e3b9 (417 passed on the fixed files). SQLite, 15:39 (api, mcp, cli, web, tools, api tests): NO RESULT; I stopped it when the coordinator asked for no further broad local gates, and left it to the hosted run.
- Hosted run of 76ef24ea3: 23 reds, all fixed but the permission snapshot. The coordinator starts the hosted run of the new head; only the snapshot may be red.
- At 7298e42dd: `just gate-pg` of quality, route, `tests/confidentiality`, `tests/kit`: PASS, 2,940 passed.
