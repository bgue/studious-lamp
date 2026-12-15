# Field dispatch: one loop for small jobs and large ones

Addendum to the routings memo, for the owner, 2026-12-12. Worktree `p2-vp2`. "Built" means code or schema is in
the tree; "designed" means a document with no code found. No code and no ADR text here.

## The answer in one paragraph

Dispatch is the same act at every scale: give ready work to someone, for a time and a place, and get back a
promise, then a result. A Traveler says what must be done to a thing. It does not say who is coming on Thursday
morning. That needs its own record, which I call an **Assignment**. This changes my earlier memo in one way: the
Traveler is not enough by itself, and the Assignment, not the inspection record, becomes the general way an outside
party sees its part of the work. Throughline already has two half-built assignments (the requisition work order
and the weekly plan commitment); they should converge on this one instead of a third being added.

## 1. The small-job loop and the large-job loop

| Stage | Small job (Jobber style) | Large job, CM coordinating subs | Large job, self-perform |
|---|---|---|---|
| Ask | Customer request | Scope in a subcontract; a change; a punch item; a work package released | Work package released; a requisition from a foreman |
| Price | Quote, approved by the customer | Subcontract value or unit rates; change order | Budget hours on the cost code |
| Plan | Schedule a visit | Lookahead and weekly plan; sub commits to dates | Weekly plan, then the daily plan per crew |
| Assign | One person or crew | A subcontractor party, who then assigns its own people | A foreman and crew |
| Promise | "Confirmed for Thursday 8 to 10" | Sub accepts the window or counters | Foreman commits at the weekly meeting |
| Travel | "On my way" text to the customer | Gate and access notice; permit in place | Toolbox talk; permit in place |
| Do | Checklist and photos on site | Steps on the travelers, with holds | Same |
| Finish | Mark complete; customer signs | CM verifies; hand off to the next trade | Foreman reports; hand off to the next crew |
| Money | Invoice, then payment | Quantity earned goes to the sub's pay application | Hours and quantity earned against the cost code |

**Where it is the same thing.** The middle six rows are identical: a bundle of ready work, an assignee, a window, a
place, a promise, a result with evidence, a confirmation by someone other than the doer. Only three things vary
with scale:

1. **Who the assignee is.** A person, a crew, or another company.
2. **How the work was priced.** A quote, a contract, or a budget. All three reduce to "what completing this is
   worth, and to whom".
3. **How many assignments there are.** One visit, or four hundred a day. That is a volume and screen problem, not
   a different model.

A handoff between trades is not a separate idea either. It is one assignment finishing and making the next
party's steps ready, with a notice to them.

## 2. How dispatch sits with Route, Step and Traveler

**Yes: a dispatch is "assign ready steps to someone, for a window, at a place".** The record that holds it is the
Assignment.

### The Assignment, in plain words

- **What**: one or more steps, from one or more travelers. A crew's morning may be the rebar step on six pours. A
  small job's visit may be every step of one short route. Where no route exists, an assignment may carry a plain
  line of work, so a tiny job needs no setup.
- **Who**: a person, a crew, or a party (another company).
- **When**: a window with a start and an end, to the hour for a visit, to the day or shift for site work.
- **Where**: an address, or a work area and location on the project.
- **States**: offered, accepted (or countered or declined), on the way, on site, done, confirmed; also missed and
  cancelled. These are a record status, so the existing workflow engine is the right tool for them.
- **Result**: the step facts recorded on the travelers during the assignment, plus hours if wanted.

### Why the Traveler alone is not enough

1. One step can be assigned, missed, and assigned again to someone else. The traveler should show the step was
   done once. The three attempts are history of the dispatching, not of the piece.
2. An assignment cuts across travelers. A traveler cuts across assignments. Neither contains the other.
3. The promise matters as much as the result. "Promised and kept" is the reliability measure planners already use
   (percent plan complete). It needs a record of the promise.
4. It is the natural unit to show an outsider and to pay against.

### CM versus self-perform

| Question | Self-perform | CM with subcontractors |
|---|---|---|
| Who may be assigned | Own people and crews | A subcontractor party. The sub may split it into its own assignments to its own people |
| What the assignee sees | The assignment, its steps, the drawings and forms for them | Only its assignments and what they need. Other parties' work, names and money look as if they do not exist |
| Who accepts | The foreman | The sub's supervisor |
| Who records the work | The crew, by phone, QR or text | The sub's people, the same way |
| Who confirms | The superintendent or field engineer | The CM's representative; the owner's inspector at hold points |
| Who is credited | The cost code: earned quantity and hours | The sub: earned quantity against its contract line, feeding the pay application |

The rule that holds in both columns: **the doer never confirms their own work, and credit follows confirmation,
not completion.** A small job is the same rule with the customer as the confirmer.

Nested assignment (CM to sub, sub to its crew) should be the same record one level down, owned by the sub and
hidden from everyone else, the CM included, unless the sub shares it.

## 3. What exists today

| Piece | State, checked in the tree | Use for dispatch |
|---|---|---|
| "Dispatch" in ADR-0018 | Built (`tl_core/threads/dispatch.py`). It means running a command from a message in a record thread | **Not field dispatch.** The word is taken. It supplies the preview-then-confirm mechanism a text reply needs |
| Requisition work order | Built (`schema/modules/requisitions/work_order.yaml`). Opened when a requisition is approved; Open, Scheduled, In progress, Done, Closed; planned start and finish as dates; `assigned_to` as an actor or free text; start is blocked by an open constraint | The closest thing to an assignment. No time of day, no place, no acceptance, no outside party, and the assignee can be loose text |
| AWP work packages | Built. `assigned_party` on a package is free text | Says which company owns a package. Not a reference to a party record |
| Weekly plan and commitments | Built (`awp/week.yaml`): foremen commit packages for a week; percent plan complete on close | The promise, at week and package grain. No day, no crew, no step |
| Crew and people | A labour requisition asks for "a crew of one craft for a period". **No crew record, no roster, no calendar, no shift** found | Missing. An assignment needs something to point at |
| Party record | Built (`correspondence/party.yaml`). External accounts and guest links designed, not built | The subcontractor exists as a party; it cannot yet sign in to see its work |
| Constraints | Built | "Not ready to start" for an assignment, unchanged |
| QR | Built | Scan at the workface to open the assignment or the next step |
| Forms | Built; phone outbox designed, not built | The on-site checklist and photos |
| Field channel (text) | Designed, not built (ADRs 0035 to 0039 are in the tree as decisions) | "On my way", "done", "can't make it" as code replies; the customer or next-trade notice as an outbound line |
| Quote, invoice, payment | Not built and not designed. Cost codes and cost snapshots are built | The ends of the small-job loop do not exist |

## 4. Recommendation and thin slice

**Build the Assignment as one record for every scale, and stop at the edge of the money.** Throughline should own
the loop from "ready work" to "confirmed, evidenced, valued". It should hand a confirmed, priced line to whatever
does invoicing or pay applications, rather than become an accounting product in order to match Jobber on day one.

**Smallest slice**, added to the pour slice from the routings memo:

1. An Assignment that bundles ready steps for one person, with a date and shift and a work area.
2. Offer and accept on the web; a "my work today" list for the assignee; QR opens it at the workface.
3. Step facts recorded during it land on the travelers; the superintendent confirms; credit moves on confirmation.
4. A missed assignment is reassigned, and the reliability figure is counted from kept promises.

Out of the slice, in the order I would add them: assignment to a subcontractor party (needs external accounts);
text replies for accept, on my way and done (needs the channel); a crew and roster record; hour-level visit
windows and a customer notice for small jobs; nested assignment inside a sub.

### Decisions for the owner

1. **Where does the money stop?** Recommended: Throughline produces a confirmed, valued completion line and
   exports it. The alternative, owning quote, invoice and payment, is a new product area with tax and payment
   obligations, and nothing for it exists in the brief.
2. **Do the work order and the weekly commitment fold into the Assignment?** Recommended: yes. A work order
   becomes an assignment raised from a requisition; a weekly commitment becomes the week's view of assignments.
   Nothing is deployed, so this is a rename and a reshape, not a migration.

## 5. Where this changes the earlier memo, and where I disagree with the design

1. **The Traveler is not sufficient; add the Assignment.** The routings memo implied the traveler could carry a
   "current holder". It should carry location only. Who is doing what, when, belongs to assignments.
2. **Outside-party visibility goes through assignments, not only inspections.** I earlier proposed that another
   party sees its steps through a linked inspection record. Keep that for hold and witness points, but the general
   answer is: a party sees the assignments made to it. Same principle, wider use. It is still a confidentiality
   design that needs a human gate.
3. **Free-text assignees should go.** `assigned_to` on the work order and `assigned_party` on the work package
   accept loose text (built). Dispatch, notices, visibility and credit all need a real person, crew or party.
4. **There is no crew.** The design talks about foremen and crews throughout but has no record for one. A crew
   with members by date is a small addition and a prerequisite for self-perform dispatch at scale.
5. **The word "dispatch" is already used** for commands run from a thread. Use "assign" and "Assignment" for field
   work, or rename the thread feature before either ships.
6. **Roadmap row 4 has no assigning step.** The field loop as written covers forms, workflow, QR and text, but
   not who is sent. Without it, the text channel has nothing to say "on my way" about.

## Next steps, ranked

1. Owner decides the two points above.
2. Put the Assignment in the same design and ADR as Route, Step and Traveler, so the four are checked together.
3. Add the Assignment to the pour slice as described.
4. Design the crew record and the fold-in of work orders and weekly commitments.
5. Open assignments to subcontractor parties when external accounts are built, then add text replies.
