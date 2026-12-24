# P2-QUAL U0a: traveler subjects are declared by modules; `applies_to.subtype`

- Status: todo. kind: piece. review: full, security (in SR1). Implementer: `builder`.
- Depends on: nothing. Base: `p2/qual`. Branch: `p2/qual-u0-route-subjects`. Worktree: `/home/user/wt/qual-u0`.
- Contract: ADR-0051 decisions 1 and 2. Decision 8 is U0b (`U0b-route-acts.md`), built after this piece.
- Approver: the owner, before merge (route package format, module interface). Building does not wait.
- Size: about 180 production lines. Consumer after this: the technical register (`techreg.Item`), no route change.

## Paths are under `packages/`
`tl-core/src/tl_core/modules.py`, `tl-core/src/tl_core/routes/model.py`, `tl-schema/src/tl_schema/packages.py`,
`tl-modules/route/src/tl_mod_route/` (`handlers/create.py`, `errors.py`, new `subjects.py`), and tests.

## Interface: a `ModuleSpec` field, not an entry point
ADR-0051 d1 names a `ModuleSpec` entry, hook refs keep the ADR-0029 prefix rule, and the route module then imports
neither quality nor techreg. In `tl_core/modules.py`:

```python
@dataclass(frozen=True)
class TravelerSubject:
    record_type: str                                   # "<module>.<Class>"
    values: Callable[[Connection, str], Mapping[str, Any]]   # flat names a route's `when` may read
    subtype_field: str | None = None                   # key of `values` matched by applies_to.subtype
    quantity_field: str | None = None                  # key of `values` for a step's planned quantity
    reserved: tuple[str, ...] = ()                     # input names refused; "x." is a prefix
    iwps: Callable[[Connection, str], Sequence[str]] | None = None   # candidate IWP ids, any visibility
```
- `ModuleSpec.traveler_subjects: Sequence[str] = ()`: refs `tl_mod_<name>.x:NAME` to a `TravelerSubject`.
  Check them in `__post_init__` exactly as `package_loaders` (a `str` is refused; `_check_ref`).
- `resolve_traveler_subjects() -> dict[str, TravelerSubject]`, modelled on `resolve_package_loaders`: resolved at
  call time. `ModuleHookError`, fixed text, when a ref does not import, is not a `TravelerSubject`, names a type
  not in that module's `record_types`, names a type twice, names `route.Traveler`, or names a type that has a row
  in `confidentiality.SUBJECT_LINKS`.
- The last refusal is the fail-closed line: a subject that hides through another record needs ADR-0051 d5 to d7.
  U1a lifts it for `quality.Issue` when it builds d5 and d7. `techreg.Item` has no such row.

## Route module
- New `subjects.py`: the built-in entry for `awp.ScopeItem` (move `subject_values`, `_flatten`, `_iwp_of`'s SQL and
  `SUBJECT_FIELDS` there; `quantity_field="qty"`, `reserved=("commodity","qty","uom","psets.")`, no subtype), and
  `subjects()` = built-in plus resolved (a second `awp.ScopeItem` is a `ModuleHookError`).
- `handle_create_traveler`: `load_record(uow, scope, subject_id, tuple(subjects()))`, then the entry of
  `subject.record_type` gives values, reserved names, quantity and IWP candidates. The route keeps the
  `is_hidden` filter over the candidates and takes the first; a module never decides visibility.
- An unregistered type, a traveler and a hidden or absent id all keep `RecordNotFoundError(MSG_UNKNOWN)`.
- Order of the refusals is unchanged; subtype is checked next to commodity.

## Subtype (d2)
- `RouteAppliesTo.subtype: str | None = None`, full match of
  `[a-z][a-z0-9_-]{0,31}(\.[a-z][a-z0-9_-]{0,31})?` (item types have a dot). A model validator refuses
  `commodity` and `subtype` together.
- **`route_hash` must drop `applies_to.subtype` when it is `None`.** It hashes `model_dump` with defaults, so
  without this every stored traveler fails with `MSG_ROUTE_CHANGED`.
- New `MSG_SUBTYPE = "that route does not apply to the subtype of that record"` (`RouteRuleError`): the route names
  a subtype and the entry has no `subtype_field` or the value differs.

## Acceptance
- A test module given through `use_modules()` declares a record type with a subtype field: a traveler is created,
  `when` reads its values, a gate inspection is planned on the traveler, IWP candidates that are hidden are skipped.
- One test for each `ModuleHookError` case above, and for each refusal text.
- Pin unchanged: `tl-core/tests/test_routes.py::test_the_hash_of_the_shipped_route_is_frozen`, the fixture
  `schema/fixtures/packages/co.acme.routes@1.0.0.yaml` and the traveler fixtures (`git diff --stat` shows none).
- A hidden subject and an absent id answer alike, both adapters.
- `uv run python dev/tools/hidden_sql_headroom.py` still prints 1403 (no new source or subject row).

## Gates
`just check` (red on the base at `tl_schema.compat` and `openapi --check`, owner-held: no new finding), then
`just gate packages/tl-modules/route packages/tl-modules/assign packages/tl-core/tests packages/tl-schema/tests
packages/tl-modules/schemareg tests/kit tests/confidentiality/test_rt1_walk.py` and the same paths with
`just gate-pg`, then `just pins`. `tests/kit/test_s3_spec.py::test_the_spec_is_the_modules_field_by_field` moves: add
`"traveler_subjects":[]` to its recorded value in `tests/kit/data/scaffold_script.json`, nothing else.

## Mutants (sentinel plus 4)
`route_hash` keeps the null subtype; subtype check removed; `SUBJECT_LINKS` refusal removed; hidden IWP filter removed.

## Report
`docs/reports/P2-QUAL/U0a.md` (60 lines at most): moved tests by name, headroom line, gate summaries, mutants.
