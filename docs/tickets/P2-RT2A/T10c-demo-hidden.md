# T10c demo clause 9: hidden equals missing for crews' work

kind: piece | tier: builder | review: full | Status: ready after T10a merges | Branch `p2/register-rt2a-t10c`
Size about 400 lines of driver, 40 of shell

## Why it is its own ticket
T10a asked to restrict a scope item. No command does that, by design: only `techreg.Item` has one (`SetItemClass`), and a traveler takes
the class of its subject (`cur_route_traveler_class`, `Item.ClassSet`). So clause 9 restricts an equipment tag whose traveler has an
assignment to a crew. No test-only class source (`p2_rt1_demo_c.py` has one; do not copy it).

## Goal
`CLAUSES=9 just demo P2-RT2A` passes on SQLite and Postgres, on a ledger of its own.

## Set-up (shell, only when clause 9 is wanted, after the ledger of clauses 1 to 8 is dropped)
1. A new ledger with `--sections core`, sign-ins and grants as `dev/demos/P2-REGISTER.sh` does for its clauses 1 to 4.
2. The P2-REGISTER drivers that lead to 20 weld travelers (its clauses 1, 2, 4), output not shown. Do not change those drivers.
3. The agent account and token as clause 8 makes them. `treyes` signs in (the reader); give `treyes` no controller role.

## Clause 9 (new driver `dev/demos/p2_rt2a_demo_e.py hidden`)
1. `mokafor` forms a crew and offers it one step each of two weld travelers under one isometric: one the secret, one that stays readable. The
   foreman accepts both; one is marked on the way. A second crew offer on the secret one stays Offered.
2. Surfaces, for `treyes` (web, REST, `tl`) and for the agent (MCP, REST): traveler list and detail; assignment list and detail; assignments by
   assignee and by day; `my-work` (of a crew member who may not read the tag); due list and preview (person); crew page and register row; the four
   MCP reads; the four propose tools; the web traveler, preview, due, assignment, offer and confirm pages; `tl traveler show`, `due`, `preview`,
   `tl assign ls`, `show-assignment`; every write command that names a traveler, step or assignment (`ReconfigureTraveler`,
   `SetTravelerLocation`, `RecordStep`, `ConfirmStep`, `VoidTraveler`, `OfferAssignment`, `AcceptAssignment`, `DeclineAssignment`, `CounterAssignment`,
   `AnswerCounter`, `MarkOnTheWay`, `MarkOnSite`, `MarkMissed`, `CancelAssignment`).
3. Control, before the restriction: each surface tells the secret key from a key never made. One that never does is listed in a table with its reason.
4. `mokafor` (or the admin P2-REGISTER uses) restricts the tag with `SetItemClass`.
5. After: each surface answers for the secret as for the never-made key, byte for byte once the key is replaced; each list count falls by exactly the
   hidden rows; no compared command wrote an event; the readable traveler and its assignment still answer as before.
6. A cleared person still reads the secret traveler and its assignments. `mokafor` disbands the crew: the answer, the page and the feed say
   nothing of a hidden assignment to a reader. (What the disband does with open work follows the product; report it.)

Reuse the comparing code of `p2_register_demo_b.py` (`Surface`, `compared`, `Doors`, `check_told`) by import. If a name there needs a small change to be
imported, stop and say which.

## Rules
Every act through the API, web, CLI or MCP as a user would; the ledger is only read. A leak, or an answer that differs between hidden and never-made, is
a product fault: finish the other surfaces, list every fault with its two answers, do not bend the clause, do not change product code.
Known and allowed: the two owner answers Q23 and Q33 (`docs/tickets/P2-REGISTER/`), and the hints of Q34. Nothing else.
Do not touch the model or drawing viewers.

## Allowed paths
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo_e.py` (create), report `docs/reports/P2-RT2A/T10c.md`, `packages/tl-modules/assign/README.md` (the demo line).

## Acceptance
`CLAUSES=9` alone on both databases; then all nine on both; `just check`; `just gate dev/tests`. One proof that the clause can fail: break one hidden read in
a scratch copy of the branch, show the clause name the surface, throw the copy away.
