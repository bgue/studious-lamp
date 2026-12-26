# P2-HSQL N1: a company type cannot take a module's namespace   kind: ticket   review: full

**Why.** Review of T, F2: `extypes/names.py` `RESERVED_NAMESPACES` holds only `awp`, `materials` and `scaffold` of the module names. A company type package `permits/Permit/1.0.0` could be registered beside
the module's own `permits.Permit`; with the module absent the type would then count as a registered extension type.

## Build
1. Add every module's namespace (first segment of its record types) to `RESERVED_NAMESPACES`, as a literal list: `names.py` must not load modules.
2. Test in `tests/extypes/`: the first segment of every record type of `load_modules()` is in the set (names the missing one), so a new module cannot forget it. The module guide says so in one line.
3. A name reserved now may already be registered in a ledger. Replay and reading must not fail: only a **new** registration is refused. Test: a ledger with an older registration of such a name
   rebuilds and lists it. If `parse_layout` or `parse_type_ref` is used on the read path, stop and report under "Blocked".
## Allowed paths
`packages/tl-core/src/tl_core/extypes/names.py`, `tests/extypes/**`, the module guide's one line, `docs/reports/P2-HSQL/N1.md`.
## Gates
`just check`; `just gate tests/extypes`; `just gate-pg tests/extypes`.
