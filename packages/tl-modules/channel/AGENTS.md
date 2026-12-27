# AGENTS.md: tl-mod-channel

Rules of the root `AGENTS.md` apply. Local rules:

- Tables `cur_channel_binding` and the ten `ch_*` tables are generated; never hand-write DDL (use `ddl_for`).
- Never put an address, a message body, a record id or a record key in an event payload (README D4, Sec-12, Sec-14). The address
  is in `ch_address`; the record a notice is about is in `ch_notice`. `packages/tl-modules/channel/tests/test_events.py` scans every payload model and sample.
- The operational tables are never written by a projector and never cleared by a rebuild.
- A binding is hidden by no confidentiality row: do not declare a subject link (`ModuleSpec.subjects`), a `ConfidentialSource` or a scanned stream type
  for it. Reads go through this module's views, for an admin or the binding's own account only (`channel.view`, D15).
- Events are immutable. A new field of a payload is additive and optional.
- Never write a command that takes an account or an address of another person (D12). Every channel command is
  `delegation: excluded:reserved`, so no agent can run one; no delegation policy may name them.
- A command that sends (`RelayThreadMessage`) is the last write of its unit, because a rollback after the send repeats it.
- Commands run inbound only through `tl_core.channels.act.act_as_person`; never import a handler from outside this module.
- The refusal texts are fixed (`handlers/texts.py`) and never name the cause of a hidden or missing record.
- A new operational table needs `names.OPERATIONAL_TABLES` and its column list in `packages/tl-modules/channel/tests/test_tables.py`. Nothing
  operational outlives a plan in `ch_session`: it is pruned on every receive.
- Answers of a form live only in `ch_form_fill.answers_json`: never in an event, a log or a thread.
- Stop wins: while a stop-work waits only `receive.PASS_BY_STOP` passes. A new grammar kind is held until it is added there.
- A form is sent only by `YES <code>` or a press, through `act_as_person` with `MESSAGE_FILL_COMMANDS`; a bare `Y` confirms
  only a stop-work.
