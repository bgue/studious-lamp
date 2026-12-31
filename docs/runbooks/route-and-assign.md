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

## Related
`packages/tl-modules/assign/README.md`, `packages/tl-modules/route/README.md`, demo `dev/demos/P2-RT2A.sh`, known limits in `docs/build-spec/DEFERRED.md`.
