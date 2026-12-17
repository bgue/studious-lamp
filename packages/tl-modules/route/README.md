# tl-mod-route

Purpose: travelers (ADR-0040, P2-RT1). One record type, `route.Traveler` (`P123-TRV-0001`): one subject carried through the
steps of a pinned route. This piece (S2) holds the schema, the projector and the module spec; the commands are S3's.

## Files
- Schema: `schema/modules/route/` (`module.yaml`, `traveler.yaml`, `events.yaml`); workflow
  `schema/fixtures/workflows/route-traveler.yaml`; numbering block `TRV` in `schema/fixtures/numbering/patterns.yaml`;
  the six `route.*` words in `schema/settings/access-words.yaml`.
- `tl_mod_route.module:spec` (entry point `throughline.modules`): `ROUTE_COMMANDS = ()` (S3 fills it), `projectors()`.
- `projectors/__init__.py`: `TravelerProjector` (handles `Traveler.Created` and `Step.*`).
- `names.py`: type, table, event, state and word constants.

## Tables (generated; never hand-write DDL, use `ddl_for`)
- `cur_route_traveler` (record row): subject, pinned route, inputs, steps, gate inspections, activity and location refs.
- `cur_route_traveler_step` (projection, not a record): one row per traveler, step key and attempt. The stored `state` never
  holds `ready`; the readiness function computes it on read (S3).

## Read views (S4)
`tl_mod_route.views`; every read takes keyword-only `viewer=` (default `confidentiality.LOWEST`), joins the class filter before
`LIMIT` and before counting, and asks a fixed number of statements (at most five a call, never one per row).
- `traveler_list(conn, scope, *, state=None, subject_key=None, limit=200, viewer=LOWEST) -> TravelerPage` (by key; limit 1..500;
  an unknown state is `ValueError`), `traveler_detail(conn, scope, key, *, viewer=LOWEST) -> TravelerDetail | None`,
  `next_ready_step(conn, scope, key, *, viewer=LOWEST) -> StepRow | None` (the first `ready` step in file order).
- `steps_of(conn, travelers, *, viewer=LOWEST)` is the step read the assign views share (three statements for any number of
  travelers). A step's name, instruction and unit come from the route the traveler pinned (its hash must still match); a traveler
  whose package is gone still reads, with the stored states and the step key for a name.
- A traveler is hidden with its scope item (`SUBJECT_LINKS` row `route.Traveler`): absent from lists, uncounted, `None` in a detail.
