# Runbook — crews, offers and the acts of an assignment

Purpose: form and change a crew, offer work to a person or a crew, and move the offer through accept, the site acts,
done and confirm. Brief: §14.

## When to use
- Trigger: a crew must do work its own people cannot sign, or an offer is refused, missed or needs another crew.

## Before you start
- Access: `assign.crew.manage` (controller) for crews; `assign.offer` (user) to offer, answer a counter and mark missed;
  `assign.accept` (user) for the acts; `assign.confirm` and `route.step.confirm` (both controller) to confirm.
- Safe during business hours: yes. `P200` below is the project ID; use yours.

## Form and change a crew (CLI; the web has the same forms)
1. Form it. The foreman must be one of the members; `--from-day` defaults to today.
   ```
   tl assign form --project P200 --name "Formwork A" --members "user:<a>, user:<b>" --foreman user:<a>
   ```
2. Change it by its key, for example `P200-CRW-0001`, with `--project P200`. Each change takes `--member user:<name>`:
   `tl assign add-member KEY` (`--from-day`), `end-member KEY` (`--to-day`, the last day in the crew),
   `set-foreman KEY` (`--from-day`), `disband KEY` (`--yes` skips the question). Read with `list` and `show KEY`.

Members and foreman are spans of days. Nothing changes a past day. A crew with no foreman today cannot take an offer.

## Offer work
1. Open `/web/p/<project>/travelers/<key>/offer` and post it.
2. Pick steps of that traveler, the window (first and last day), shift and place. Lines of plain work (text, quantity, unit) go through the API only.
3. The offer checks: the window does not end before it starts; step lines share one traveler; each step is ready or not
   ready, not a gate inspection, and on no other open assignment; the traveler is Open or In progress, not long or issue;
   a person is an active person account, or a crew is Active with a foreman today; everyone who may do the work can read
   the traveler.
4. Offer again: from a Declined, Missed or Cancelled assignment the page names it as replaced (`Replaces`).

## Accept, decline, counter, answer
- Accept (Offered to Accepted): the person offered, or the crew's foreman today.
- Decline (Offered or Countered to Declined): the same people; give a reason.
- Counter (Offered to Countered): the same people propose another window and shift. The offered window stands until answered.
- Answer a counter: the offerer or a controller, not a crew member of the work's days. Accept: Accepted on the proposed window.
  Reject: back to Offered on the offered window.

## On the way, on site, done and missed
- On the way (Accepted to On the way) and On site (Accepted or On the way to On site): the assignee, or a crew member today.
  The workflow holds On the way while a start constraint is open.
- Done (Accepted, On the way or On site to Done): the same people, once each step line has a fact recorded under this
  assignment by the crew. Record the steps on the traveler first.
- Missed (Accepted, On the way or On site to Missed): the offerer or a controller outside the crew of the work, only after
  the window's last day. Give a reason.

## Confirm
1. Open `/web/p/<project>/assignments/<key>/confirm`. It takes only a Done assignment. A step on an open assignment is confirmed only here.
2. Confirm needs both words, `assign.confirm` and `route.step.confirm`. Say what you saw for each step line, once each. It moves the IWP's earned percent.
3. Nobody who did the work may confirm it. Everyone in the crew on a day of the work is barred, so no crew member may.

## Verify
- `tl assign show-assignment KEY --project P200`: state, lines and each stamp.
- `tl assign today --project P200 [--day YYYY-MM-DD]`: open work whose window holds the day, with its lines.
- `tl assign ls --project P200 --state Done`: work waiting for confirm (`ls` also lists the others).

## Roll back
- Cancel: the offerer or a controller cancels an Offered, Countered, Accepted, On the way or Done assignment, not On site
  from its web page, with a reason (`CancelAssignment`). End a member or disband the crew; neither changes a past day.

## Record and check a step
- Web: every record form has "Done on" (the site's clock). Leave it empty for now; fill it when you record later than the work: up to 72 hours back, 168 with your own photo on the step.
- The check page and the traveler page link the check sheets, the photos ("Files (n)"), the inspection and the assignment. A sheet you may not read, or one returned or voided, has no link.
- A reason or a place may not hold a record id; name the record by its key.

## Move a traveler to a new route version (P2-RT2A W6; ADR-0070 d5)
- Access: `route.traveler.reconfigure` (controller). The gate inspections the new version plans or cancels are made by
  quality's own commands, as you: a word you lack refuses the whole act, and nothing is written.
- Only an Open or In progress traveler. Not one of an issue or a subsystem (their traveler is made and voided with them),
  and not a long one (its subject names a further subject). The act is refused otherwise.
- Web: `/web/p/<project>/travelers/<key>/reconfiguration`; the traveler page links it. The page shows the preview: steps
  added, dropped and changed (with which parts of each changed definition differ: name, instruction, unit, evidence,
  inspection, signature, order, credit, condition), the planned quantities that move, kept steps with why, inspections to
  plan and to cancel, earned before and after, and whether the traveler completes. Post it with a reason of one line; the page sends the hash of the preview it showed.
- CLI: preview first, then apply. `--to N` names the route version (the highest in force when absent).
   ```
   tl traveler preview P200-TRV-0001 --project P200 --actor user:mokafor
   tl traveler reconfigure P200-TRV-0001 --project P200 --reason "second edition: slump test added" --yes --actor user:mokafor
   ```
   Expected: the preview lines (`target  co.acme.routes@1.1.0 v2`, `added  slump`, `kept  rebar (assignment)`, ...), then
   `reconfigured P200-TRV-0001  version 3`. Without `--yes` it asks first.
- A kept step is not removed or redefined: `work` (a fact recorded), `inspection` (a gate has a result), `linked` (another
  record is linked to it), `assignment` (it has an open line, or any line if it is removed). Its line names the route
  version it came from. Facts and assignments are never written by the act.
- If the traveler changed between the preview and the act, the act is refused with `the traveler changed; preview again`.
  Preview again and send the new hash.

## Travelers that are behind
- Web: `/web/p/<project>/reconfiguration-due`, a page of 50 at a time, each row linking its preview. Words: `a newer route
  version`, `the item changed`, `cannot be read now`.
- CLI: `tl traveler due --project P200` (`--after KEY` for the next page, `--limit N` from 1 to 100, default 50).
   ```
   tl traveler due --project P200 --actor user:mokafor
   ```
   Expected: one line each, `P200-TRV-0002  P200-SCI-000107  v1  version`; a line `next: KEY` when there is a next page.
- The three words of why: `version` (a newer version of the route is in force for the project), `values` (the subject's
  values now configure other steps than the traveler has), `unavailable` (the pinned route or the subject cannot be read now).
- Only Open or In progress travelers, and not of an issue, a subsystem or a long one. A hidden traveler is absent, not counted.

## Where a traveler is
- Web: the form "Set location" on the traveler page (field `location`, at most 40 characters; the traveler page shows it while
  the traveler is Open or In progress).
- CLI: `tl traveler location KEY "PLACE" --project P200`. The place is one line of at most 40 characters; a control or
  line-break character is refused. It needs `route.step.record` and an Open or In progress traveler. It changes no readiness,
  credit or flag.
   ```
   tl traveler location P200-TRV-0002 "Grid C4, level 2" --project P200 --actor user:lhartmann
   ```
   Expected: `located P200-TRV-0002  place Grid C4, level 2  version 6`.

## What an agent reads and proposes
- Reads (MCP and REST, the lowest class): travelers `list_travelers`, `get_traveler`; assignments `list_assignments`,
  `get_assignment`; crews through the register tools `list_register` and `get_register_record` (a crew is open to every
  reader). Closed to an agent: the reconfiguration preview and due list, `my-work`, and the traveler of an issue.
  An agent can list assignments by assignee and by day, so it can see one person's work for a day; that person's crews
  need the crew register.
- Proposals: an agent files these with `propose_traveler` (`CreateTraveler`), `propose_step_record` (`RecordStep`),
  `propose_traveler_location` (`SetTravelerLocation`) and `propose_assignment_offer` (`OfferAssignment`). Nothing else.
  A person with the command's word accepts it (`route.traveler.create`, `route.step.record`, `route.step.record`,
  `assign.offer`); the command then runs as that person.
- A step record keeps the time, the attempt and the traveler hash the agent saw: with no `done_at` the time counts from
  when it was filed. If the step has moved to another attempt when the proposal is accepted, the proposal fails with
  `that step is on another attempt now; look again`; if the traveler was reconfigured, it fails with `the route of this
  traveler changed; look at it again`, also for a step that was kept. `tl proposal accept` prints only the kind of the
  failure (`RouteStateError: the module refused the command`): look at the traveler. The agent proposes again from it.
- At the upgrade to this version: reject the pending proposals first, as in
  [proposal-review-queue.md](proposal-review-queue.md#after-an-upgrade-that-changes-the-summary-line).
- The summary of a proposal of these four tools says first what will be done (keys, places, dates, a quantity with its unit, the route), then
  `· agent says:` and the agent's own text, cut to 300 characters. Only what stands before that mark is the
  program's. Long texts in it are
  cut, keys and numbers never: an offer or a traveler whose line still does not fit is refused when filed; propose fewer steps or inputs.
- The web record form posts the attempt and the traveler hash its page showed. A page older than a reconfigure, or a
  form without either, is refused; reload the traveler page. Commands and scripts that name neither keep working.
- The accepted step fact names the proposal and the agent. The person who accepted and the agent are both doers of that
  attempt, so neither may confirm it.

## When you are refused (each text is fixed; find it, then do the last column)

| Text (from `errors.py`) | Kind | What to do |
|---|---|---|
| `no record with that id` | not found | Check the key; a hidden record gives the same text |
| `no such account` | rule | Check the person or crew; a crew needs a foreman today |
| `assignments belong to a project` | rule | Give `--project` |
| `the window ends before it starts` | rule | Fix the days |
| `a line needs a step of a traveler, or the words of the work` | rule | Give each line a step or text |
| `the step lines of one assignment belong to one traveler` | rule | Split the offer by traveler |
| `that step cannot be offered now` | rule | Offer a step that is ready or not ready, not a gate |
| `say what you saw for each step line of the assignment` | rule | Give one seen entry for each step line |
| `an assignment cannot be offered on that traveler` | rule | The traveler is long or an issue; offer other work |
| `that step is already on an open assignment` | state | End the open assignment first |
| `this step is on an assignment; confirm the assignment` | state | Confirm the assignment, not the step |
| `the assignment is not in a state that takes that` | state | Read the state with `show-assignment`; the act does not fit |
| `every step line needs a recorded fact before the work is done` | state | Record each step under this assignment first |
| `the window has not ended yet` | state | Mark missed only after the window's last day |
| `only the person the work was offered to may do that` | who | Ask the person named, or a crew member on the day |
| `only the crew's foreman may accept it` | who | The foreman accepts a crew's offer |
| `only the person who offered the work or a controller may cancel it` | who | Ask the offerer or a controller |
| `only the person who offered the work or a controller may do that` | who | Ask the offerer or a controller |
| `someone the work was offered to may not decide that` | who | A crew member of the work's days cannot answer; ask someone else |
| `that confirmation needs both words` | who | Get both `assign.confirm` and `route.step.confirm` |
| `the person who did the work may not confirm it` | who | Ask someone outside the crew |
| `this traveler cannot be reconfigured` | state | Only an Open or In progress traveler that is not of an issue, a subsystem or a long one |
| `the route of this traveler changed; look at it again` | state | Reload the traveler page, or propose again; the route was reconfigured |
| `the traveler changed; preview again` | state | Run the preview again and send the hash it shows |
| `these route versions cannot be combined` | rule | The target version has steps that cannot all be confirmed in order; ask the route's owner, or pick another `--to` |
| `that traveler takes no more steps` | state | The traveler is not Open or In progress; read it with `tl traveler show` |
| `that route is not published` | rule | The version of the package in force does not carry that route and route version; check the route id and number |
| `that route package is not in force here` | rule | The project has not adopted the package, or the name is wrong; adopt it (`docs/runbooks/schema-package-change.md`) |
| `give the route package by its name, without a version` | rule | Send `co.acme.routes`, not `co.acme.routes@1.0.0`; a pending proposal in the old form fails on accept, so file it again |
| `that step is on another attempt now; look again` | state | A proposed step record failed; the agent proposes again from the current traveler |
| `an argument may not hold a record id; name a record by its key` | rule | An agent's proposal is refused when filed, so nothing reaches the queue; the agent gives the key |

## Related
`packages/tl-modules/assign/README.md`, `packages/tl-modules/route/README.md`, demo `dev/demos/P2-RT2A.sh`, known limits in `docs/build-spec/DEFERRED.md`.
