# P2-REGISTER-S2b: the pack's `item_types` (status: blocked on one rule, the rest built)

## Deviations first
1. The spec's test "a required property cannot be removed by `SetPsetValues`" is NOT committed: it can be removed (see
   Blocked).
2. The section is the flat key `techreg.item_types`, as `permits.kinds` is. Design 3.5 draws it nested
   (`techreg:` then `item_types:`); that form is refused as an unknown key. T02 writes the flat key.
3. One file beyond the spec's two test files: `techreg/tests/pack_data.py` (the test pack). `testing.py`, `analysis.py`
   and generated output are unchanged.

## The section as frozen (A-REG-6, owner review pending)
Company packages only. At most 50 entries, unknown keys refused.
| Key | Shape | Needed |
|---|---|---|
| `key` | `<discipline>.<type>`, lower case, at most 65 characters | yes |
| `label` | clean text, at most 60 | yes |
| `parents` | list of `key`, at most 10; empty means top item | no |
| `numbering` | `{rule, field?, pattern?, local?}`; `rule`, `field`: `external`, `composed`, `allocated`; `pattern`, `local`: lower case code | `rule` |
| `required_psets` | list of property set names of this package, at most 20 | no |
| `credit` | `{unit, from?}`; `unit` at most 16; `from`: `psets.<pset>.<property>` of this package | `unit` |
| `route` | a route `id` of this package | no |
| `model_map` | `{property: <text, at most 120>}` | no |
| `tag_family` | lower case code | no |

Refusals (fixed texts, path names the entry by its place): T001 duplicate key, T002 unknown parent, T003 unknown
numbering rule, T004 required set, T005 credit source, T006 route. Lint runs them at Submit; `types_loader` again at
Publish. `pattern` is not checked against the numbering patterns, `local` not against anything (the import reads them).

## Done
- `rules.py`: `AdoptedPackRules` is the default; it reads the pack `name@version` among the documents the scope has
  adopted (`registry().adopted`, as `permits.kinds` does). `use_rules` still replaces it in tests.
- `module.py`: `package_loaders` passed through `module_spec`.

## Blocked
A required property can be cleared, and a create can also leave it out.
- Probe (both `required: true` on `size_in` and `enforcement: required`): after a weld is created from an adopted pack,
  `handle_set_pset_values(... pset="pack_weld", layer="standard", values={"size_in": None})` succeeds; expected
  `PsetValidationError`. Run on sqlite, result `DID NOT RAISE`.
- Why: `required` is not in `services/psets.BLOCKING_KEYWORDS`. A module pset guard cannot close it: the guards are
  keyed by set names fixed in the module (a pack's names are not), and an all-`None` write skips them.
- Also: the create check asks for the required SET by name, not for its required properties.
- Smallest change proposed (`tl_core`): `ModuleSpec.keeps_required: frozenset[str]` (record types); in
  `_set_pset_values`, for such a type, refuse a `None` for a property whose `required_in_states` holds `*` or the
  record's state; `techreg` names `techreg.Item`. Core change, so it needs a ruling.

## Open
`classify.py` does not look at this section (nor at `permits.kinds`): a later pack version that drops an item type is
not classed as breaking and may auto-adopt.

## Pins moved
None. `just pins`: `246 passed`, PASS; manifest unchanged; hidden-SQL headroom 1,403 (WARN under 2,500, as S1b).

## Gates and mutants, at `c40951b5c`
- `just gen`: no change. `just check`: ruff, format, pyright, codegen, pin manifest pass; stops at `tl_schema.compat`
  (`Permit.Requested`, owner-held). By hand: `openapi --check` red (owner-held), `openapi --compat` and licences pass.
- `just gate` on `techreg/tests`, `tl-schema/tests`, `schemareg/tests`, `tests/services/test_modules.py`,
  `test_module_hooks.py`, `tl-api/tests/test_module_hooks_api.py`, `tests/confidentiality/test_techreg_rows.py`:
  `1 failed, 1379 passed`; the one is `test_compat.py::test_committed_baseline_matches_generated_schemas` (owner-held).
- `just gate-pg packages/tl-modules/techreg/tests`: `182 passed`, PASS.
- Mutants on `test_publish_section.py` and `test_create_reads_pack.py` (28 tests, sqlite): sentinel (reader knows
  nothing) killed; 5/5 killed: unknown parent, route id, reader ignoring adoption, required set at create, duplicate key.
