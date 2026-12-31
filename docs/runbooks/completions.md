# Runbook — completions: systems, ITRs and the mechanical completion certificate

Purpose: put tags into a subsystem, run their inspection and test records (ITRs), and sign the mechanical completion
certificate of the subsystem. Exact commands and refusal texts: [completions reference](../reference/completions.md).

## When to use
- A system or subsystem is defined, or tags join or leave one.
- A subsystem is to be certified, or somebody asks why it cannot be signed.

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
| Record a step | | `user` |
| Verify (confirm) or refuse an ITR step | | `superuser` |
| Sign the certificate | `superuser` | `superuser` |

- Reversible: an ITR step can be refused. A signed certificate cannot be withdrawn. Safe during business hours: yes.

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
   sign word confirms it.

## Why the certificate is held
The refusal reads `this step waits for a linked record to be closed` for every row. The table "Before mechanical
completion" on the subsystem page says which.

| What holds it | What to do |
|---|---|
| The subsystem has no tag, or no tag with an ITR | Assign the tags |
| An ITR step is not verified, or ITRs were not generated | Steps 3 and 4 |
| A tag was replaced or deleted | It holds until a person removes it: `tl completions remove-members`; then assign the new tag |
| A tag has no class | Give the tag its class in engineering, or remove it. A class that has no ITR does not hold |
| An open category A punch item or deficiency | Close or void it; only a controller may move it to another category. An item counts when it was raised from the subsystem or from a tag in it (or from a failed inspection of one of their travelers) |
| The walkdown answers "no" to the boundary question | A new walkdown is recorded, or the step is refused and recorded again. "n/a" signs; only "no" holds |
| The page shows `blocked` and `n/a` everywhere | Something the lowest reader may not read holds it, or a schema package cannot be read; tell an admin |

## Limits to know before you sign
- A check sheet that is voided or returned after its ITR step was verified does not reopen the ITR. Look at the sheets before signing.
- A certificate step can be waived only after a walkdown is recorded.
- An item that only has the system's name typed in its "system" field does not count. Raise it from the subsystem or a tag.
- Removing a tag drops its open category A items from the check, items raised on a replaced tag's old number included.
- A tag's finished ITRs stop counting for good if its class changes, its class's ITR route leaves the packages in force,
  or a second package adds a route for the class. A finished traveler takes no void, so the only way out is to remove the
  tag, which drops its open items from the check.
- A signed certificate cannot be withdrawn: there is no void and no reopen, and a wrong signature stays. Read the page
  before signing.
- The certificate keeps no frozen count of what it covered. The page lists under "Changed since signing" the tags added or
  removed after the signature, and under "Open now" the category A items open today.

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

## Verify
- `uv run tl completions show 200-01 --project P200`: the certificate table names who recorded and who signed.

## Roll back
- Before signing: refuse the step, or remove and assign tags. After signing: none.

## Related
- [ADR-0090](../adr/0090-completions-on-routes.md), [module](../modules/completions/README.md),
  [punch list](punch-list.md), [quality issues](quality-issues.md).
