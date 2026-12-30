# Reference: technical register (record, events, commands, pack section, import, credit)

Purpose: the exact names of the technical register, first slice. How to do the work: [runbook](../runbooks/technical-register.md).
Design: [module design](../build-spec/module-designs/technical-register.md), [ADR-0043](../adr/0043-technical-register-engine-and-packs.md),
[ADR-0044](../adr/0044-register-import-revisions-numbering.md). Event payloads: the generated [event catalog](../../packages/tl-schema/src/tl_schema/generated/docs/event-catalog.md).

## Record and states
`techreg.Item` (tables `cur_techreg_item`, `cur_techreg_sample`; view `v_techreg_item`). Status `Active`, `Superseded`, `Void`; the last two take no act but `SetItemClass`.
A key is unique in the project and never reused. `class` is `internal` (stored empty) or `restricted`; a new item takes its parent's.

## Events
`Item.Created` (after `Record.Created`), `Item.Revised`, `Item.Superseded`, `Item.Voided`, `Item.ClassSet` (one per item), `Item.ReconfigFlagged` (written by the server),
`Item.SampleSelected` (no command writes it yet). None makes a feed card.

## Commands
All are closed to agents (`excluded:reserved`). API: `POST /commands/<name>`. CLI: `tl techreg <verb>`.
| Command | CLI verb | Word | Main fields |
|---|---|---|---|
| `CreateItem` | `create` | `techreg.item.create` | `item_type`, `pack`, `parent_id`, `key`, `local_no`, `revision`, `scope_item`, `values`, `credit_qty`, `credit_unit` |
| `ReviseRegisterItem` | `revise-register` | `techreg.item.revise` | `item`, `revision`, `source_ref`, `local_no`, `credit_qty`, `values` |
| `SupersedeItem` | `supersede` | `techreg.item.revise` | `item`, `reason`, `key`, `local_no`, `revision`, `parent_id`, `values` |
| `VoidItem` | `void` | `techreg.item.void` | `item`, `reason` |
| `SetItemClass` | `set-class` | `techreg.item.classify` | `item`, `item_class`, `reason` |
| `ApplyRegisterImport` | `import --apply` | `techreg.import` | `pack`, `mapping`, `rows`, `plan_digest`, `skip_invalid`, `run` |
| `CreateTravelers` | `create-travelers` | `techreg.item.create` and `route.traveler.create` | `under` |

Reads need `techreg.view`; `export` and the report `technical-register` need `techreg.export` (agents refused).
The CLI takes keys; the API takes record ids for `item`, `under` and `parent_id`. Plain `SetPsetValues` is refused on a Superseded or Void item.
Commands of other modules used with items:

| Command | Fields | Command line | Web (under `/web/p/{project}/travelers/{key}`) |
|---|---|---|---|
| `RecordStep` | | none | the traveler page |
| `ConfirmStep` | `traveler_id`, `step_key`, `attempt`, `seen_fact_event_ids` | `tl traveler confirm KEY STEP [--yes]` | `steps/{step_key}/confirm` |
| `RefuseStep` | `traveler_id`, `step_key`, `attempt`, `reason` | `tl traveler refuse KEY STEP --reason TEXT` | `steps/{step_key}/refuse` |
| `VoidTraveler` | `traveler_id`, `reason` | `tl traveler void KEY --reason TEXT [--yes]` | `void` |

## Doors
| Door | What |
|---|---|
| CLI | `tl techreg list`, `reconfiguration`, `show`, `export` and the verbs above; `tl report technical-register` |
| API | `GET /projects/{project}/registers/technical-items` (lists, filters) and `.../technical-items/records/{key}` (item with children and computed tables). No export route |
| Web | `/web/p/{project}/registers/technical-items`; item page: set class, void, create travelers |
| MCP | none; agents are refused the register routes (generic record routes still answer for unrestricted records) |

## Pack section `techreg.item_types`
A list (at most 50) of `key` (`<discipline>.<type>`), `label`, `parents`, `numbering` {`rule`, `field`, `pattern`, `local`}, `required_psets`, `required_values`,
`credit` {`unit`, `from`}, `route`, `model_map`, `tag_family`. Numbering: `external` (the key as given), `composed` (`{parent}-{local}`), `allocated` (`{parent}-FW{seq:02}`, pattern `techreg.Item.FW`).
`field` is the rule of `create` when it differs from the import's. A bad section is refused at submit and publish with a text that starts `item types:`.
Sample: `dev/seed/demo_project/data/co.acme.techreg.piping@1.1.0.yaml`. An item keeps the pack version it was made with; its rules are read from the version in force.

## Import mapping
A YAML file: `name`, `item_type` (or a column with `to: type`), `columns` (`column`, `to`, `type`, `values`), `ignore`.
`to`: `type`, `key`, `local_no`, `parent`, `revision`, `credit_qty`, `scope_item`, `psets.<pset>.<property>`. `type`: `string`, `decimal`, `int`, `bool`; `values` turns the file's words into codes.
CSV or XLSX (`--sheet`). Caps: 5 MiB, 5000 data rows, 200 columns. Samples: `dev/seed/templates/register-piping-{lines,isos,welds}.yaml`.
Plan counts: `new`, `changed`, `unchanged`, `removed` (never acted on), `invalid`. Lines: `+` new, `~` changed, `-` removed, `?` written but nonconforming, `!` invalid.
The apply plans again as the applier and is refused if the plan differs. The events' source is `import:<file stem>`.

## Credit arithmetic
A scope item with Active register members (linked by `create` or the import) earns `sum(credit_qty x share) / sum(credit_qty)`, exact, rounded once.
`share` is the weight of the confirmed steps over the weight of all steps in the member's live traveler; 0 without one. A member with no quantity is in neither sum. One item type per scope item.
The sum reads every member, whatever its class. Demo clause 6 (butt weld route: fit-up 15, weld 45, visual 15, pwht 10), fit-up and weld confirmed on four welds:

| Weld | Inch | Share | Earned |
|---|---|---|---|
| W11, W12, W14 | 2, 3, 6 | 60/75 = 4/5 | 8.8 |
| W13 (with pwht) | 4 | 60/85 = 12/17 | 48/17 |
| W15 (recorded, not confirmed), W16 | 8, 10 | 0 | 0 |

`(8.8 + 48/17) / 33 = 35.2 %`. After W14 (6 inch) is superseded by a 5 inch successor with no traveler: `(116/17) / 32 = 21.3 %`.

## Settings and caps
The module has no setting of its own. The edition of the rules of credit and `api.public_base_url` (QR labels) are those of their modules.
| Cap | Value |
|---|---|
| Travelers in one `create-travelers` | 30 |
| Items in one `set-class` | 1000 |
| List rows | 200 by default, 500 at most |
| Key / revision / reason | 64 / 16 / 500 characters |
| Warned rows printed by `import` | 1000 |
