# P2-REGISTER-S2b: the pack's `item_types` (status: done, review fixes in; A-REG-6 pending)

## Deviations first
1. The section is the flat key `techreg.item_types`, as `permits.kinds` is. Design 3.5 draws it nested; that form is
   refused as an unknown key.
2. One file beyond the spec's test files: `techreg/tests/pack_data.py`. Added by the review ruling: `classify.py`,
   `tl-schema/tests/test_classify.py`, `docs/build-spec/DEFERRED.md`.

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
numbering rule, T004 required set, T005 credit source, T006 route,
T007 required set not applying to `techreg.Item`. Lint runs them at Submit; `types_loader` again at
Publish. `pattern` is not checked against the numbering patterns, `local` not against anything (the import reads them).

## Done
- `rules.py`: `AdoptedPackRules` is the default; it reads `name@version` among the documents the scope has adopted.
  `module.py` passes `package_loaders` through `module_spec`.
- Required values (D22, no core change): a missing or cleared required VALUE is accepted, shown as `nonconformant` and
  kept in history; create asks for the required SETS by name. A create without `size_in` succeeds with `credit_qty`
  NULL. S4 will refuse a traveler on such an item.
- `classify.py` (`_keyed_section`, reusable): type dropped = `deprecation`; `parents`, `numbering`, `required_psets`,
  `credit`, `route` changed = `constraining` (neither auto-adopts); type added, `label`, `model_map`, `tag_family` =
  additive. A new field of the model counts as binding until listed as free.
- Required sets must be sets of this package (T004): a set of a `depends` package is refused, though the design does
  not ask for that. A `credit.from` set is not checked for `applies_to`.

## For T02
The piping pack goes through the registry (publish, then adopt). It is never put under `schema/fixtures`, where every
project would adopt it.

## Blocked
Nothing.

## Open
Deferred (`DEFERRED.md`): `permits.kinds` is not classified (F2); duplicate YAML keys (F5); unknown key echoed (F6).

## Pins moved
None. `just pins`: `246 passed`, PASS; manifest unchanged; hidden-SQL headroom 1,403 (WARN under 2,500, as S1b).

## Gates and mutants, at `0c3d049e4`
- `just check`: stops at `tl_schema.compat` (`Permit.Requested`, owner-held); the steps before pass, codegen unchanged.
  By hand: `openapi --check` red (owner-held), `openapi --compat` and licences pass.
- `just gate` on `techreg/tests`, `tl-schema/tests`, `schemareg/tests`, `tests/services/test_modules.py`,
  `test_module_hooks.py`, `test_module_hooks_api.py`, `tests/confidentiality/test_techreg_rows.py`:
  `1 failed, 1398 passed`; the one is `test_compat` (owner-held). No `tests/services` file names classify or auto-adopt.
- `just gate-pg packages/tl-modules/techreg/tests`: `196 passed`, PASS.
- Mutants (sqlite): sentinel (reader knows nothing) killed; 5/5 killed at `c40951b5c`: unknown parent, route id, reader
  ignoring adoption, required set at create, duplicate key. 2/2 killed at `0c3d049e4`: dropped type additive, the
  `field` check back to `or`.
