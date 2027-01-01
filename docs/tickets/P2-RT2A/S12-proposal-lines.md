# S12 — Every agent proposal shows the program's own line first (kind: piece, review: full)

Needs S11 (the helper in `tl_core/services/proposals.py`). Branch `p2/register-rt2a-s12`. Do not touch the model or drawing viewers: the tool in
`packages/tl-modules/models` keeps the old form until the owner's viewer work (DEFERRED row), and no baseline changes.

## Why
The closing review of P2-RT2A (F2, MD): an agent's `summary` replaces the program's line, and the stored command names records by id. So a
person can accept something else than what they read. S11 fixes the tools of route and assign; every other tool has the same form.

## Do
- Each `summary or <line>` below goes through the helper: the program's line whole, then the agent's text after the mark.
- Each program line names what the command will change, by what the agent sent or may read: the record's key, and the values that decide
  (a requisition its kind and subject, a link both records and the relation, a setting its key, level and new value, a transition its name).
  A line that leaves one out gets it. No key or name the agent could not read may appear; no record id where a key exists.
- Files: `tl_mcp/{awp,write,thread,punch,derivation,correspondence,completions,issue,insp,schedule,iwp,requisition,materials}_tools.py`,
  `tl_mod_forms/tools.py`, `tl_mod_permits/tools.py`. Search for further callers of `proposals.submit` and `proposals.propose` under `src`.
- One guard test over all propose tools: no source file under `packages/**/src` passes an agent's summary to `submit` or `propose` without the
  helper (the models file is the one named exception), so a new module cannot bring the fault back.
- The description of the `summary` parameter says that the program's line always comes first.

## Tests
One test for each tool family: a misleading text stands after the mark and the line names the right record. Existing tests that pin a custom
summary follow the new form; no other assertion changes.

## Gates
`just check` under the pyright lock; `just gate packages/tl-mcp/tests`; then tl-api proposal tests, forms, permits, `tests/confidentiality`; `dev/tests`;
demos that list proposals, both databases. Report `docs/reports/P2-RT2A/S12.md`, at most 60 lines.
