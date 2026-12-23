# AGENTS.md: tl-mod-route

Rules of the root `AGENTS.md` apply. Local rules:

- Tables `cur_route_traveler` and `cur_route_traveler_step` are generated; never hand-write DDL (use `ddl_for`).
- A step state is a projection row, never a status column of the traveler. The stored `state` is never `ready`: the projector
  never computes readiness and never reads an inspection.
- Events are immutable. A hold or witness point is not a traveler event; it is a linked `quality.Inspection`.
- Every move of the workflow is a module command (`by_module=True`); `Closed` and `Void` are terminal.
- `Step.Recorded` carries `recorded_by` stamped by the server from the session, never typed by a caller.
- `assign.confirm` writes `Step.Confirmed` only when the actor also holds `route.step.confirm`; neither word implies the other.
- `form_source.py` registers `route.Traveler` as a form source whose `binding` is always `None`; `my_rows` filters the viewer inside the one statement, before the cap (hidden = missing), and imports no forms, assign or permits code.
