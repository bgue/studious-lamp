# Runbook — quality issues and instruments: raise, sign, close, calibrate

Purpose: raise a quality issue (NCR, CAR, surveillance report, deficiency), take it through the steps of its route to Closed, and keep
the instrument register with its calibrations. Who may confirm what: [quality module](../modules/quality/README.md). Inspections:
[inspections](inspections.md). The commands shown whole were run on the demo project P200 on 2026-12-29.

## When to use
- Work does not conform, an audit or surveillance finds something, or a cause has to be removed for good.
- An instrument is new, comes back from calibration, or fails one.
- Somebody asks why an issue cannot be signed or closed.

## Before you start
- Sign in: `uv run tl login <name>`. The ledger comes from `--db` or `TL_DB`. Every command takes `--project`.
- The project has the quality routes in force (`co.acme.quality-routes`; see [schema package change](schema-package-change.md)). Without
  them raising an issue is refused with `no route is in force`. The demo project has them.
- Access, granted per module by an admin (`uv run tl admin roles grant alice --project P200 --module quality --role superuser --reason "..."`):

| Act | Module `quality` | Module `route` |
|---|---|---|
| Raise, edit | `user` | |
| Record a step | `user` | `user` |
| Sign, refuse, reopen, waive a step | `user`; `superuser` for a step with a sign word | `superuser` |
| Void an issue | `superuser` | |
| Register, edit or retire an instrument | `user` | |
| Record or fail a calibration | `superuser` | |

- Reversible: a step can be refused or reopened with its history kept. A void or a retirement is final. Safe during business hours: yes.
- An issue raised against a record you may not see does not exist for you: `no such record`.

## Issues

### Raise
```
uv run tl quality raise --project P200 --issue-type deficiency --title "Guard rail loose at level 3" --category B
uv run tl quality raise --project P200 --issue-type ncr --title "Weld undercut on line 4701" --severity major --due-on 2027-01-15
uv run tl quality raise --project P200 --issue-type car --title "Welders miss the purge check" --severity major --about-id P200-NCR-0001
```
Prints `raise P200-DEF-0001  version 2`. `--about-id` takes the key of the record the issue is raised against. A deficiency takes a category
(A, B, C) and no severity; the others say what they need. An open CAR against an NCR holds the NCR's Close step.

### Take it through its steps
The routes of edition 1.2.0:

| Type | Steps, in order |
|---|---|
| `ncr` | Disposition (sign word `quality.ncr.disposition`), Client concurrence (major and critical only; same word), Correction (with a photo), Verification, Close |
| `car` | Root cause, Actions, Actions done, Effectiveness, Close |
| `qsr` | Report, Response, Acceptance, Close |
| `deficiency` | Fix, Verification |
| `calibration` | Impact, Disposition, Close |

1. See where it stands: `uv run tl quality show-issues P200-DEF-0001 --project P200` gives the stage and, under Steps, the traveler;
   `uv run tl traveler show P200-TRV-0001 --project P200` lists the steps. `tl traveler ls` does not list the travelers of issues.
2. If the step asks for a form, submit it about the issue first (`uv run tl form ls` for the templates, `tl form show TPL-0012` for the
   questions): `uv run tl form submit TPL-0012 --project P200 --subject P200-DEF-0001 --answer done="Bolts replaced"`.
3. Record it: `uv run tl quality record-step P200-DEF-0001 --project P200 --step fix`.
4. Another person signs it, in two calls. The first prints what is signed and the version to pass:
   ```
   uv run tl quality sign-step P200-DEF-0001 --project P200 --step fix
   error: to sign, read what follows, then pass traveler_version 5: Fix (fix): recorded by user:rob at ...
   uv run tl quality sign-step P200-DEF-0001 --project P200 --step fix --traveler-version 5
   ```
5. Not accepted: `uv run tl quality refuse-step P200-DEF-0001 --project P200 --step verify --reason "One bolt is short" --traveler-version 6`.
   The step is then recorded again.
6. The last signature closes the issue: `show-issues` says Closed.

- Leave a step out: `waive-step KEY --step client-concurrence --reason "..."`, by a controller who did none of it.
- Take a signature back: `reopen-step KEY --step disposition`. Later signatures stand; reopen those too when they must be redone.
- Raised by mistake: `uv run tl quality void P200-CAR-0001 --project P200 --reason "Raised twice"`. A voided CAR lets its NCR close.

### Lists
`uv run tl quality open-issues --project P200`; `list-issues --filter issue_type=calibration`, also `issue_status`, `severity`, `category`,
`about_key` and `overdue`; `export-issues --format csv` or `jsonl`. The same lists and acts are on the web, in the terminal and in the API.

## Instruments
1. Register: `uv run tl quality register --project P200 --title "Pressure gauge B" --serial PG-4472 --instrument-kind pressure_gauge --interval-days 180`.
2. Attach the certificate: `uv run tl file put cert.pdf --record P200-INST-0002 --project P200`. Note the `file` id it prints.
3. Record the calibration: `uv run tl quality record-calibration P200-INST-0002 --project P200 --calibrated-on 2026-10-01 --lab "Metro Cal" --certificate <file id>`.
   Due is the date plus the interval; `--due-on` may only be sooner. Every reader of the project sees the lab and the note.
4. Name the instrument on a reading: `uv run tl insp record ... --instrument P200-INST-0002`, once per instrument. An accept with a failed,
   overdue or retired one is refused while `quality.calibration.block_mode` is `hard` (the default); a reject is recorded with a warning,
   which `tl insp show` prints. The forms runner and the screens do not send instruments yet.
5. What is due: `uv run tl quality due-instruments --project P200`.
6. It failed: `uv run tl quality fail-calibration P200-INST-0002 --project P200 --failed-on 2026-12-20 --reason "Reads 4 percent high" --severity major`.
   It asks first (`--yes` answers) and raises a calibration issue. A failure date cannot be corrected later.
   When the project has no route that fits the issue, the failure and the block are recorded without one: raise it by hand
   (`tl quality raise`).
7. Which readings are in doubt: `uv run tl insp impact P200-INST-0002 --project P200`; `--failed-on` picks an earlier failure. Nothing is
   changed by itself: a person decides in the calibration issue.

## Refusals and what they mean
| Text | What to do |
|---|---|
| `this step needs a sent <form> form about this issue, made since the last signature` | Submit the form with `--subject` the issue, then record |
| `the steps before this one are not signed yet: ...` | Sign or waive those first |
| `recorded before <step> was done again; refuse it and record it again` | The earlier work changed after this check: refuse, check again, record |
| `the person who did a step may not confirm it` | Another controller signs. Who did it: the recorder, a proposer and the author of the check sheet |
| `this step has evidence you may not read, so you cannot confirm or waive it` | A controller cleared for the sheet signs |
| `... needs the controller access word for route on project:...` | An admin grants `superuser` on `route` |
| `you may not take an item out of category A` | A controller (`quality.issue.void`) changes the category of a deficiency away from A |
| `this change needs the step Client concurrence ...` | Raising the severity needs that step: a controller adds it (`POST /commands/AddStep`; there is no `tl` verb), then edit |
| `attach the certificate to the instrument first`; `to use "...", pass certificate ...` | Steps 2 and 3 above |

## Agents
An agent may propose an issue; it waits in the [proposal review queue](proposal-review-queue.md) until a person accepts it. An agent takes no
step and signs nothing. The reads of the instrument register are closed to it, but the generic record reads still show it an instrument.

## Verify
`just demo P2-QUAL` runs nine clauses of this on SQLite and Postgres (about nine minutes).

## After an upgrade
A ledger that already holds issues or inspections gets the new tables with a full `uv run tl projections rebuild`.
