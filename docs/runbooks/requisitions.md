# Runbook — requisitions: raise, approve, run a work order, refusals, numbering and agent proposals

Purpose: raise a requisition for labour, material, a general service or a scaffold, approve or reject it, and run the work
order that approval opens, at the terminal and in the TUI. Brief: §9 M9. Module: `docs/modules/requisitions/README.md`.
Verbs and fields are those of `tl req --help` and `tl wo --help` (P2-I4A T04d, T04e1).

## When to use
- Crew, material, a general service or a scaffold is needed for an IWP.
- A requisition needs a decision, or an approved requisition's work order must move on.
- Someone asks why a requisition or work order cannot be seen or changed.

## Before you start
- Sign in: `uv run tl login <name>` (the password is asked without echo, or read with `--password-stdin`; never put it on the command line).
- Ledger from `--db` or `TL_DB`; project from `--project P123` on every write and on `wo` reads.
- Words held by role (`schema/settings/module-roles.yaml`): `viewer` reads; `user` raises, edits, cancels, starts and completes; `superuser` also approves, rejects, schedules, assigns and closes. An active admin holds all. A missing word is refused (below). Grant: `uv run tl admin roles grant <name> --project P123 --module requisitions --role superuser --reason "..."`.
- Safe to run during business hours: yes. Each command is one unit of work.
- Confidentiality (ADR-0016): a requisition for a hidden IWP does not exist for you. Its key answers "no requisition" as a missing one does. Its history shows no id of a record you may not read.

## Steps

### Raise a requisition
Pick the kind. The output is `raised <key>  version <v>`. Version numbers are as printed; read them, do not compute them.
1. Labour: `uv run tl req raise-labor --project P123 --subject "Pipefitters" --craft Pipefitter --headcount 6 --start 2026-11-02 --end 2026-11-13 --for P123-IWP-PIP-0001`. Also `--classification`, `--shift`, `--requirements`, `--need-by`, `--priority low|normal|high|urgent`. Headcount is 1 to 500; dates are `YYYY-MM-DD`.
2. Material: `uv run tl req raise-material --project P123 --subject "Flanges" --line FLG-WN-6-150-A105:10:ea --for P123-IWP-PIP-0001`. `--line ITEMKEY:QTY:UOM` repeats, 1 to 200 times; `--from-location` names a location. An unknown item is `error: no item <key>` (exit 1); a malformed line is `error: --line <v>: expected ITEMKEY:QTY:UOM` (exit 1).
3. General: `uv run tl req raise-general --project P123 --subject "Rack 12 lift" --type crane_lift`. `--type` is a code of `GeneralRequisitionType`.
4. Scaffold: `uv run tl req raise-scaffold --project P123 --subject "Level 3 east" --purpose "Access to the east face" --days 14`.
- `--for` names the IWP or CWP served by its number; an unknown one is `error: no IWP <number>`. It is the requisition's confidentiality subject: it inherits that record's class.
- `--need-by` is optional on every kind. A requisition starts Requested.

### Change a requisition that is still Requested
`uv run tl req edit P123-REQ-LAB-0001 --project P123 --headcount 8 --expected-version 2`. Only the fields named are changed; no field at all is a usage error (exit 2). Each change is a `Requisition.Revised` event that holds `[old, new]` per field. Once approved, a requisition is changed by its work order only.

### Approve, reject or cancel
1. Approve (superuser): `uv run tl req approve P123-REQ-MAT-0001 --project P123 --expected-version 2`. Prints `approve <key>  version <v>`. It opens the work order in the same step; the key is named by `tl req show`.
2. Reject (superuser): `uv run tl req reject P123-REQ-LAB-0001 --project P123 --reason "No budget" --expected-version 2`. `--reason` is required (missing: exit 2).
3. Cancel (requester or superuser): `uv run tl req cancel P123-REQ-LAB-0002 --project P123 --reason "Not needed" --expected-version 2`. On an Approved requisition this also cancels its Open work order.
4. Read it back: `uv run tl req show P123-REQ-MAT-0001 --project P123` prints the state, the kind's fields, `serves <IWP>`, `work order <key>` (or `-`), `approved by`.

### Run the work order at the terminal
The work order (`P123-WO-0001`, shown by `tl req show`) moves Open, Scheduled, In progress, Done, Closed. Each step prints `<verb> <key>  version <v>`.
1. Schedule (superuser): `uv run tl wo schedule P123-WO-0001 --project P123 --start 2026-11-16 --finish 2026-11-20 --hours 40.0`. `--hours` is optional, one decimal place.
2. Assign (superuser): `uv run tl wo assign P123-WO-0001 --project P123 --to user:rob`. `--to` is `user:NAME` or free text.
3. Start (user): `uv run tl wo start P123-WO-0001 --project P123`. `--at` takes the time the work started (ISO). A blocking constraint on the work order, or on its material requisition, refuses the start.
4. Complete (user): `uv run tl wo complete P123-WO-0001 --project P123 --hours 40.0`. `--hours` is the actual hours (one decimal place; `40` alone is refused); `--at` takes the finish time (ISO).
5. Close (superuser): `uv run tl wo close P123-WO-0001 --project P123`. Only a Done work order closes. Closing moves the requisition to Closed.
- Read: `uv run tl wo ls --project P123 --state Closed` (filters `--state`, `--assigned`, `--limit`) and `uv run tl wo show P123-WO-0001 --project P123`.

### Fulfil a material requisition from stock
You need both `requisitions.fulfil` and `materials.move` (a `user` holds both). The requisition is Approved, Scheduled or In progress.
1. Fulfil every line: `uv run tl req fulfil P123-REQ-MAT-0001 --project P123`. For part of it, repeat `--line N` (all that is left of line N) or `--line N:QTY`. Also `--at` (ISO, not in the future) and `--expected-version`.
2. Stock is issued first in, first out; reservations for the requisition's own IWP go first and another IWP's are never taken. A requisition with a from-location draws from that location and the ones below it. A consumable line needs a cost code.
3. Read the output: `fulfil <key>  version <v>`, then `line <n>  issued <q>  fulfilled <q>  short <q> <uom>` for each line served, then `shortage <key>` when one is open. `tl req show` prints the lines, the picks and the shortage key.
4. A shortage is one blocking constraint of phase `start` on the requisition (in Approved or Scheduled), so the work order cannot start. Its target is a PO line that covers it, or `buy <code> <qty> <uom>`. A full fulfil clears it.
5. To start short, someone with `core.constraint.waive` (controller) waives it: `uv run tl constraint clear <key> --project P123 --reason "..."`. A later fulfil with the same lines still short does not raise it again.
- Once stock is issued the requisition cannot be cancelled: `a requisition with issued stock cannot be cancelled; complete it`.
- Fulfil before you complete the work order: a Done or Closed requisition takes no fulfil. For an IWP's readiness a material requisition is met only when every line is issued in full. One finished with a line short blocks the IWP (`docs/runbooks/iwp-readiness.md` step 3).

### Run the work order in the TUI
The TUI reads requisitions and work orders; it does not write them. Every write above is a terminal command.
1. Palette (`Ctrl+P`, the command palette): `requisitions` opens the requisition log; `work-orders` opens the work order backlog.
2. Requisition log: `k` changes the kind, `s` the state, `m` shows only mine; Enter opens one requisition, where `w` opens its work order, `F5` reloads and `Esc` closes.
3. Work order backlog: `s` the state, `m` mine; Enter opens one work order (text only), where `F5` reloads and `Esc` closes.

### What a refusal means
Every refusal is one `error:` line and exit 1 unless noted. The text is fixed.
| Text | Meaning | What to do |
|---|---|---|
| `error: forbidden: ...` | Your account does not hold the word for this command or read (a plain `user` cannot approve). | Ask an admin for the module role. Do not retry as someone else. |
| `error: no requisition <key>` / `error: no work order <key>` | No such record for you: unknown, of another project, or hidden from you. The same text for all three. | Check the key and `--project`. Do not ask for the hidden record. |
| `error: no IWP <number>` / `error: no item <key>` | `--for` or `--line` names nothing you can see. | Correct the number or key. |
| `error:` with a version message | `--expected-version` is not the current version (someone else moved it). | Run `show`, read the version, and repeat the command. |
| Usage error (exit 2) | A required option is missing, such as `--reason` or `--project`. | Add the option. |
| `error:` line from a move | The state does not allow the verb (for example `wo start` before `wo schedule`). | Run `show` to see the state, then the verb that follows it. |

### Numbering
One gap-free counter per kind: `P123-REQ-LAB-0001`, `-REQ-MAT-`, `-REQ-GEN-`, `-REQ-SCF-`; the work order has its own, `P123-WO-0001`. Keys are assigned when the command is written. Read keys with `tl req ls` (in key order, with a count line first) and `tl wo ls`. `tl req ls --kind labor|material|general|scaffold --state Requested --requester user:uma --for P123-IWP-PIP-0001` filter.

### What an agent may propose
An agent (MCP `propose_requisition`, with `project`, `kind`, `subject` and the kind's fields) creates a proposal, not a requisition. Nothing changes and no row appears until a person accepts it:
1. `uv run tl proposal ls --project P123` lists pending proposals.
2. `uv run tl proposal accept <id> --actor user:uma` runs `RaiseRequisition` as that person, who needs `requisitions.raise`.
An agent never approves, rejects, schedules, assigns, starts, completes, closes, edits or cancels. Those are listed in `tests/tools/proposable_exclusions.toml`. See `docs/runbooks/proposal-review-queue.md`.

## Not built yet
The labour forecast, `tl req report` and the web and TUI write actions (fulfil is a terminal or API command). See `docs/build-spec/DEFERRED.md`. Do not look for them in the verbs above.

