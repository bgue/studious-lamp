# Runbook — completions: systems, ITRs and the mechanical completion certificate

Purpose: put tags into a subsystem, run their inspection and test records (ITRs), and sign the mechanical completion
certificate of the subsystem. Exact commands and refusal texts: [completions reference](../reference/completions.md).

## When to use
- A system or subsystem is defined, or tags join or leave one.
- A subsystem is to be certified, or somebody asks why it cannot be signed.
- A signature was given by mistake, or the ITRs of a tag must be done again.

## Before you start
- Sign in: `uv run tl login <name>`. Every command takes `--project`.
- The project has a turnover route and ITR routes in force. The sample package
  `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml` holds both; its check sheet questions are samples, and a
  company writes its own (see [Your own check sheets](#your-own-check-sheets)).
- Access, granted per module by an admin (`uv run tl admin roles grant`):

| Act | Module `completions` | Module `route` |
|---|---|---|
| Create, assign, remove | `user` | |
| Generate ITRs | `user` | `user` |
| Redo ITRs | `user` | `superuser` |
| Record a step | | `user` |
| Verify (confirm) or refuse an ITR step | | `superuser` |
| Sign the certificate | `superuser` | `superuser` |
| Withdraw the certificate | `superuser` | |

- Reversible: an ITR step can be refused. A signed certificate can be withdrawn, with a reason, and then signed again.
  Safe during business hours: yes.

## Steps
1. Create the system and its subsystem. The key is the client's number.
   ```
   uv run tl completions create --project P200 --kind system --key 200 --title "Unit 200"
   uv run tl completions create --project P200 --kind subsystem --key 200-01 --title "Subsystem 200-01" --parent-id 200
   ```
2. Put the tags in, up to 100 in one act. One tag that cannot join refuses them all.
   ```
   uv run tl completions assign-members 200-01 --project P200 --tags P-1001,M-1001
   ```
3. Generate the ITRs. One run makes at most 30; run it again until it says that no tag is waiting.
   ```
   uv run tl completions generate-itrs 200-01 --project P200
   ```
4. For each ITR step, submit its check sheet about the ITR traveler and record the step (web pages under `/web`, or the
   commands `SubmitForm` and `RecordStep`). A second person verifies it (`ConfirmStep`) or refuses it (`RefuseStep`);
   neither the recorder nor the author of the sheet may verify. A verified step counts as complete whatever its answers,
   so the verifier reads the sheet and refuses a failed one.
5. Read what still holds the certificate.
   ```
   uv run tl completions show 200-01 --project P200
   ```
6. Submit the walkdown form about the subsystem's turnover traveler and record the step. A second person who holds the
   sign word confirms it. The signature step is not offered as an assignment. Sign it on the turnover traveler.

## The sign code
Before the walkdown is signed, the confirm page shows what the signature will cover, with a sign code. The code is a
fingerprint of those records. The terminal command (`uv run tl traveler confirm KEY STEP --project P200`) shows the counts
on a line that starts `covers`, and sends the code with the confirmation. Read the counts before you say yes.

- If anything covered changes before the confirmation, the confirmation is refused: `what this signature covers changed;
  look again`. Look at the step again and confirm what is shown then.
- If the code cannot be worked out, nothing is changed: `what this signature covers could not be worked out; nothing was
  changed`.

## Read the certificate
After a signature, the subsystem page says what the signature covered. Four rows say it:

| Row | What it says |
|---|---|
| `Tags covered` | How many tags the signature covered |
| `ITR steps verified` | How many ITR steps were verified |
| `ITR steps waived` | How many ITR steps were waived |
| `Records covered` | `no change`, or `changed since signing` |

- The counts come from the signing record, not from today's data. They stay as they were signed.
- `Records covered` says `changed since signing` when something covered has changed. That is: a tag was added or taken
  out; a class or an ITR step changed; or an ITR check sheet or the walkdown was returned, voided or sent again.
  Accepting a sheet does not change it.
- The row `Changed since signing` lists the tags added or taken out after the signature.
- `n/a` means something covered cannot be checked. This happens when the subsystem, its turnover traveler or a check
  sheet is hidden from the lowest reader. Then the three count rows show `n/a` too.
- If a covered tag is restricted later, the page shows `n/a`. The history of the signature still holds the counts, so
  whoever reads the history sees them.

## Withdraw the certificate
Use this when a signature was given in error. The signature stays in the history. A new one is needed.

1. Give a reason. Anyone with the sign word can withdraw. The person who signed may withdraw their own signature.
   ```
   uv run tl completions withdraw-certificate 200-01 --project P200 --reason "walkdown answer was wrong"
   ```
2. The turnover traveler goes back to In progress and its signature step gets a new attempt. The new attempt must be
   recorded and confirmed again. The person who records it cannot confirm it. The person who withdrew may record it, or confirm what someone
   else recorded.
3. If the walkdown was wrong, void its check sheet as well. The walkdown can be recorded again with the old sheet, and
   the author of that sheet still cannot sign. Without the void, the new record can cite the wrong sheet again.
4. A step that a standing signature rests on is not added again. The refusal is `a signature stands on this step or on
   one after it; withdraw it first`.

## Redo the ITRs of a tag
Use this when a tag's ITRs are wrong, or a check sheet behind them was returned, voided or sent again.

1. If a certificate stands on the subsystem, withdraw it first. Redo is refused while it stands.
   A tag that another subsystem's certificate covers is refused too. Withdraw that certificate first.
2. Give the tags and a reason. Up to 30 tags in one act.
   ```
   uv run tl completions redo-itrs 200-01 --project P200 --tags P-1001,M-1001 --reason "check sheet voided"
   ```
   You need both words: the completions edit word and the route word that voids a traveler (see the access table).
3. The ITR travelers of those tags are voided, finished ones too. A redo also voids a live traveler of the tag that is on
   another route. Every step of the tag is filled again. Assignments on the old traveler stay as they are.
4. A check sheet that the old work was recorded with does not count again. Fill a new one for each step. The same goes for
   a traveler that was voided by mistake.
5. Make the new travelers: `uv run tl completions generate-itrs 200-01 --project P200`.

## Why the certificate is held
The refusal reads `this step waits for a linked record to be closed` for every row. The table "Before mechanical
completion" on the subsystem page says which.

| What holds it | What to do |
|---|---|
| The subsystem has no tag, or no tag with an ITR | Assign the tags |
| An ITR step is not verified, or ITRs were not generated | Steps 3 and 4 |
| A tag was replaced or deleted | It holds until a person removes it: `tl completions remove-members`; then assign the new tag |
| A tag has no class | Give the tag its class in engineering, or remove it. A class that has no ITR does not hold |
| A check sheet behind a verified ITR step was returned, voided or sent again | Redo the ITRs of that tag (above). A verified step cannot be refused |
| An open category A punch item or deficiency | Close or void it; only a controller may move it to another category. An item counts when it was raised from the subsystem or from a tag in it (or from a failed inspection of one of their travelers) |
| The walkdown answers "no" to the boundary question | A new walkdown is recorded, or the step is refused and recorded again. "n/a" signs; only "no" holds |
| The page shows `blocked` and `n/a` everywhere | Something the lowest reader may not read holds it, or a schema package cannot be read; tell an admin |

## Limits to know before you sign
- A check sheet that is voided or returned after its ITR step was verified holds the certificate. Look at the sheets
  before signing.
- A certificate step can be waived only after a walkdown is recorded.
- An item that only has the system's name typed in its "system" field does not count. Raise it from the subsystem or a tag.
- Removing a tag drops its open category A items from the check, items raised on a replaced tag's old number included.
- A tag's finished ITRs stop counting for good if its class changes, its class's ITR route leaves the packages in force,
  or a second package adds a route for the class. Redo the ITRs of that tag to fill them again.
- A signed certificate can be withdrawn. Read the page before signing anyway: a withdrawal is a second act with its own
  reason.

## Your own check sheets
Replace the sample questions by copying the sample package and changing it; publish it under the same package name.
Keep the route ids (`subsystem-turnover` is looked up by id), the `applies_to` class codes and the step `sign` word.
A changed question needs four version steps: the form `version` +1, the step's `evidence.version` +1, the route
`version` +1 and the package `version` +1. Publish refuses a form whose version did not rise
(`form mc-walkdown: version 2 does not follow the version held`).
1. Copy and edit (`$DIR` is a scratch directory): `cp dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml
   $DIR/co.acme.completions@1.1.0.yaml`, then change the question and the four versions in that copy.
2. Draft, analyse and submit as the author; approve and publish as a different admin:
   ```
   uv run tl schema package draft $DIR/co.acme.completions@1.1.0.yaml --changelog "boundary question"
   uv run tl schema package analyse co.acme.completions@1.1.0
   uv run tl schema package submit co.acme.completions@1.1.0
   uv run tl schema package approve co.acme.completions@1.1.0
   uv run tl schema package publish co.acme.completions@1.1.0
   ```
3. Publishing retires the old form template for every project at once. Change sheets before ITRs are generated. Else
   adopt the package (`schema-package-change.md`, "Registry lifecycle"), then run
   `uv run tl traveler reconfigure KEY --project P200 --reason "new check sheet"` for each unfinished ITR traveler
   (`uv run tl traveler due --project P200` lists them). A step already recorded keeps the old version of the sheet. A different package
   name after ITRs exist leaves them "on another route".

Two things to keep:
- Never have two packages in force that both hold `subsystem-turnover` (a subsystem is then refused) or an ITR route for
  the same class (generate is refused). That is why the copy keeps the package name of the sample.
- Keep the walkdown question that fails on "no". A failed answer is what holds the signature.

## Report
`uv run tl report completions --project P200` writes one row per ITR step of each tag of each subsystem you can read.
A tag with no ITR traveler gets one row with the step columns empty. The columns are `system`, `subsystem`, `tag`,
`class`, `status`, `step`, `form`, `attempt` and `step_state`. No person's name and no record id is a column.
Add `--format jsonl` or `--out FILE` if needed. You need the completions view word.

## Verify
- `uv run tl completions show 200-01 --project P200`: the certificate table names who recorded and who signed.

## Roll back
- Before signing: refuse the step, or remove and assign tags. After signing: withdraw the certificate (above).

## Related
- [ADR-0090](../adr/0090-completions-on-routes.md), [module](../modules/completions/README.md),
  [punch list](punch-list.md), [quality issues](quality-issues.md).
