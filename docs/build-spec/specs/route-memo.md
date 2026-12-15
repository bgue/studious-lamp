# Routings in construction: one concept for the field office, the design office and the fab shop

Design concept memo for the owner, 2026-12-12. Sources are the worktree `p2-vp2`. "Built" means code or schema is
in the tree; "designed" means an ADR or spec with no code found. No code and no ADR text here.

## The answer in one paragraph

Yes. The routing is the right core concept, and it is missing from the design today. Throughline has three partial
copies of it (workflow steps, rules of credit, and the coming ITPs) and no single one. I recommend one concept,
called a **Route**: a versioned list of **Steps** that a thing must pass through, with a **Traveler** as the live
copy that follows one weld, one cable, one pour, one drawing or one submittal. One dial sets how strict a route is,
from a checklist to a shop work order. The record state machine that the design calls a "workflow" stays, but stays
small: it says what status a record is in, not what work was done to a thing. That last point is my main
disagreement with the roadmap, and it is stated plainly in section 5.

## 1. Is the routing the right core concept?

### What the manufacturing words become on a project

| Manufacturing | Construction equivalent | In Throughline today | Fit |
|---|---|---|---|
| Item master | The uniquely identified technical item: weld, spool, cable, termination, steel member, also a drawing or a submittal | Engineering tags and tag classes built; the technical data app (roadmap row 6) designed, not built | Good, with one change: nearly every item is a one-off, engineered to order |
| Bill of material | Material take-off per drawing or spool; the item list of a work package | `materials` MTO, items, PO lines built | Good. It is per drawing, not per product |
| Routing and operations | The steps a type of item goes through: fit-up, weld, visual, NDE, heat treatment, test | No single home. Fragments in three places (below) | The gap |
| Work center | A shop station in a fab facility; on site, a crew at a workface | AWP work areas and work packages built | Fits offsite. Breaks on site: the work center moves to the work |
| Work order and traveler | The live paper that follows the piece: weld traveler, pour card, cable pull card, test pack | Not built. `requisitions.WorkOrder` exists but means "an approved requisition", a different thing | Good fit. The name clashes |
| Lot and serial genealogy | Heat numbers, welder stamps, filler batch, cable drum, concrete ticket | Stock lots with heat number built; nothing ties a lot to the piece it went into | Good fit, and the route step is the natural place for the tie |
| In-process inspection hold | Hold, witness, review and surveillance points | `quality.Inspection` built with exactly those four point kinds; ITPs designed, not built (row 5) | Very good |
| Yield, scrap, rework | Weld repair rate, cut-outs, re-pulls, re-pours, drawing revision cycles | Not built | Fits, treated as added steps, never as erasure |
| MES | The field loop: forms, QR, text messages, phone | Forms engine and QR built; phone outbox and text channel designed, not built | The route is what the field loop is missing as its backbone |

### Where the manufacturing model breaks, and what to do about each

1. **Site conditions.** A shop controls its floor. A site has weather, access, other trades and permits. A step
   therefore needs "ready" as a separate fact from "next in order". Readiness is what constraints already do
   (ADR-0024, built): a blocked step is a traveler with an open constraint, not a broken route.
2. **Sequence is flexible.** A factory routing is a straight line. Site work is a partial order: three steps in any
   order, then one gate. The route must allow "any order" as the default and enforce order only where asked.
3. **Many parties.** In a factory one company does every operation. On a project the contractor welds, a third
   party does NDE, the client witnesses, the authority signs. Each step needs a responsible party and a signer, and
   each party should see only its own part.
4. **Owner-furnished material.** There is no clean back-flush from one stockroom. A material requirement must be
   met by pointing at a lot or a receipt from whatever source, including "supplied by others, not traced".
5. **Permits.** A hot-work permit is a condition on a step for one day, not part of the product recipe. Keep permits
   as their own records (built) and let a step say "needs a live permit of this kind".
6. **Rework.** Factories scrap or loop back. Construction repairs in place and must keep the record of the failed
   attempt. Rework is new steps added to the traveler (repair, re-inspect), tied to the reject that caused them.
7. **The design changes mid-flight.** A drawing revision lands while the spool is half made. The traveler must be
   re-checked against the new spec and gain or void steps, with a visible reason. Manufacturing has engineering
   change orders; construction has them weekly.
8. **Quantities are bulk as well as discrete.** A weld is one thing. Cable is metres, concrete is cubic metres.
   A step must be able to carry a quantity done so far, not only done or not done.

### Honest comparison with the alternatives

| Concept | What it is good at | Why it is not the core concept |
|---|---|---|
| Schedule fragnet or template | Time: durations, logic ties, impact analysis. Planners know it | It is a planning object at activity level. It carries no material, evidence or sign-off, and one activity covers hundreds of pieces. A route sits below it. A route can produce a fragnet; a fragnet cannot produce a traveler |
| Inspection and test plan (ITP) | Who inspects what, against which criterion, with which hold or witness point | It lists only the inspection rows. The production steps between them are implied. An ITP is the inspection view of a route, and should be generated from it, not kept as a second list |
| Hold and witness points | The gate itself | A gate with nothing on either side. It is one requirement on one step |
| Throughline workflow (built) | The status of one record: Planned, Scheduled, Done, Verified. Guards, versions, in-flight records finish on their version | One current state per record. It cannot say two steps are open at once, that a step ran three times, or which lot went in. Right for an RFI or a permit; wrong for a weld |
| Throughline form (built) | Capturing answers and photos once, as a typed event, by web, terminal or agent | By its own decision it owns no lifecycle (ADR-0031, decision 2). It is how a step collects evidence, not the step |
| Rules of credit (built, in AWP progress) | Earned percent from named steps per scope item | It is a routing in disguise with only the weights. No order, no evidence, no signer |

The owner's instinct is right. Fragnet is the planner's word for the time shadow of the thing. Workflow is the
office word for status. Routing is the word for the work itself.

## 2. The proposed concept: Route, Step, Traveler

### Names

- **Route**: the definition. "The carbon steel butt weld route, version 3."
- **Step**: one operation in a route. (Not "operation": it means a business function in too many client firms.)
- **Traveler**: the live instance that follows one thing or one piece of scope.

"Routing" by itself is avoided because the design already uses it for where correspondence and agent requests are
sent. "Work order" is avoided because the requisitions module owns it. A requisition work order may later carry a
traveler; they are not the same record.

### The definition (a Route)

- Belongs to a kind of thing: an item type (weld, cable, pile, drawing, submittal) or a kind of scope (a pour, a
  room fit-out, a test pack).
- Versioned and frozen once published, exactly as form templates and workflow definitions are today. Company
  default with project override.
- Holds a list of steps. Each step has:
  - a short name and a plain instruction;
  - **what must come before it**: nothing (any order), named steps, or "all earlier steps";
  - **when it applies**: a condition on the item's properties ("post-weld heat treatment only if wall over 19 mm");
  - **material**: what goes in and whether its lot must be recorded;
  - **labor**: trade or crew, and any qualification the person must hold on the day (welder qualified to the
    procedure);
  - **tools**: equipment that must be in calibration;
  - **documents**: the drawing revision or procedure that must be current;
  - **evidence**: a form to fill, photos, a reading, an attached report;
  - **inspection**: none, or a point of kind hold, witness, review or surveillance, and which party attends;
  - **who may sign**: a named permission and the party it belongs to;
  - **credit**: the share of the item's progress earned when the step is done, and whether it counts by quantity.

### The instance (a Traveler)

- A record with its own number and history, linked to exactly one subject: an item, or a piece of scope.
- **Configured to spec at creation.** The route's conditions are run against the subject's properties and
  drawings. The result is a concrete step list for this piece: this weld gets heat treatment and 100 percent
  radiography, the next one gets neither. The route version and the property values used are recorded, so anyone
  can later see why this traveler has the steps it has. This is the "instance of something configured to spec"
  the owner describes, and it is the same mechanism completions will need to generate test records (row 8).
- Each step on a traveler is in one plain state: not ready, ready, done, on hold, waived, or void.
- A traveler can gain steps after creation (rework, a design change) and never loses the record of old ones.
- A traveler has a location and a current holder, because on site the work center is wherever the piece is.

### The flexibility dial

One setting per route, with a per-step override. Three positions:

| Position | Order | Evidence | Who and with what | Skipping a step | Typical use |
|---|---|---|---|---|---|
| **Guide** | Any order | Optional; a tick is enough | Anyone on the team | Allowed with a one-line reason | Field office and design office checklists: submittal review, drawing check, mobilisation, a daily start-up |
| **Controlled** | Free between gates; gates are hard stops | Required on the steps that say so | Named permission on sign-off steps; holds released only by the named party | Needs a waiver by a named role | Site production work under an ITP: pours, field welds, cable pulls, pressure tests |
| **Strict** | Every stated predecessor enforced | Required on every step, with lot and operator | Operator identified at a station or by scan; time on and off recorded | Not allowed; a deviation is its own approved record | Offsite fabrication: spool shop, steel shop, module yard, precast |

The dial changes how much is demanded, not what the thing is. A guide traveler and a strict traveler are the same
record type with the same events. A shop can start a project on Controlled and move to Strict in the next route
version without converting anything, because in-flight travelers finish on the version they started on.

## 3. How it sits on the ledger

**Travelers are records; step outcomes are events.** A traveler has its own event stream. "Step done", "step
reopened", "step waived", "step added", "hold placed", "hold released" are each an immutable event carrying who,
when it happened in the world, when it was entered, and what evidence backs it. The current step states are a
projection that can be rebuilt. This is the existing ledger pattern; nothing new in kind.

**Completion is an attested fact, not a status change.** "I welded W-114 at 09:40 with this filler batch" is a
statement by a named person. Two such statements about the same step do not conflict: the first counts, the second
is corroboration, and if they disagree both are kept and flagged. This is what makes travelers mergeable where a
status field is not.

**Late entry.** The world-time field on events is already tagged in the schema (built, in the quality events).
A step done on Tuesday and entered on Thursday is recorded as both. The existing rule (ADR-0031, decision 10)
carries over unchanged: a fact is accepted late with its own time; an act is refused if its target has moved.
Completing a step is a fact. Releasing a hold, waiving a step and signing off are acts.

**Offline phone.** Step facts are the ideal offline payload: small, self-contained, tightening. They queue on the
phone and deliver once. Acts wait for a connection. Note the state: the offline classes are built but unwired, and
the phone outbox is designed, not built (the roadmap lists it under "exists"; I found no code for it).

**Rework.** A failed inspection adds steps to the traveler (repair, re-inspect), each linked to the reject and to
any NCR. The failed step stays in history as failed. Repair rate and first-pass yield then fall out as counts,
with no extra bookkeeping.

**Genealogy.** A step that consumes material records the lot. Lots already carry heat numbers (built). The chain
"this weld, this filler batch, this welder, this procedure, this radiograph" becomes a walk along links, which is
what the turnover dossier needs.

**Agents do the paperwork.** An agent creates the traveler when the item appears, configures it from the spec,
attaches the right drawing revision, pre-fills what is known, notices a missing reading, chases the party who
holds the next step, and drafts step completions from a photo or a text as proposals. It does not release holds or
sign off: those commands are already on the list that only a person may run (built). Automatic acceptance of low
risk agent proposals follows the shadow-first delegation design (ADR-0029, accepted but not built).

**Text message for a one-line step.** The field channel design (designed, not built) fits without change. A fact
step is a code reply: the foreman sends "W-114 fit-up done", gets a one-line echo, answers YES. A hold release is
the stronger tier: a one-time link to a signed-in page. A QR label on the piece or the traveler opens the next
ready step (QR is built).

**Confidentiality: each party sees its own steps.** Today visibility is decided per record, not per part of a
record. Rather than invent per-step secrecy, I recommend that any step owned by another party is carried by a
linked record that party is granted: for inspections this is the existing inspection record with its hold or
witness kind. The traveler stays internal to the contractor. The third-party inspector sees their inspection, the
piece it concerns and "ready for you", and nothing about other parties' steps, names or cost. This reuses the
built rule that a hidden record looks exactly like a missing one.

**Schedule.** Throughline reads schedules from the planning tool and certifies snapshots; it does not own the
logic. So the route feeds the schedule in three ways, in this order of value:
1. Each traveler links to one schedule activity (activity references are built). Step credit rolls up to give an
   evidence-backed percent complete per activity, offered to the planner at each update.
2. A route with step durations can be exported as a fragnet for the planner to insert. Throughline proposes; the
   planner's tool remains the master.
3. Open holds and blocked steps on the critical path surface as constraints against the activity.

**Cost and quantities.** Step credit times quantity is earned value, by item, package, cost code and period.
This replaces the manual credit list in AWP progress with the same numbers derived from signed steps. In the
Strict position, time on and off per step gives actual hours against earned hours, which is shop productivity.

**Inspection and certification.** The ITP is the list of a route's inspection steps, generated, never typed
twice. Each sign-off step names a fine permission. Row 9 (selective certification grants) then has a concrete
job: grant "may sign visual inspection on piping welds" to named experts, with dates. Because the grant has a
validity period and the step has a world time, "was this welder qualified on the day" is a query, not an audit.
An expert may be an agent where the owner allows it, for example a dimensional check from a scan.

## 4. What to build first

**A thin slice in the Controlled position, on site, on things that already exist.** One route for one kind of
work package scope item, for example a concrete pour: formwork, rebar, embedded items (any order), then a client
hold point, then pour, then cure. Five or six steps. It uses only built parts plus the new traveler:

- the traveler record, its step events and its projection;
- route definitions as versioned files, the way workflow definitions are kept today;
- a form on a step for evidence (forms engine, built);
- the hold point as a linked inspection record (built);
- a QR label that opens the next ready step (built);
- step credit feeding the existing work package progress figure.

Out of the slice: the Strict position, material lot consumption, text messages, offline queueing, fragnet export
and agent drafting. Each is a later addition to the same record, not a redesign. The second slice should be the
piping pack of the technical data app with a weld route, because that is where Strict and genealogy prove
themselves and where an offsite spool shop becomes a customer.

### Decisions that need the owner

1. **Does the Route replace the "configurable workflow" in roadmap row 4, and do ITPs (row 5) and rules of credit
   become views of it?** My recommendation is yes to all three. The alternative is three step lists that must be
   kept in agreement by hand.
2. **How do other parties see their steps?** Recommended: through linked records they are granted (inspections
   first), with the traveler internal. The alternative, visibility per step inside one record, is a change to the
   confidentiality engine and needs its own human-gated design.
3. **The words.** Route, Step, Traveler, with "work order" left to requisitions and "routing" left to message
   routing. If the owner prefers "routing" and "work order" for the shop market, the two existing uses should be
   renamed before anything is built, since nothing is deployed yet.

## 5. Where I disagree with the existing design

1. **Roadmap row 4 asks the workflow engine to hold "the steps a form or a text message may take".** A state
   machine has one current state. Real work has parallel steps, repeated steps and rework. Growing the workflow
   engine to cover that would turn it into a second, worse routing. Keep the workflow as record status. Put steps
   in the route.
2. **Roadmap row 5 lists ITPs and checklists as their own templates.** Built that way, the ITP would be a third
   copy of the step list beside the route and the rules of credit. Generate it.
3. **Roadmap row 6 says a discipline pack defines "item types, psets, states and commands".** A pack should
   define item types, psets and routes. The states of a weld are the steps it has passed. A hand-written state
   list per discipline will not survive the second client's weld procedure.
4. **Rules of credit already carry step names with no order, evidence or signer (built).** They should become
   the credit column of the route, with the current manual credit kept as the fallback for scope with no route.
5. **The roadmap describes the phone store-and-forward outbox as existing.** The decision exists; the code does
   not. The traveler's field value depends on it, so its true state belongs in the plan.

No disagreement with the forms engine, constraints, the inspection record, the person-only command list or the
field channel design. The route uses each of them as it stands.

## 6. Next steps, ranked

1. **Owner decides the three points in section 4.** Everything else waits on decision 1 in particular, because it
   changes rows 4, 5 and 6 of the roadmap at once.
2. **Write one design and one ADR for Route, Step and Traveler**, with a planner-tier check, covering the data
   shape, the dial, the fact-versus-act rule per event, and the party-visibility approach. Fold the "workflow
   binding" half of the planned row 4 ADR into it.
3. **Build the thin slice**: the pour route on a work package scope item, Controlled position, web and QR, with
   the hold point as a linked inspection and credit feeding work package progress.
4. **Re-cut the technical data app design (row 6) around routes**, with the piping pack and a weld route as the
   second slice, adding lot genealogy and the Strict position for a fab shop.
5. **Then connect outward, in this order**: the phone outbox and text confirm for one-line steps; activity
   percent complete to the schedule update; ITP generation and the first selective sign-off grant (row 9);
   fragnet export last, when a planner asks for it.
