# T12b demo clause 6 and the credit legs of 2, 4, 9   kind: piece   review: full   base: p2/register (after S7 and T12a)
Dispatch after S7a and S7b merge (Q23 and Q33 are answered). Branch `p2/register-t12b-demo`, worktree `/home/user/wt/register-t12b`.
Contract: design 1.4, section 4; `S7-credit-source.md`. World, people and rules: `T11-demo-1-5.md`.

## Files
`dev/demos/p2_register_demo_c.py`, its blocks in `dev/demos/P2-REGISTER.sh`.

## Legs
- 2: the driver makes the IWP's weld scope item and imports a weld file with a `scope_item` column (map field `scope_item`, `imports/mapping.py:38`; a driver-written file, the sample files are not changed): each weld has its `belongs_to` link.
- 6: `lhartmann` confirms fit-up and weld on 4 welds; the scope item's earned percent is `sum(inch-dia x confirmed weight) / sum(inch-dia)` over Active welds, asserted as a number worked out in the driver from the file;
  a recorded and unconfirmed weld moves nothing; the recorder cannot confirm; after a supersede one of old and new counts.
- 4: a traveler on that scope item is refused with `scope item takes credit another way`.
- 9: the IWP percent reads the same for `treyes` and `mokafor` with a restricted member (R16), and no key, name or count of a member appears.

## Allowed paths
`dev/demos/p2_register_demo_c.py`, `dev/demos/P2-REGISTER.sh`, `docs/reports/P2-REGISTER/T12b.md`.
## Gates
`just check`; `just demo P2-REGISTER`, all clauses, both backends, once, in the background.
## Report
`docs/reports/P2-REGISTER/T12b.md`, <= 50 lines.
