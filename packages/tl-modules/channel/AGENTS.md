# AGENTS.md: tl-mod-channel

Rules of the root `AGENTS.md` apply. Local rules:

- Tables `cur_channel_binding` and the seven `ch_*` tables are generated; never hand-write DDL (use `ddl_for`).
- Never put an address, a message body, a record id or a record key in an event payload (README D4, Sec-12, Sec-14). The address
  is in `ch_address`; the record a notice is about is in `ch_notice`. `tests/test_events.py` scans every payload model and sample.
- The operational tables are never written by a projector and never cleared by a rebuild.
- A binding is hidden by no confidentiality row: do not add a `SUBJECT_LINKS` row, a `ConfidentialSource` or a scanned stream type
  for it. Reads go through this module's views, for an admin or the binding's own account only (`channel.view`, D15).
- Events are immutable. A new field of a payload is additive and optional.
- Module commands, handlers and routes belong to later pieces; S2a has none.
