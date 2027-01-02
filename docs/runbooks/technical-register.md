# Runbook — technical register: import lines, isometrics and welds, make travelers, follow progress
Purpose: keep the list of a project's lines, isometrics, spools and welds, revise it from the design lists, give welds their travelers, and read what they earn. Exact events, words and doors: [technical register reference](../reference/technical-register.md).
## What the register holds
One item per line, isometric, spool or weld, with its key, type, revision, parent and credit quantity (a weld: its size in inches). States: Active, Superseded, Void. What has been done to a weld is on its traveler, not on the item. The item types come from a pack (a schema package) that the project adopts. The commands below were run on the demo project P200 with the sample piping pack.
## Before you start
- Sign in: `uv run tl login <name>`. The ledger comes from `--db` or `TL_DB`.
- Access is granted per module by an admin (`uv run tl admin roles grant alice --project P200 --module techreg --role superuser --reason "..."`).
| Act | Module `techreg` | Also |
|---|---|---|
| Read the list and items | `user` | |
| Create one item | `user` | |
| Make travelers | `user` | `route` `user`, `quality` `user` (the visual hold) |
| Import, revise, replace, void, set the class, export, report | `superuser` | |
| Record a step / confirm it | | `route` `user` / `route` `superuser` |
| Verify a hold inspection | | `quality` `superuser` |

- A restricted item is read only by accounts with the account role `admin` or `document_controller`. A module grant does not change that.
- Agents cannot run any register command. Reversible: a revision can be revised again; replace and void are final.
## Adopt a pack
One person drafts and submits; an admin who is not that person approves, publishes and adopts.
```
uv run tl schema package draft dev/seed/demo_project/data/co.acme.techreg.piping@1.1.0.yaml
uv run tl schema package analyse co.acme.techreg.piping@1.1.0
uv run tl schema package submit co.acme.techreg.piping@1.1.0
uv run tl schema package approve co.acme.techreg.piping@1.1.0
uv run tl schema package publish co.acme.techreg.piping@1.1.0
uv run tl schema package impact co.acme.techreg.piping@1.1.0 --project P200
uv run tl schema adopt P200 co.acme.techreg.piping 1.1.0 --impact-sha256 <digest from the impact report>
```
The digest is needed only when the change is not additive (moving from 1.0.0 to 1.1.0 is). The piping route also needs its forms (`uv run tl form publish schema/fixtures/forms/templates/weld-record.yaml`, and `weld-fitup-record`, `nde-report-record`) and a published checklist with the code `weld-visual`: `uv run tl checklist create --project P200 --code weld-visual --title "Weld visual hold" --discipline piping --questions-file questions.json` (a JSON list of the questions in `schema/fixtures/quality/checklists/weld-visual.yaml`), then `uv run tl checklist publish P200-CHK-0001 --project P200`.
## Import a file
CSV or XLSX (`--sheet` picks the sheet), at most 5 MiB and 5000 rows. A column map says which column is what; see `dev/seed/templates/register-piping-*.yaml`. Import lines first, then isometrics, then welds. `scope_item` in a map names the budget line a weld belongs to.
```
uv run tl techreg import dev/seed/legacy/p200-weld-list-rev-d.csv --map dev/seed/templates/register-piping-welds.yaml --pack co.acme.techreg.piping@1.1.0 --project P200
```
Without `--apply` nothing is written. With `--apply` the rows are planned again and written in one go; `--skip-invalid` leaves bad rows out.
| In the plan | Meaning |
|---|---|
| `new`, `+ KEY` | Will be created |
| `changed`, `~ KEY  field: old -> new` | Will be revised |
| `unchanged` | Same as the register; a blank cell changes nothing |
| `removed`, `- KEY` | In the register and not in the file. **Nothing happens**: void or replace it yourself |
| `invalid`, `! line N: ...` | The row is refused |
| `? line N: ...` | Written, and the item's data is marked nonconforming |
## Look, create, revise, replace, void
`void`, `set-class` and `create-travelers` ask you to confirm; `--yes` answers it (needed without a terminal).
```
uv run tl techreg list --project P200 --filter item_type=piping.weld --filter parent_key=PG-7101-01
uv run tl techreg show PG-7101-01-W01 --project P200
uv run tl techreg create --project P200 --item-type piping.weld --pack co.acme.techreg.piping@1.1.0 --parent-id CW-7202-01 --revision C --values '{"weld":{"size_in":2,"schedule":"40","weld_type":"BW","shop_or_field":"field","pwht_required":false}}'
uv run tl techreg revise-register ST-7301-02-W02 --project P200 --revision D --values '{"weld":{"pwht_required":true}}'
uv run tl techreg supersede PG-7101-03 --project P200 --key PG-7101-03A --reason "line rerouted"
uv run tl techreg void CW-7202-01-FW02 --project P200 --reason "raised in error"
```
- A field weld gets its number (`CW-7202-01-FW02`). A replaced item points to its successor. **Items under a replaced item stay under the old one.**
- Void is refused once any step was confirmed on the item: replace it instead.
- The web client (`/web/p/P200/registers/technical-items`) lists items and offers set class, void and create travelers, not create, revise or replace.
## Restricted items
`set-class` sets one item and everything under it. Only an `admin` or `document_controller` account may restrict; any other is refused and nothing is written, as it could neither see nor lower the item afterwards. Those without that role get `no such record`, and counts and lists leave it out.
```
uv run tl techreg set-class PG-7102-01 --project P200 --item-class restricted --reason "client security rule"
```
## Travelers and holds
`uv run tl techreg create-travelers --project P200 --under PG-7101` makes a traveler for every weld under an item that has none (at most 30 at a time).
- See one: `uv run tl traveler ls --project P200`, then `uv run tl traveler show P200-TRV-0002 --project P200`.
- Record a step: submit its form about the traveler (`uv run tl form ls` gives its number; here the weld record), then press record on `/web/p/P200/travelers/<key>`, which offers your submissions. `uv run tl form submit TPL-0001 --project P200 --subject P200-TRV-0002 --answer welder_stamp=W-07 --answer wps=WPS-CS-01 --answer filler_batch=B-4471 --answer weld_date=2026-12-30 --answer shop_or_field=shop`
- Check a recorded step (a `route` superuser who did not do it and did not write its check sheet):
  - Web: on the traveler page press **Check** beside the step, then **Confirm**, or give a reason and press **Refuse**.
  - Command line: `uv run tl traveler confirm P200-TRV-0002 fitup --project P200` shows the step and the ids of the facts it will send, and asks (`--yes` answers). `uv run tl traveler refuse P200-TRV-0002 fitup --reason "gap too wide" --project P200` fails the attempt and opens the next.
  - A fact recorded after you looked that disagrees with every fact you saw (quantity or lot) refuses the confirmation: look again.
  - The page does not link the check sheet or photos; read them in Forms.
- Work given out as an assignment is confirmed on the assignment's page, which confirms its steps.
- Visual hold: `uv run tl insp schedule P200-INS-0002 --project P200 --checklist P200-CHK-0001 --on 2026-12-30 --inspector user:hsato`, then `uv run tl insp record P200-INS-0002 --project P200 --answer q1=yes --answer q2=yes --answer q3=2 --answer q4=0.5 --answer q5=yes --answer q6=yes`, and another person runs `uv run tl insp verify P200-INS-0002 --project P200`. The sample route does not make this hold wait for fit-up or weld.
## "CHANGED - check before work"
A revision that changes a value the traveler's steps depend on (in the piping pack: `pwht_required`) sets this on the item's QR card and lists it: `uv run tl techreg reconfiguration --project P200`. It ends when the item gets a new traveler: a `route` superuser voids the old one (on the traveler page open **Void traveler**, or `uv run tl traveler void P200-TRV-0002 --reason "revised" --project P200`, which asks first), then `uv run tl techreg create-travelers --project P200 --under ST-7301-02-W02 --yes`. The steps confirmed on the old traveler no longer count: record and confirm them again. Other changes (size, schedule) do not set the flag.
## Earned progress
Welds that name a scope item (in the file, or `create --scope-item`) earn its percent: each weld's size times the weight of its **confirmed** steps, over the sizes of all Active welds. Recorded and unconfirmed counts nothing. Weld 6 inch with fit-up (15) and weld (45) confirmed out of 15+45+15 is 0.8 of 6. Such a scope item takes credit no other way: a traveler on it, a hand step (`tl awp iwp step`) and items of another type are refused (`tl awp iwp item-move` is accepted but does not change the figure).
```
uv run tl awp iwp scope P200-IWP-PIP-0001 --project P200
uv run tl awp iwp progress P200-IWP-PIP-0001 --project P200
```
## The report
```
uv run tl report technical-register --project P200 --out register.csv
uv run tl techreg export --project P200
```
The report has one row per item you may read, with steps confirmed; the export has the item fields. An item's `show` page also totals confirmed steps under it.
## When you are refused
| Text | Meaning | What to do |
|---|---|---|
| `the project has not adopted {pack}; it has {held}` | Wrong `--pack` | Use the version it names |
| `the file has invalid rows; fix them or skip them` | There are `! line` rows | Fix the file, or `--skip-invalid` |
| `the register changed since the plan was made; run the plan again` / `the record changed since it was read` | Someone wrote in between | Plan or run again |
| `key not available` / `key repeated in file` | The key is used (perhaps by an item you cannot see) / twice in the file | Use another key, or keep one row |
| `parent not found` / `parent type not allowed` / `parent cannot change` | No parent you can see / wrong type of parent / the file moves an item | Import or correct the parent; to move, replace |
| `the key does not match its parent and local number` | The number is part of the key | Replace the item instead |
| `item type not found` / `scope item not found` / `no such record` | No such type, budget line or key, or you cannot see it | Check it; ask a document controller |
| `scope item takes credit another way` | It has a traveler, or items of another type | Use another scope item |
| `a property set the item type requires is missing` | A field weld without its values | Give `--values` |
| `that item type needs a key` / `that item type needs a parent` | An option is missing | Give `--key` / `--parent-id` |
| `only an Active item can be changed` | It is Superseded or Void | Work on the successor |
| `nothing differs from the item` / `the class is already set` / `the file changes nothing` / `no item here needs a traveler` | There is nothing to do | Nothing |
| `the item has confirmed work; replace it instead` | Void after confirmed work | `supersede` |
| `the parent of this item is restricted; lower the parent first` | Lowering under a restricted parent | Lower the parent |
| `only an admin or a document controller may restrict an item: ...` | Your account could not read it afterwards | Ask an admin or a document controller |
| `restrict the item it replaced first` | A successor cannot be restricted before the old item | Restrict the old item |
| `{count} items would change; one act sets at most {most}; set the class by parts` | Over 1000 items | Restrict lower items first |
| `{count} travelers would be made; one act makes at most {most}; choose a smaller item` | Over 30 | Run per isometric |
| `the project no longer has the pack of this item` | The pack is not in force | Ask an admin to adopt it |
| `{what} needs the {word} access word for {module} on {scope}` | Your role is too low | Ask an admin |
| `the person who did a step may not confirm it` / `the person who recorded an inspection may not verify it` | It is your own work | Another person confirms or verifies |
## Limits to know
Owed **before first site use** (to be asked or fixed again):
- A total (a package's percent) counts restricted items. The package's history shows who acted on it and when, and the refusal of an item of another type tells that type to someone who cannot see the hidden one.
- After a project moves to a newer pack version, the old one can be retired while travelers still run on it; their steps can then no longer be recorded.
- A property value set by the generic `SetPsetValues` may hold control or direction characters.
Other limits:
- Radiography is in no traveler until sampling exists, so a weld can show 100 % with none.
- A traveler made before its item was replaced or voided stays open: steps can still be recorded on it (they earn nothing). Void it.
- A change made with `SetPsetValues` sets no "CHANGED" flag. A very large import holds the ledger while it writes (about 20 s for 2,000 new welds).
- An agent token can read unrestricted records on the generic record routes.
## Related
[ADR-0043](../adr/0043-technical-register-engine-and-packs.md), [ADR-0044](../adr/0044-register-import-revisions-numbering.md), [schema package change](schema-package-change.md), [QR labels](qr-labels.md), [rules of credit](rules-of-credit.md).
