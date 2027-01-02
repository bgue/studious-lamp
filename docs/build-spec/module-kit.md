# The module kit: how to declare a module

A module is a page or two of declaration plus code for its real rules. This file is the grammar of `kit.yaml` and the rules
the compiler applies. Why it exists: `docs/adr/0046-module-kit.md`. Worked example: `schema/modules/scaffold/kit.yaml` and
the file it compiles to, `packages/tl-modules/scaffold/src/tl_mod_scaffold/_kit.py`.

## 1. What a module author writes

| File | Holds |
|---|---|
| `schema/modules/<m>/*.yaml` (LinkML) | The fields: one class per record type and per event payload, with ranges, lengths, enums |
| `schema/modules/<m>/kit.yaml` | The behaviour: registers, projections, commands |
| `schema/fixtures/workflows/*.yaml` | States and transitions |
| `packages/tl-modules/<m>/src/tl_mod_<m>/hooks.py` | The rules no declaration can say, as `check`, `prepare` and `after` functions |
| `packages/tl-modules/<m>/src/tl_mod_<m>/module.py` | About ten lines: `command_rows(KIT, MODELS, HOOKS)` and `module_spec(KIT, ...)` |

`just gen` writes `_kit.py` (typed command models and the `KIT` value). It is checked in; `just check` fails when it is stale.
Nothing reads YAML at run time. From `_kit.py` the module gets, with no further code: its projector, one handler per command,
the API reads and writes, a CLI group, the agent tools it opts into, a terminal log and record page with action and create
forms, the same on the web, exports, and the conformance suite of `tl_testkit.kit`.

The test file of a module is five lines: `TestConformance = kit_tests(CASE)`. `CASE` (a `KitCase`, in the module's
`testing.py`) holds what only the author knows: `make` (a record in its first state), `answers` (valid inputs per command;
a value may be a function of the `KitWorld`, for the id of a record a command takes, made in `world.scope`), `paths` (state
to the commands that reach it; for a record no command acts on, only the states named here are checked), `moves` (only for a state no command reaches yet: how the case brings a record there through the workflow transition; when a command reaches it, replace the `moves` entry by a `paths` one, or `commands_work` fails), `unreached` (a declared event no command appends, and who does) and `exempt` (why a check
cannot be made, never blank: `"<Record>"` for a record that is not `open` and that `make` and `paths` make no row of,
`"<Command>.<input>"`, `"<Record>.<column>"` or `"<Record>.<child>.<column>"`; for an act also `"<Command> version"`,
it writes another stream, so the record's version stays and the result answers with it, and `"<Command> offers"`, it is offered by a rule of its own,
so the lead need not be offered it; each fails when not needed). `before` (act name to `(world, record_id)`) brings the
record `make` gives to where that act can run: every rule that runs the act calls it, before the path to the state, and
`offers` also looks at a record so prepared; a name that is no act of the record fails. `actors` (command name to `CLEARED`) names the person who runs a command that
refuses someone who reads no restricted record: a document controller with the module's `superuser`, in place of the uncleared `lead`; `commands_work` fails for an entry the lead does not need, and `not_found` still asks as the lead. One case covers one acted
record. A module that acts on several gives one for each, `kit_tests(CASE, OTHER)`: each runs its record's commands and
the other creates its `answers` names, and `every_command_and_event` fails for a command, event or register none reaches.

| Rule (a failure reads `rule <name>: ...`) | What it proves |
|---|---|
| `review_lines` | The lines a person reviews are there (access words, proposal exclusions, numbering, subject links, and `POLICY_EVENT_TYPES` for `feed_policy` `full` or `minimal`); the message is those lines, by file |
| `events_declared` | Every event class of the module's schema has an entry under `events` (the compiler does not ask). Events of a hand-written record of the same module are left out. |
| `generated_lines` | No line of `_kit.py` is over 100 characters: a long `doc` or `label` fails ruff (E501) |
| `commands_work`, `other_states` | Each command runs in every state it takes and in no other |
| `stale_version` | A command that takes a version refuses a wrong one, tried in the first state it takes |
| `not_found` | Missing, hidden, wrong type and another project answer alike, for the target and every record input. Not tried: a hidden target of an `open` record, a hidden input that is `exempt`, the wrong type of an input whose `exempt` key ends in ` wrong type` (`"RaiseIssue.about_id wrong type"`: the handler takes types off the list; it is still tried, and fails as not needed when it answers as a missing one), another project for a company record |
| `export_gate` | An export that is off answers as an unknown slug; one that is on can be used, and is refused to a person without its word |
| `word_missing` | A reader runs no command; a plain user runs no controller's command |
| `offers` | A record is offered what it takes (an act exempt by `<Command> offers` may be withheld); an offered command is never refused for state or word, exempt or not; one the lead is offered and `actors` names is run by that person, so that it refuses the lead is not seen here (a record type without states: never refused at all) |
| `rebuild`, `events_reached` | A rebuild gives the live rows; every declared event is reached or named |
| `register_reads` | List, detail, export; a choice filter keeps what has the value and nothing else, a reference filter what shows the key, and nothing for an unknown key. A flag filter is only shown not to add rows |
| `hidden_left_out` | A hidden record is in no row, total, export, picker or detail, and the total drops by exactly the records hidden; each child list of records loses a row hidden alone; each reference column, of the record and of its child lists, is filled and empties when its record is hidden, and a reference filter on it then finds nothing. A row or record with no class to set is withheld from the viewer filter instead. `KitWorld.hide` (also used by `not_found`) hides the subject the module's commands stored and never writes its `with_record` column: an empty one fails (`nothing fills <table>.<column>`), and the record must end up hidden. A subject of a type nothing hides is classed by a source of the suite's own, so the chain is tested but not that production can hide it. A made row of every record that is not `open` can be hidden (or `KitCase.exempt` names the record with why). The history of another stream says neither the id nor a value of a hidden `own_class` record's row. A record with its own class is hidden together with the child records that have their own class, the whole subtree (see C9) |
| `screens` | Every function of `kit_ui` renders each state (the state shows where a column has it), and the forms take the answers. A create or an act with a `json` input has no form (the command line and the API only); any other without one fails (`<command> has no form`) |

### Make a module

1. `uv run tl new module <name> --kit` (at most 20 characters). It writes the package, `schema/modules/<name>/`, a workflow
   in `schema/fixtures/workflows/` and a module page: one record (New, Active, Closed) and three commands. It overwrites nothing.
2. Add the lines it prints, each to the file it names: the access words (check the table word: `user` or `controller`),
   the proposal exclusions, and the numbering pattern, above the last row of `patterns.yaml`.
3. `uv lock && uv sync --all-packages`, then `just gen`. Commit `uv.lock`, `_kit.py` and the generated files.
4. New commands add routes to the API: `uv run python -m tl_api.openapi` writes them into
   `docs/reference/openapi.json`; a person reviews and commits that file. Until then `just check` stops at
   `tl_api.openapi --check`.
5. `just check`.
6. `uv run pytest packages/tl-modules/<name>/tests`.

Then change it: fields in `<name>.yaml` and `events.yaml`, behaviour in `kit.yaml`, the states in the workflow, and
`testing.py` for what the new commands take. `just gen` and the tests after each change. Add `hooks.py` only for a rule no
declaration can say (`command_rows(KIT, MODELS, HOOKS)` and `module_spec(..., hooks=HOOKS)`).

What the scaffolder does not do, and no rule asks for:
- `agent_read: true` on a register opens it to agents; without it the agent tools answer as for an unknown register.
- An event payload with `feed_policy` is honoured only when the event type is in `POLICY_EVENT_TYPES`
  (`tl_core/feed/cards.py`); otherwise the key is ignored and the event makes an ordinary card.

### The command line

`tl <module>` holds the reads and verbs of the module's registers; its help is `The <plural>[, <plural>].` A module that also
writes a CLI group of its own name (`cli_groups`) gets the kit's verbs in a copy of that group, which keeps its own help; the
module's object is not changed. Only the module's own group is joined, never a core group or another module's. A command or
subgroup of a kit verb's name adds no kit verb at all and logs the `cli_groups` hook message.

## 2. Grammar

Unknown keys are errors everywhere. Top level: `kit: 1`, `module`, `delegation` (the default mark of every command),
`projector` (default `<module>_<first record in snake case>`), `records`, `events`, `commands`.

### records
| Key | Meaning | Default |
|---|---|---|
| `noun`, `plural` | Words for messages | required; `<noun>s` |
| `slug` | The register's address on every surface | none: no register of its own |
| `view_word` | The access word of the reads | required with `slug` |
| `agent_read` | Agents may read the register through the register's own surfaces | `false` |
| `hidden` | Exactly one of `{own_class: column}`, `{with_record: column}`, `{with_record: column, root: Record}`, `{open: "reason"}` | required |
| `closed` | Workflow states that take no command and no generic command | none |
| `while_open` | Generic commands taken while not closed; `link_life` stands for the six link commands | none |
| `columns` | Name to `{label, column, envelope, ref_key, ref_title}` | see rule C3 |
| `filters` | Name to `choice`, or `{label, when: [terms]}` for a flag; `choice` on a `ref_key` column is a reference filter | none |
| `lists` | Name to `{label, columns, drop, where, order}`; `all` is required with a slug | |
| `detail` | Column names of the record's page below its number, title and state, or a map from section title to column names | every column, one section |
| `export` | Where the bulk export is offered: `all`, `cli` (only `tl <module> export`) or `none` | `all` |
| `export_word` | The access word the export needs beside `view_word`; needs a slug, and is an error with `export: none` | none: `view_word` alone |
| `children` | Name to `{label, record or table, by, columns: {name: Label}, order}` | none |

**What the words close.** `view_word` and `agent_read` close the register's own doors: its pages, routes, verbs, tools and
export. The generic record routes (`GET /records`, history) show any signed-in person or agent a record's key, title and
events within the class filter, as for every module. Only `hidden` is a confidentiality control. So an event of a visible
record may hold the id of a hidden one; it proves that a record exists, no more.

`view_word: company` and `export_word: company` or `admin` are compile errors (`names a platform word; use a word of the module, or user`).

**The export.** With `all`, the route, the web link and the terminal keys `x` and `X` need both words; the link and the keys show
only to a person who holds them. With `cli`, the route (and so the HTTP and embedded clients), the web link and route, and the
terminal keys with their hints and help lines answer as if absent. This is decided before any word is asked and whatever roles
the person has, so every caller gets the same answer. `tl <module> export` then pages every visible row, under both words. With
`none` there is no export verb either. The export setting is no confidentiality control: it closes the file, not the reads, and the list still gives a holder of
`view_word` (and an agent of an `agent_read` register) the same columns, page by page.

**References.** A `ref_key` or `ref_title` column is filled only by a record of the same project or a company-wide one, and
only when the viewer may read it; anything else is empty.

**The reference filter.** `choice` on a `ref_key` column takes the key of the referenced record, typed: no list of seen values is
shown. The key is read as the viewer, inside the count and page statements, so an unknown, hidden or other project's key all give
the same empty page. The filter finds a record of the same project by its key: a company-wide record shows its key in the
column but is not found, and a voided record is still found, as the column still shows its key. `ref_title` columns, `where`,
flag terms and list orders on references stay refused.

A term is `{column: value}`: a scalar is `eq`, a list is `in`, a map is one of `ne lt lte gt gte null not_null`; the word
`today` is the caller's date. `order` entries are a column name, or `-name` for descending.

### events
Event type to one operation or a list of them. An operation has one of `insert: Record`, `update: Record`, `delete_rows: table`,
`insert_rows: table` (with `rows: <payload list>`), and optionally `key` (a source, default `stream`; a map for child tables),
`set` (column to source), `add` (column to integer), `keep_if_null`, `if_present`. `custom: true` hands the event to
the module's function in `KitHooks.events`; `tables: [...]` beside it names the tables that function writes, so a rebuild
empties them. `unused` lists payload fields no table keeps.

A source is `payload.x`, `change.x`, `item.x`, `item` (the element itself), `position`, `stream`, `scope`, `actor`, `seq`,
`event_id`, `correlation_id`, `recorded_at`, `effective_at`, `{const: v}`, or `{from: <source>, default: v, convert: c}`.

### commands
| Key | Meaning |
|---|---|
| `create: Record`, `act: Record` or `custom: Record` | The kind and the record; `act` needs a record with a workflow |
| `word`, `label`, `doc` | Access word, button text, docstring (kept line by line) |
| `inputs` | Name to `{label, max, pattern, choices, record, in, required, kind, help}` |
| `move` | A transition name, or a map from state to transition |
| `from` | The states it takes; needed only when `move` does not name one transition |
| `event`, `computed` | The event appended, and the event fields `prepare` returns |
| `title` | create: the input that is the title; default `title` when there is such an input |
| `links` | create: list of `{relation: input}` |
| `hooks` | Which of `check`, `prepare`, `after` the module supplies |
| `delegation`, `propose_tool`, `confirm` | The ADR-0029 mark, the proposal tool, a question to ask first |
| `target` | act: the input that names the record; default the record's name in snake case |

## 3. Compile rules

- **C1 Implicit fields.** `record_id`, `at` and `feed_policy` of an event payload are the engine's: never in `set`, `unused` or
  `computed`, except `at`, which may be computed (its value then is the event's valid time). The slot `feed_policy` must have
  an `equals_string`: that value is `EventIR.feed_policy`, left out when the class has no such slot. `id`, `scope` and `last_seq` of a
  table are set by the kit.
- **C2 Same name.** An insert or update takes every payload field whose name is a column of its table. An explicit `set` entry
  replaces the same-name copy. Order: an insert is `id`, `scope`, then all its columns in the table's order, explicit ones
  included; an update is the copied columns in the table's order, then the explicit entries as written.
  `required` of a copied or `payload.x` value is the slot's `required`. A slot whose range is a list or an object, going to a
  `*_json` column, gets `convert: json`.
- **C3 Columns.** `{label}` alone: `key`, `state` (envelope `status`), `title`, `created_at`, `updated_at` are the envelope's;
  any other name is the typed column of that name. Kind: `state` for the state; `enum` for an enum range; `int`, `decimal`,
  `bool`, `datetime` by range; `date` for the pattern `^[0-9]{4}-[0-9]{2}-[0-9]{2}$`; `actor` for a column every op fills
  from `actor`; else `text`. A `choice` filter takes its label from the
  column of its name and its choices from the enum or the workflow states. A `{label}` or `column` entry on a slot of range
  `Ulid` is an error: an id is shown only through `ref_key` or `ref_title`.
- **C4 States.** `states` is the workflow whose `record_type` is the record's. With `move: t` and no `from`, a command takes the
  `from` states of transition `t`, in the workflow's order. An act of a record type without states is offered always (to a
  viewer who holds its word, while the record is not voided).
- **C5 Inputs.** `record: T` is kind `record`; `choices` is `choice`; else the kind follows the range of the event slot or the
  record column of the same name (`datetime`, `integer`, `boolean`, the date pattern), and is `line` when neither exists or it
  is text. `max` defaults to N of a column pattern `^.{1,N}$` or `^[\s\S]{1,N}$`; a `line` or `text` input with no length is an
  error. A payload field is copied from the input of its name unless it is `computed`; `payload` and `computed` keep the order
  of the event's slots.
- **C6 Every field is accounted for.** Each payload field is read by an op, or `unused`, or implicit; each required payload
  field is an input or `computed`; each required column of an inserted table has a source. Each input is copied, the title,
  a link's end, or read by a declared hook.
- **C7 References.** Every column, state, transition, record, event, input and relation named exists. Slugs, command names and
  event types are unique in the module. A `with_record` record gets its subject link by itself; a hand-written module fills
  `ModuleSpec.subjects`. An existing type that gains a subject needs `tl projections rebuild --only core_subject`.
  With `root` it needs no link; then the
  column must be required and the root an `own_class` record of the module. `tables` stands only beside `custom: true`.
- **C8 Order.** Output follows the order of `kit.yaml`; sets (`while_open`) are sorted. A field equal to its default is left out.
  The text is passed through `ruff format`, so the result is what a person's editor would leave.

- **C9 What a declaration closes stays closed.** A record with its own class that is a child of a record with its own
  class: the module copies the class down on create and on every class change; the suite hides them together, and the
  module's own test proves the copy.
  A child list's record that has a slug has its parent's `view_word`, and
  `agent_read` true when the parent's is; a record is listed as a child with `record`, never with `table`. Every declared
  insert of a `with_record` record gives its column a source, and every `own_class` column is written by some operation or
  by a `custom` event that names the table. A hiding column takes only what this list names, on insert and update alike,
  with no default and no conversion, and `add` never touches it:
  - `with_record`: a payload field, `change.<field>`, an `item` field, or `stream` where the row is not the stream's own
    record. Never the row's own id.
  - `own_class`: a payload field, `change.<field>`, an `item` field, or a `const` that is one of the column's classes (any
    non-null one where the schema has no list).
  A declared update never empties either column: a new value that is null or empty text keeps the stored one, whether or
  not `keep_if_null` is written (the projector does it, so no declaration switches it off). A module that clears a class or
  unlinks a subject does it in a `custom` event. A payload class may be lower than the stored one, and an update writes
  it. An optional field on an insert stays legal: the suite holds it (a made row whose `with_record` column names no record
  fails). No declared event inserts or updates an `own_class` record through a `key` other than `stream`, and none by
  `insert_rows`: that stream's history is read by everyone who reads its record.
- **Inputs.** A `text` input is a `Block`: not blank, newline and tab, no other control or direction character (CR LF is read as a
  newline). `module_spec` refuses to load a `view_word` or `export_word` that is no access word.

An error is one line, `kit.yaml: <path.to.key>: <what is wrong>`, all of them at once, exit 1, and no file is written.
`just gen` and `just check` lead each line with the module's directory (`schema/modules/<m>/`).

Readings the compiler applies where the rules above leave a choice:

- **C2.** A column is never both set (or copied) and in `add`. Same name means the column's name: a payload field `lines` reaches `lines_json` only through `set`. `insert_rows`
  copies nothing: its columns are its `set`, plus `scope` when the table has one; an `id` column is filled by `set`.
- **C3.** `created_at` and `updated_at` are `datetime`. A term, a flag filter or a list order names an entry of `columns`
  (a reference cannot be compared); a term may also name a column of the table or of the envelope. A child's `order` is
  required.
- **C4.** The states of `move: t` are in the order the transition writes its `from`; a `from` beside it stays within them.
  An `act` on a record with a workflow never has an empty `from`.
- **C5.** An enum range without `choices` is `choice` with the enum's values; a list or object range is `json`; a decimal
  range is `decimal`. `kind` chooses among the rest, never against `record` or `choices`.
- **C6.** An input copied to a required event field is `required`. A `create` needs a title input or the `prepare` hook; `computed` needs `prepare`. The fields of a `custom` event
  are not counted: its function reads them.
- **C5, names.** An input or target name is not a keyword, a `model_` name, an attribute of the command model or a name
  `_kit.py` uses in an annotation.
- **Every key** that is written has a value, `const` and `default` excepted.
- **C7.** A command's event has an entry under `events`. A `custom` command may name `target`, `from` and `event`; it has
  no `move`, `computed`, `title`, `links` or `hooks`.

## 4. When not to use a declaration

Use a hook when a rule needs a decision; mark one event `custom` when its projection reads its own row or another stream; mark
a command `custom` when it is not "check, append, move". The rest of the module stays declared. Do not add a key to the grammar
for one module: two modules with the same need is the bar, and the change is an ADR-0046 addendum.
