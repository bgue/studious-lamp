# SX1 fixes of the first register security review   kind: piece   review: full   base: p2/register
Labels: core, confidentiality. Review range up to 9801e05bb; S6b (import) is built beside this: of its files touch only `_checked_values` in `commands.py`.

| F | Fix | Test |
|---|---|---|
| F1 LO | `tl_core/confidentiality.py`: `techreg.Item` joins `SCANNED_STREAM_TYPES`: an event of an item that names a record the viewer may not read is not given (events, history, activity, stream, webhooks: all use this filter; check each) | `tests/confidentiality/test_techreg_rows.py` near 937: `named == set()`; the successor restricted after the replacement too |
| F2 MD | `handlers/classify.py`: raising to restricted is refused while an item written by the act is the `superseded_by` of an item that stays internal and that the actor can read, outside the act: `restrict the item it replaced first`. If the actor cannot read it, it is restricted already: no new answer. Follow the chain one step per act; bulk read, no query per item | replace, restrict the successor: refused; restrict the old one, then the successor: both and their children hidden for five readers; lowering unchanged |
| F3 MD | `services/agent_scope.py` `check_filing`: a generic command (no module declares it) on a record whose module closes all its commands to agents (`excluded:reserved`) is refused with the same `_refusal`; target ids found as `_carried_ids` finds them; a hidden and an absent record answer alike | an agent with a grant in another module files `update_psets` on an item: refused, no proposal row; the same on a scaffold and an RFI: as before |
| F5 LO | `tl_schema/lint.py`: T007 also for the set of `credit.source`; T008 a package with item types binds no property set to another record type | two rows in `REFUSED`; pack 1.0.0 and every shipped package stay clean, else stop |
| F6 LO | `tl_schema/plain_yaml.py`: a repeated mapping key is refused, fixed text without the key's value | nested and top level; a draft with one is refused; every shipped package loads |
| F7 LO | `commands.py` `_checked_values`: string values pass `clean_text` | create and revise with U+202E, ESC, newline: 422 |

Not here: F4 and agents reading items through the generic tools (owner, Q17 and Q18); the same text rule for the generic `SetPsetValues` (DEFERRED).
Is any stored package or event refused on rebuild by F5 to F7? They judge new input only: prove it with a rebuild of the demo project.
F1 cost: the scan now reads the payloads of item events: state the statement count of the history and events routes for a page of 100, before and after.

Gate: `just check`; `just gate` on techreg, tests/confidentiality/test_techreg_rows.py, the tl-core agent-scope and confidentiality tests, tl-schema, the MCP proposal
tests and tests/kit (separate run, both folders import as `tests`); `just gate-pg` on techreg and test_techreg_rows.py. Mutants: sentinel plus one per F1, F2, F3, F5, F6.

## Round 2 (review of b3e3c423c)
Decided: the rule of F3 also closes scaffold, assign, channel and route records to generic filings (fail closed); the scaffold test cell above is void.
1. **F3 MD, dispatch**: `propose_dispatch` on an open record with a line such as `/link A-1` names a closed record by key; it is filed, accepted, and the link is made.
   Judge the planned commands, not only the ids in the envelope: where `propose_dispatch` has its plan (`threads/dispatch.py`), every planned command passes the same test as
   `check_filing`, the thread's own record included, with the same `_refusal`. A key the agent may not read stays the "unknown" answer the planner gives today, byte for byte.
   Tests: threads on for the type; `/link <item>` from an RFI, and a line on the thread of an item: refused, no proposal row, no link; an open target: as before.
   Proof of the hole: `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/sx1-rev/`.
2. **F3 LO, accept**: `accept_proposal` runs the same closed-record test on the stored command (a dispatch: on its plan) before it runs, judged for the **agent** that filed it; refused through
   `accept_or_fail` as every other refusal, so the row ends `failed` with a fixed text that names nothing. A person's own direct command is unchanged. Test: a proposal stored with the filing check off.
3. DEFERRED, row of the generic `SetPsetValues`: add that an item given such a value cannot be superseded until a clean value is passed.
4. `docs/tickets/P2-REGISTER/STATE.md` OPEN: Q19, below.
