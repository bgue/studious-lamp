# P2-KIT-S1 — the compiler: `kit.yaml` to `_kit.py`

kind: piece | labels: core, schema | review: full | wave 1 | branch `p2/kit-s1-compiler`

## Goal
`just gen` reads every `schema/modules/<m>/kit.yaml` with the module's LinkML classes and workflows and writes
`packages/tl-modules/<m>/src/tl_mod_<m>/_kit.py`; `just check` fails when one is stale. A wrong spec is refused with every
problem at once, each on one line that names the key.

## Context
`docs/build-spec/module-kit.md` (sections 2 and 3 are your specification; C1 to C8 are the rule ids your tests cite),
`tl_schema/kit/ir.py`, `schema/modules/scaffold/{kit,events,scaffold}.yaml`, `schema/fixtures/workflows/scaffold-scaffold.yaml`,
`tl_mod_scaffold/_kit.py` (the expected output), `tl_schema/generate.py`, `tl_schema/modules.py`,
`tl_schema/generators/ddl.py` (how a class becomes a table and `tl:table` is read), `generators/catalog.py` (`tl:event_type`).

## Allowed paths
`packages/tl-schema/src/tl_schema/kit/{load,compile,render,generate}.py` (create), `packages/tl-schema/src/tl_schema/generate.py`
(only: `main` also runs the kit outputs), `packages/tl-schema/tests/test_kit_*.py` (create), `tests/kit/test_s1_*.py`,
`docs/build-spec/module-kit.md` (only a rule you found ambiguous: write the reading you built), `docs/reports/P2-KIT/S1.md`.

## Interfaces
```python
# load.py
class KitSpecError(ValueError): problems: list[str]          # "kit.yaml: commands.ErectScaffold.move: no transition 'erct'"
def load_module(root: ModuleRoot, workflows: Path) -> ModuleSource  # yours: the parsed YAML, the induced LinkML classes, workflows
# compile.py
def compile_kit(source: ModuleSource) -> KitModule            # raises KitSpecError with every problem
# render.py
def render(kit: KitModule) -> str                             # the file text after `ruff format`
# generate.py
def outputs(repo_root: Path) -> dict[Path, str]
def problems(repo_root: Path) -> list[str]                    # same words as tl_schema.generate.problems
```

## Rules
1. **Byte equality.** The scaffold output equals the committed `_kit.py`. If you believe the expected file is wrong, stop
   and say where; do not edit it.
2. Load YAML with a loader that refuses duplicate keys. Validate the shape first, then names, then the C rules; collect, do not stop.
3. Fields come from the induced slots of the LinkML class (`is_a` included). Build one `SchemaView` per module and release it
   (`release_schema_views`).
4. The renderer writes imports for what it uses only. Docstrings keep the line breaks of `doc`, indented as the class body.
   An input kind maps to a type: `line` `Line`, `text` `str`, `record` `RecordId`, `datetime` `AwareTime`, `date` `str` with the
   date pattern, `choice` `Literal[...]`, `decimal` `str` with `^-?[0-9]{1,12}(\.[0-9]{1,6})?$`, `json` `dict[str, Any]`,
   `int`, `bool`; optional ones are `| None = None`. See the expected file for the `Field(...)` forms.
5. `ruff format` runs as a subprocess with the repository's settings and `--stdin-filename` set to the target path. The import
   of `tl_schema.kit` must not need ruff or LinkML: only `compile` and `render` do.
6. `tl_schema.generate --out` or `--schema-dir` given (the tests' use): do not touch module packages.

## Tests
- `test_kit_compile.py`: scaffold is byte-equal; running twice changes nothing; `--check` reports missing, differs; a stale
  `_kit.py` whose `kit.yaml` is gone is reported.
- One failing spec per rule C1 to C8 and per grammar table (unknown key, missing required key), at least 25 cases as a table of
  (edit to scaffold's spec, expected line); two errors in one file give two lines and no file.
- `test_kit_render.py`: a second, hand-written `KitModule` that uses every field of every IR class renders, imports, and its
  `KIT` equals the input (round trip). Include `insert_rows`, `change`, `custom`, `own_class`, `eligible` with a `propose_tool`.
- `custom` with `tables`, `with_record` with `root`. Mutants: the `unused` check, the required-column check, the duplicate-slug check.

## Gate
`just check`; `just gate packages/tl-schema/tests tests/kit dev/tests`.
