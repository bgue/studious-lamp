# P2-KIT-S11 — what a module author runs: conformance suite and `tl new module --kit`

kind: piece | labels: tests, cli | review: full | wave 3 (needs S1, S8) | branch `p2/kit-s11-author`

## Goal
`tl new module NAME --kit` writes a working module of one record and three commands (create, one move, one close). Its test file
is five lines: it calls `tl_testkit.kit.conformance`, which proves for any `KitModule` what each module now proves by hand
(scaffold: 1,861 test lines). This piece owns exit criterion E4.

## Context
`tl_cli/new.py`, `tl_cli/scaffold/{module,record_type}.py` and templates, `packages/tl-cli/tests/test_new_module_spec.py`,
`tl_testkit` layout, `tests/services/test_module_conformance.py`, `docs/build-spec/module-kit.md`, `tests/tools/*.toml`,
`schema/settings/access-words.yaml` and `tests/**/test_access_words.py`.

## Allowed paths
`packages/tl-testkit/src/tl_testkit/kit/` (create), `packages/tl-cli/src/tl_cli/{new.py,scaffold/**}`,
`packages/tl-cli/tests/test_new_kit_module*.py`, `packages/tl-modules/scaffold/tests/test_conformance.py` (create),
`docs/build-spec/module-kit.md` (section 1 and a "make a module" walk-through), `docs/reports/P2-KIT/S11.md`.

## Interfaces
```python
# tl_testkit.kit.conformance
@dataclass(frozen=True)
class KitCase:                       # what only the author knows
    spec: Callable[[], ModuleSpec]
    make: Callable[[KitWorld], str]                       # a record in its first state: its id
    answers: Mapping[str, Mapping[str, Any]]              # valid inputs per command
    paths: Mapping[str, tuple[str, ...]]                  # state -> commands that reach it from ``make``
def kit_tests(case: KitCase) -> type                      # a class of tests for the module's test file
def review_lines(kit: KitModule) -> list[str]             # the exact lines the review lists still need, by file
```

## What the suite proves
Every command: works from each state it takes; is refused in every other; stale version; hidden, missing, wrong type and other
project alike; word missing. Every event: rows after live apply equal rows after a rebuild; each declared event reached or
named as unreached. Every register: list, filters, detail, export; hidden left out of rows, totals, pickers and children.
Every screen function of `kit_ui` renders each state. Offers agree with refusals: an offered command is never refused for state
or word. Every review list has the module's lines, or the test fails with `review_lines`.

## Tests
The scaffold module through the suite; a generated module (in a temporary tree, compiled, imported, `use_modules`) through the
suite and through one call on each surface; a deliberately broken module per rule above fails with a message that names the rule.
The template passes `ruff`, `pyright` and the compiler.

## Gate
`just check`; `just gate packages/tl-cli/tests packages/tl-modules/scaffold/tests tests/kit`; `just gate tests/services tests/tools`.
