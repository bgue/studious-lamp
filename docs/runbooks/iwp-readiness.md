# Runbook — build an IWP, read and clear its constraints, read readiness, sign off, issue and hold

Purpose: take an interim work package (IWP) from a draft to an issued package to a foreman: its scope and pins, the constraints that hold it, the readiness checks, the two sign-offs, the issue, and a hold when the work must stop. Brief: field work packaging (`docs/brief-v0.4.md`, §8 and §9 for the packaging context). Constraints: ADR-0024 (`docs/adr/0024-constraints-on-any-record.md`). Module interface and rules: `packages/tl-modules/awp/README.md`, `packages/tl-modules/awp/AGENTS.md`.

Examples use project `P123`. Replace the IWP number, keys and actors with yours. Never paste a database URL into a ticket; give `--db` or set `TL_DB`.

## When to use
- Trigger: a foreman needs a package for next week's work and the scope is not yet packaged.
- Trigger: `tl awp readiness ls` shows an IWP that is not Ready, and someone asks why.
- Trigger: an IWP must be signed off, issued, or stopped on site.

## Before you start
- Access needed, per command (words are in `schema/settings/access-words.yaml`):
  | Work | Word | Who holds it |
  |---|---|---|
  | create, scope, pin, split, move (start-development, constraint-check, return-to-development) | `awp.iwp.edit` | user |
  | cancel | `awp.void` | the project's void holders |
  | sign off | `awp.iwp.signoff` | controller |
  | issue | `awp.iwp.issue` | controller |
  | hold, release the hold | `awp.iwp.hold` | controller |
  | raise, assign, clear, withdraw a constraint | `core.constraint.edit` | user |
  | withdraw a constraint that a check raised | also `core.constraint.waive` | controller |
  | remove or flag a document pin, an RFI link or a required scaffold of a package | `core.constraint.waive` | controller |
  | split a package with a hold a check raised (open constraints no check raised: clear or withdraw them first) | `awp.iwp.edit` and `core.constraint.waive` | controller |
  | read constraints (`constraint ls`, `show`, `groups`) | `core.constraint.view` | read |
- The sign-off roles are the project setting `awp.release.signoff_roles`. Two distinct people with one of those roles must sign off. Ask the project administrator which roles it holds before the sign-off day.
- The `--actor` flag names the person recorded on the events. On a dev ledger file any `user:X` may be given; on a Postgres ledger or a signed-in session the actor is the signed-in account (`docs/runbooks/accounts-and-access.md`). The examples below use `user:` names for a dev ledger.
- The readiness job runs in the worker. Run `uv run tl awp worker --once` after a change, or keep `uv run tl awp worker` running.
- Safe to run during business hours: yes for every step below.
- `tl awp iwp ls`, `show`, `scope`, `hash`, `readiness ls` and `readiness show` check no access word in the CLI; the module's class filter decides what is shown. A hidden record is absent, not marked hidden.

## Steps

### 1. Build the IWP
1. Create the IWP. It prints `created IWP <number>`.
   ```
   uv run tl awp iwp create --project P123 --discipline PIP --title "Level 2 pipe supports" --cwp P123-CWP-PIP-0001 --planned-start 2026-11-16 --planned-finish 2026-11-20 --foreman user:foreman-a --hours 40 --actor user:planner-a
   ```
   Expected: `created IWP P123-IWP-PIP-0001` (the number format is project, `IWP`, discipline, sequence).
2. Create each scope item. It prints `created scope item <key>`; keep the key.
   ```
   uv run tl awp iwp item-create --project P123 --commodity PIPE-6IN --description "6 in pipe spool" --qty 12 --uom M --hours 6 --cwp P123-CWP-PIP-0001
   ```
3. Add the scope items to the IWP, then pin the documents it needs. Pinning with no `--pin` pins the current revision.
   ```
   uv run tl awp iwp add-scope P123-IWP-PIP-0001 <scope-item-key> --project P123
   uv run tl awp iwp pin P123-IWP-PIP-0001 <document-key> --project P123
   uv run tl awp iwp scope P123-IWP-PIP-0001 --project P123
   ```
   Expected: `add-scope P123-IWP-PIP-0001  1 items  version <v>`; `pin P123-IWP-PIP-0001  version <v>`; the scope lists the item.
4. Start development, then send the package to the constraint check. The check is what readiness evaluates.
   ```
   uv run tl awp iwp move P123-IWP-PIP-0001 start-development --project P123
   uv run tl awp iwp move P123-IWP-PIP-0001 constraint-check --project P123 --reason "scope complete"
   ```
   Expected: `move P123-IWP-PIP-0001  version <n>` each time.

### 2. Read and clear constraints
1. List the open blocking constraints on the project, then the ones on this IWP.
   ```
   uv run tl constraint ls --project P123 --blocking
   uv run tl constraint ls --project P123 --subject P123-IWP-PIP-0001
   ```
   Expected: one line per constraint with its key, category, owner and state. The total is the count the viewer may see.
2. Show one constraint, then group the list if the owner or the age is the question.
   ```
   uv run tl constraint show <constraint-key> --project P123
   uv run tl constraint groups --project P123 --by owner
   ```
3. Raise a manual constraint when something is missing that no check sees. The phase `ready` blocks the Ready move; the category is from the closed list (`materials`, `labour`, `scaffold`, `equipment`, `permit`, `engineering`, `rfi`, `predecessor`, `other`).
   ```
   uv run tl constraint raise --project P123 --subject P123-IWP-PIP-0001 --phase ready --severity blocking --category permit --owner user:planner-a --description "permit to work not yet issued" --due 2026-11-13
   ```
   Expected: `raised <key>  version <v>`.
4. Assign an open constraint to its owner, then clear it when it is resolved. Clear needs a reason.
   ```
   uv run tl constraint assign <constraint-key> --project P123 --owner user:planner-a
   uv run tl constraint clear <constraint-key> --project P123 --reason "permit issued, reference PTW-0042" --cleared-at 2026-11-12
   ```
   Expected: `assign <key>  version <v>`; `clear <key>  version <v>`.
5. A constraint on a record you may not read is not listed. Do not ask for a wider viewer to see it; ask the owner of the record.

A new blocking constraint on an Issued IWP puts it On hold when `tl awp worker` runs.

What changes a hold:
- A constraint changes only through its own commands (raise, assign, clear, withdraw). Workflow moves and void by the generic commands are refused. Clearing (waiving) or withdrawing a hold that a check raised needs `core.constraint.waive`.
- A link that a readiness check reads (a pinned document, an RFI, a required scaffold) is removed or flagged only with `core.constraint.waive`, hold or no hold. A person re-pins it only to an issued revision, or to no pin.
- A split (`tl awp iwp split`) is refused while a constraint that no check raised is open. It needs `core.constraint.waive` while a check's hold is open, or when a check's unsolved cause would stay behind with the old package (or the check cannot answer). The new packages keep the pinned links.

### 3. Read readiness
1. Run the readiness job, then read the last evaluation.
   ```
   uv run tl awp worker --once
   uv run tl awp readiness show P123-IWP-PIP-0001 --project P123
   uv run tl awp readiness ls --project P123
   ```
   Expected from `show`: `readiness P123-IWP-PIP-0001`, `ready  yes` or `ready  no`, `checks  <passing>/<total>`, then one line per check.
2. Read the checks that are not passing. A `blocked` check names the record to resolve. An `unknown` check stops Ready unless `awp.release.allow_unknown_checks` is true.
3. The eleven checks. Real: `documents_current`, `rfis_answered`, `materials_reserved`, `constraints_cleared`, `permits_planned`, `inspections_planned`, `labour_requested`, `scaffold_tagged` and `requisitions_fulfilled`. Always `n_a` in this release: `predecessors_handed_over` and `model_slice_available`. A real check may also answer `n_a`. `n_a` counts as passing (D9).
   - `requisitions_fulfilled` is met only when every line of the IWP's material requisitions is issued in full (cancelled and rejected ones do not count). A requisition that is Done or Closed with a line short is `blocked`, because it takes no further fulfil. The way on: a person with `core.constraint.waive` clears the IWP's constraint with a reason (see "Waive a check's hold" below).
4. The IWP moves to `Ready` only when every check passes or is `blocked` with its hold waived. The job then writes `IWP.Ready`. A webhook subscribed to that event receives it (`docs/runbooks/webhook-operations.md`).

#### Waive a check's hold
A person with `core.constraint.waive` clears the hold a check raised, with a reason:
```
uv run tl constraint clear <constraint-key> --project P123 --reason "..."
```
- What it opens: at the next evaluation the check stays `blocked`, its detail ends in `waived`, and it no longer keeps the package from `Ready`, from either sign-off or from the issue. It works for a package that is not yet `Ready` and for one already issued. A split still treats the check as not passing, and the new packages raise their own holds.
- What it covers: the answer as it was waived, with every record behind it (also those past the 50 listed): for example their states, the quantity short per line, the pinned and current revisions, the planned window where the check compares it.
- What ends it: any change in those facts raises a new hold. The package is then not `Ready` again (an issued one goes On hold, as for any new hold), and a sign-off or issue is refused even before the job has run. A change in state counts, including ordinary progress of a record behind the answer.
- An improvement is a change too: stock reserved for one line of a waived shortage raises a new hold. A hold left open keeps the facts it was raised with: if they moved before the clear, the clear is of the older ones and the check asks again.
- Restricted drawings: the job reads every pin, but sign-off and issue read as the lowest viewer. A package with a restricted pinned drawing still stops at sign-off, waived or not, as before this release (open owner question, REQ1 Q6).
- Never waived: an `unknown` or `pending` check, `constraints_cleared` (clear the constraint itself), and a check that gives no fingerprint of its facts. A withdrawn hold is raised again: waive with clear, not withdraw.
- Holds waived before this release are asked once more.

Note: each worker poll reads one batch of 100 outbox events (`BATCH = 100` in `packages/tl-modules/awp/src/tl_mod_awp/readiness/follow.py`), and `tl awp worker` polls once before each job run (`packages/tl-cli/src/tl_cli/awp_run.py`, the `made.follower.poll()` call). After a large setup, run `uv run tl awp worker --once` several times before an IWP event is seen.

### 4. Sign off
1. Read the record hash. The sign-off carries it; a stale hash is refused.
   ```
   uv run tl awp iwp hash P123-IWP-PIP-0001 --project P123
   ```
   Expected: `record hash <sha256>`.
2. Each of two distinct controllers signs off with that hash. The IWP must be `Ready`. Before you sign, read `uv run tl awp readiness show <number> --project P123`: a check marked `waived` is one a person chose to let through. The terminal's release step names the waived checks in its panel, and `iwp hash` and `iwp sign-off` print `waived <check>, ...` after their line. The web has no page to sign or issue.
   ```
   uv run tl awp iwp sign-off P123-IWP-PIP-0001 --project P123 --hash <sha256> --actor user:controller-a
   uv run tl awp iwp sign-off P123-IWP-PIP-0001 --project P123 --hash <sha256> --actor user:controller-b
   ```
   Expected: `sign-off P123-IWP-PIP-0001  version <n>` each time.
3. If the scope or a pin changes after a sign-off, the hash changes. Read the hash again and have both signers sign again.
4. A sign-off counts only when it was given after the package last became `Ready` through readiness. When the package leaves `Ready` and comes back (a new hold, or a released hold), earlier sign-offs are no longer counted or shown, and the same people may sign again.

### 5. Issue
1. Issue to the foreman with the hash of the current record.
   ```
   uv run tl awp iwp issue P123-IWP-PIP-0001 --project P123 --hash <sha256> --foreman user:foreman-a --actor user:controller-a
   ```
   Expected: `issue P123-IWP-PIP-0001  version <n>`.
2. Read the result: `uv run tl awp iwp show P123-IWP-PIP-0001 --project P123` shows the state `Issued`, the foreman, and the two sign-offs.

### 6. Hold and release the hold
1. Put the IWP on hold, with a reason that a foreman can read.
   ```
   uv run tl awp iwp hold P123-IWP-PIP-0001 --project P123 --reason "crane unavailable" --actor user:controller-a
   ```
   Expected: `hold P123-IWP-PIP-0001  version <n>`. A hold is allowed from `Ready`, `Issued` or `In progress`.
2. Lift the hold when the reason is gone.
   ```
   uv run tl awp iwp release-hold P123-IWP-PIP-0001 --project P123 --reason "crane back" --actor user:controller-a
   ```
   Expected: `release-hold P123-IWP-PIP-0001  version <n>`.

### 7. Reports
```
uv run tl awp report iwp_status --project P123
uv run tl awp report iwp_readiness --project P123 --csv
uv run tl awp report constraints_by_owner --project P123
uv run tl awp report constraints_by_age --project P123
```
Expected: one line per row, fields two spaces apart; with `--csv` a header line, then one line per row.

## Verify
- `uv run tl awp iwp ls --project P123` lists the IWP with its state.
- `uv run tl awp readiness show P123-IWP-PIP-0001 --project P123` shows `ready yes` only after every check passes or is marked `waived`.
- After the second sign-off, `uv run tl awp iwp show P123-IWP-PIP-0001 --project P123` lists two signatures.

## Roll back
- A wrong scope item or pin: remove it with `uv run tl awp iwp remove-scope P123-IWP-PIP-0001 <key> --project P123`, or pin the right revision. Nothing is deleted; the earlier state stays in the history.
- A wrong constraint: withdraw it with `uv run tl constraint withdraw <constraint-key> --project P123 --reason "..."`. Do not edit it. One that a check raised needs `core.constraint.waive` as well.
- An IWP that should not go ahead: cancel it with `uv run tl awp iwp cancel P123-IWP-PIP-0001 --project P123 --reason "..."` (access `awp.void`). Cancel is allowed only from the live states (`IWP_LIVE_STATES` in `packages/tl-modules/awp/src/tl_mod_awp/actions.py`).
- Events are never edited. Corrections are new events (ADR-0024; `packages/tl-modules/awp/AGENTS.md`).

## Known limits
- D33: list-level counts (Ready and Constraints per IWP row) are a follow-up read. Use `readiness ls` and `constraint ls --subject` for them.
- WBS constraint opt-in is deferred (`docs/build-spec/DEFERRED.md`; D18 in `docs/tickets/P2-I2/STATE.md`). Do not expect a constraint on a WBS node.
- D37: agents hold no `core.constraint.*` word. An agent reads IWPs and readiness through MCP but raises no constraint.

## Related
- `packages/tl-modules/awp/README.md` (interface), `packages/tl-modules/awp/AGENTS.md` (rules), `docs/runbooks/awp.md` (WBS, CWAs and the rollup), `docs/runbooks/webhook-operations.md` (the `IWP.Ready` subscription), `docs/adr/0024-constraints-on-any-record.md`, `docs/reference/awp.md` (the command and read reference).
