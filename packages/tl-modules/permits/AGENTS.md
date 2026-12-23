# AGENTS.md: tl-mod-permits

Rules of the root `AGENTS.md` apply. Local rules:

- The three tables are generated; never hand-write DDL (use `ddl_for`). Events are immutable.
- Lapsed is a derived word, never a workflow state: no clock writes a state change. Only the job writes `Permit.Lapsed`.
- What a permit kind demands is data in the `permits.kinds` section of a schema package, read through
  `kinds.kind_rule()` with the package and version the permit is pinned to; no kind code is tested in code.
- A permit, an isolation (when `point_record_id` is set) and a gas test are hidden through their subject record
  (`for_record_id`, `point_record_id`, the gas test's permit); a reader uses the class filter (`tl_core.confidentiality`).
- Agents never approve, issue, revalidate, resume or close.
- Tests live in `tests/`; projector tests append through the ledger, never write a projection.
- Holder-only acts belong to the account that requested the permit (`requested_by`); the `holder` text is display only.
- Every command row is `excluded:reserved` (row `meta`); `RequestPermit` keeps its agent row `propose_permit`.
- `guards.issue_guards` is the one place the issue blockers are read: Issue, Resume and Revalidate call it, nothing copies it.
- The clock is `handlers.common.now`; no handler reads the time elsewhere. Linked isolations are read from the permit's own
  `Permit.IsolationLinked` and `Permit.IsolationUnlinked` events.
- A sign-on (`SignOnPermit`, `Permit.SignedOn`, `signons_json`) is recorded and shown only: no guard, no rule and no other
  handler reads it (OQ3). The person is the actor of the command, never a field. A stage form is reached through its pin
  (`stage_pin.check_pin`); a pin that is not exactly the kind's form is one fixed refusal.
- A new kind, or a change to a kind, is package data. The kind flags are a closed list; a new flag value is code and a
  review.
- Forms does not import this module. Stage forms are offered through the optional methods of `form_source.py`;
  `tl_core/forms/types.py` is frozen and `fixed_args["_context"]` of a binding is never serialised or stored.
- `message_entry` and `my_rows` answer a hidden permit as a missing one, and filter before any cap.
