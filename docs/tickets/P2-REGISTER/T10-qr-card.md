# T10 the scan card of a register item   kind: piece   review: full   base: p2/register

A printed QR code on a line, isometric, spool or weld opens a status card, as an IWP, a permit, an inspection and a traveler do now.
Contract: `tl_core/qr/types.py` (frozen) and its harness `tl_testkit/contract/scan_card_harness.py`. Nearest precedent: `tl_mod_route/scan_card.py`; also permits.

## Build
`tl_mod_techreg/scan_card.py`, `provider()` in the entry-point group `throughline.scan_cards` (name `techreg_item`), `record_type = "techreg.Item"`, `view_word = "techreg.view"`.
| Part | Value |
|---|---|
| title | the item type's label from its pack and the key; the type's code when the pack cannot be read |
| banner, tone | Active: `ACTIVE`, neutral. Superseded: `SUPERSEDED - do not use`, stop. Void: `VOID - do not use`, stop. Active and reconfiguration due: `CHANGED - check before work`, caution. An unknown state: `NOT VALID`, stop |
| lines, at most 8, in this order, an empty one left out | `Revision`; `Under` (parent key); `Superseded by` (key); `Credit` (quantity and unit); then the values of the item's own property set in the pack's order, label and value, a code shown by its label, a bool as Yes or No, a unit after a number |
| open_path | the web page of the item (the path the kit's own list links to; find it, do not invent one) |
- Everything is cut to the contract's limits; no value may raise. A voided record answers as the contract and the other cards do (say in the report which: a Void item must show the stop card if
  the platform still reads it, because someone at the pipe must learn it).
- **Hidden:** the item, its parent and its successor are read through the viewer's class filter. A hidden parent or successor leaves no line, and nothing says that something is left out; a
  Superseded item whose successor is hidden still shows the stop banner. A hidden item answers None, like a missing id.
- No new command, word, schema or route. At most 6 statements for a card; the largest under the 20,000-byte cap; hidden-SQL headroom stays 1,403.

## Tests
`packages/tl-modules/techreg/tests/test_scan_card.py`: the harness; one per state; each line and its absence; property values of a line and a weld; the pack missing; limits (long key, long value,
9 lines); hidden item, parent, successor for the readers of the confidentiality walk (same bytes as missing). A code created on an item with `CreateScanCode` (see the qr tests) resolves by API and
web to this card; and for a hidden item answers as an unknown code. Add `techreg.Item` to the lists of providers that tests hold (`tests/contract/test_scan_card_contract.py`, `tests/confidentiality/test_qr_rows.py` and others you find).
Gate: `just check`; `just pins`; `just gate` techreg tests, qr tests, the two test files above, `dev/tests`; `just gate-pg` techreg `test_scan_card.py`. Mutants: sentinel plus 5 (item filter, parent
filter, successor filter, stop banner, view word).
Allowed: `packages/tl-modules/techreg/**` (not `schema/`), the test files above, the docs table that lists cards if there is one, `uv.lock` only if the entry point forces it, the report.
Report: `docs/reports/P2-REGISTER/T10.md`, <= 50 lines.

## Round 2 (review of b7b708fba, 2026-12-24)
1. MD `rules.py:123-129`, `scan_card.py:155`: an item made with pack `@1.0.0` loses its type label and every property line once `@1.1.0` is adopted. For the card only: the item's exact version when it
   is adopted, else the version of the **same pack name** in force; a type that version no longer has is shown by its code, its property lines left out, and a line `Data` = `see the item page`.
   `AdoptedPackRules` stays exact. Test: adopt a second version, scan an old item; one where the new version dropped the type.
2. LO `scan_card.py:146`: the credit unit goes through the same unit labels as the values.
3. Agents: the register is closed to agents in this slice (D8), and the card gives more than `get_record` does (revision, parent, credit). The card answers an agent as an unknown code, whatever
   words it holds: same body and status by `/qr/resolve`, MCP and web. `None` for an agent viewer in the card, unless the resolver has a better single place that changes no other card. Tests: an
   agent with `techreg.view`; a person beside it still reads the card. The contract harness's viewer without an account is not an agent.
4. Say in the report, from one probe each, what `ReviseRegisterItem` and the import do with an item whose pack version is no longer the one adopted. No fix here.
Gate: `just check`; `just gate` techreg `test_scan_card.py`, qr tests, `tests/confidentiality/test_qr_rows.py`, `tests/contract/test_scan_card_contract.py`; `just gate-pg` techreg `test_scan_card.py`. Mutants:
sentinel, the fallback, the agent rule.
