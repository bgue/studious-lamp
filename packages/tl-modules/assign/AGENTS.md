# AGENTS.md: tl-mod-assign

Rules of the root `AGENTS.md` apply. Local rules:

- Tables `cur_assign_assignment` and `cur_assign_assignment_line` are generated; never hand-write DDL (use `ddl_for`).
- The assignee is a reference of kind `person` (an account id), never free text. RT-1 has no crew, party, parent or
  reassignment column (ADR-0034: no compatibility shims before first deployment).
- Events are immutable. Every assignment act is online only in RT-1 (offline class `none`).
- Every move of the workflow is a module command (`by_module=True`); `Confirmed` and `Cancelled` are terminal.
- `assign.confirm` writes `Step.Confirmed` only when the actor also holds `route.step.confirm`; neither word implies the other.
