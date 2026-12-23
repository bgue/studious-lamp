# P2-KIT-S3 — one handler for every declared command

kind: piece | labels: core, access | review: full | wave 1 | branch `p2/kit-s3-engine`

## Goal
`command_rows(KIT, MODELS, HOOKS)` returns handlers that do for scaffold's nine commands exactly what the hand-written ones do:
same events in the same order, same refusals with the same texts, same result. `module_spec` turns a `KitModule` into a
`ModuleSpec`; `actions_hook` offers the commands a viewer may run.

## Context
`tl_core/kit/{hooks,errors,engine,offers,module,common,fields}.py`, `tl_mod_scaffold/_kit.py`,
`tl_mod_scaffold/handlers/{scaffold,common}.py`, `rules.py`, `guards.py`, `module.py`, `errors.py` (the oracle),
`tl_core/services/records.py:180-285`, `tl_core/actions.py`, `tl_core/modules.py:275-440`,
`tl_core/auth/module_roles.py:377-460`, `tl_mod_quality/actions.py` (how an existing hook answers).

## Allowed paths
`packages/tl-core/src/tl_core/kit/{engine,offers,module}.py`, `packages/tl-modules/scaffold/src/tl_mod_scaffold/hooks.py`
(create: scaffold's real rules as `HOOKS = KitHooks(...)`, importing `rules.py`; not wired into `module.py`, that is S8),
`tests/kit/test_s3_*.py`, `docs/reports/P2-KIT/S3.md`.

## Rules
1. The order of the steps is the docstring of `hooks.py`. Load `record` inputs in the order of `inputs`, after the target.
2. A record is read with `require_visible` first. Hidden, absent, voided, another project, another type: `RecordNotFoundError`
   with `MSG_UNKNOWN`. A `record` input not in its `record_states`: **after the `check` hook**,
   `errors.rule` with `"<label> is <state>; it must be <a or b>"` (a readable record, so its state may be said). Scaffold's
   `check` refuses first with `MSG_REQUEST_STATE`. A record of another module that has not moved is in its workflow's initial
   state: take that from `tl_core.workflow.provider.get_workflows()`, as for the target; it is not in the IR.
3. Texts: scope `"<plural> belong to a project; the scope is '<scope>'"`; closed `"a <state lower> <noun> accepts no further
   change"`; state `"a <noun> that is <state> does not take <Command>; it needs <a or b>"`; stale `MSG_STALE`. `an` before a vowel.
4. A create calls `create_module_record`, then appends the module event with `record_id` in the same unit of work, then the
   links (`by_module`, `link_source="rule"`). An act appends the event and `more_events` in one append, then the transition
   (`handle_transition_workflow`, `by_module=True`), each at the stream's current version. Order in the result: `made`, then
   the record's events, the transition's, the links'.
5. The payload is `record_id`, the copied inputs, the computed values, and `feed_policy` when `EventIR.feed_policy` is not empty. `Step.values` must have exactly the `computed` names and `more_events` only event types the
   kit declares: otherwise `LookupError`, a programming error, never a user's refusal.
6. `Step.transition`: `DECLARED` uses the pair for the record's state (none: no move); a name replaces it; `None` means no move.
7. `actions_hook` reads word levels through `normalise_word` and the passed `holds`; `company` and unknown words are never
   offered. It runs no `check` hook and writes nothing.
8. `module_spec`: `generic_guards` refuse a record in a `closed` state with `UnsupportedRecordTypeError` and the closed text;
   `own_class` becomes a `ConfidentialSource` with `null_class="internal"`, and a `with_record` record whose `root`
   it is, a `ChildSource`. **Fail closed:** a `with_record` record with no `root` whose exact row (type, table, `id`, column) is not in
   `SUBJECT_LINKS` is a `ModuleLoadError`, because without the row everyone could read it; a command with `propose_tool` becomes a `ProposableCommand` whose access is its table
   word, and only when its `delegation` is `eligible` (else `ModuleLoadError`); `kit=kit`; `overrides` win.
9. `readable_types`: `holds_word` with word `read` at the scope, per module that owns the type.
10. A `create` of a record with no key pattern and no `Step.key` fails as `create_module_record` does; add no fallback.

## Tests
- `test_s3_same.py`: two worlds, one with its command table replaced by the kit's rows (subclass `World` in the test file).
  The same script on both; compare events (type, payload with ids mapped by order, actor, source), results, and rows. Cover
  every command and every branch: fail on Inspected moves to Modify; green from In Use does not move; hidden packages in the
  dismantle check.
- `test_s3_refusals.py`: for each command: every state it does not take, stale version, hidden target, missing target, wrong
  type, other project, company scope, closed; the exception class and text equal the old ones (pass scaffold's errors as
  `KitErrors`). Test the generic request-state text with a hand-written kit whose command has no `check`.
- `test_s3_offers.py`: each state by each level; a voided record; an agent (through `allowed_actions`);
  `readable_types` with and without the word, and for a core type.
- `test_s3_spec.py`: the spec equals the old `spec()` field by field except `projectors`, `commands`, `actions`, `kit`
  (`generic_guards` holds functions: compare its keys and what they refuse); a `with_record` without its row refuses to load; hook
  mismatches both ways; `propose_tool` on an excluded command.
- Mutants: drop the version check; swap visibility after state; offer without the word; skip closed; skip `computed` equality; skip the `SUBJECT_LINKS` check.

## Gate
`just check`; `just gate tests/kit packages/tl-modules/scaffold/tests`; `just gate-pg tests/kit`.
