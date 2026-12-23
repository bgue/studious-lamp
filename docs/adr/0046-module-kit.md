# ADR-0046 — The module kit: a module is declared once, and the platform supplies the plumbing

Status: accepted for build (owner request, 2026-12-21: "spec it out in more detail for solid implementations fanned out"); the
owner's review of the merged contract is pending
Date: 2026-12-22
Deciders: orchestrator (draft); owner (core interface, schema)
Brief sections: §25.1, §25.2 (one schema, generated surfaces, a scaffolding CLI); amends ADR-0010 decision 6, ADR-0029

## Context
The brief promises that a module is specified at a high level and that common plumbing is shared. The generators stop at tables,
event models and form metadata for a record's envelope; everything else is written by hand per module. Measured on
`p2/siteforms` at `b83268443`:

| Fact | Value |
|---|---|
| First register slice (one record type, one command, no screens) | 1,241 module lines, 1,031 test lines, 556 lines of field spec, about 23 shared files |
| Scaffold module | 2,086 source lines for 9 commands; no CLI, terminal, web or agent path for any of the 9 |
| Copies of one helper | `ddl_for` 17, `touch_record` 16, `version_of` 14, `correlated` 14, `require_project` 13; none in core |
| Projector classes that only move payload fields to columns | 57 of 70; in 10 more, 52 of 64 event branches |
| Read endpoints that are a list, a detail or an export | 100 of 143 |
| Agent tools that are a list or a detail | 63 of 99 |
| API writes | already generic: one generated `POST /commands/<Name>` per command row |

## Decision
1. **One declaration.** `schema/modules/<m>/kit.yaml` declares registers, projections and commands over the module's LinkML
   classes. The grammar is `docs/build-spec/module-kit.md`.
2. **One data structure.** It compiles to a `KitModule` (`tl_schema.kit.ir`), written with typed command models to `_kit.py` in
   the module's own package and checked in. One file per module, so two modules never conflict in a generated file.
3. **Interpreters, not generated code.** Core reads the `KitModule`: one projector class, one command engine, one set of reads.
   Each surface has one generic implementation over the registry of installed kit modules. A fix reaches every module.
4. **Code only for rules.** `check`, `prepare` and `after` hooks; `custom` for one event or one command that does not fit. A
   custom part keeps every other part declared.
5. **Fixed addresses.** Registers are served by five routes under `/projects/{project}/registers/{slug}`, one CLI group per
   module, and two agent tools. A new module adds no route, no error row, no client method and no screen file.
6. **Shared helpers live in `tl_core.kit.common`.** Modules stop copying them; existing copies are replaced one module at a time.
7. **Existing modules are not rewritten.** Scaffold moves first as the proof, with old and new compared; the technical register
   is built on the kit; others move when they are next changed for another reason.

## What does not change
- The ledger, event schemas, tables, access checks, the workflow engine and `POST /commands` are used as they are.
- **Review gates.** Access words, delegation marks, proposal exclusions, the feed policy list and `SUBJECT_LINKS` stay explicit
  lists a person reads. Feed policy is not derived: 117 event classes declare `feed_policy: none` and the core list names 36,
  so deriving it would change what 81 events do.
- **Confidentiality.** `own_class` uses the existing `ConfidentialSource`. `with_record` still needs its `SUBJECT_LINKS` row.
  Storing the subject on the envelope (ADR-0041 option C) is its own decision with its own spike, and the kit does not wait
  for it. A reference column shows a key or title only when the viewer may read the record it names, and only of a record of the
  same project or a company-wide one.
- A register's own doors open to an agent only when it says `agent_read: true`, and an agent proposes a command only when it
  names a `propose_tool`. `view_word` and `agent_read` close those doors and no others: the generic record routes
  (`GET /records`, history) show any signed-in person or agent a record's key, title and events within the class filter, as
  for every module. Only `hidden` is a confidentiality control.

## Alternatives rejected
- **Generate module source files.** Less machinery at run time, but every fix to the plumbing is again a change in every module.
- **Read the YAML at start.** One step less, but slower start, no typed models for hooks, and errors at run time.
- **Behaviour as LinkML annotations.** Everything in one file, but annotations are flat strings; projections and lists are not.
- **A model-driven "generic record" with no tables.** It loses typed columns, indexes and the per-type schema of ADR-0010.

## Consequences
- The kit is core code: a defect reaches every kit module. The old-against-new comparison on scaffold and the conformance suite
  that every kit module runs are the answer to that.
- The grammar will want to grow. The bar is two modules with the same need (`module-kit.md` section 4).
- `ModuleSpec` gains one optional field, `kit`. The new routes and two agent tools change the published API once.

## Addendum (P2-KIT-K1): export mode and export word
`module-kit.md` section 4 asks two modules with the same need before the grammar grows. The record keys `export` and
`export_word` have one user today, the technical register, and so has the reference filter (`ref`). Accepted because the other way is a hand-written list, route and
screens for that module, and without `export: cli` a controller's bulk export (ADR-0019 d8, register question R19) would pass
under the view word. `export: cli | none` closes the file, not the paged list, and is no confidentiality control.
Kit verbs beside a module's own CLI group and the plurals-only group help change no grammar.
