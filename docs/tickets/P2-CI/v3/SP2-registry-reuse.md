# SP2 One projector registry per process   kind: piece   review: full   base: p2/register

## Measured
`default_registry()` runs on every `open_uow` (6 to 18 ms; about 20% of a SQLite test under the profiler). Reusing it made
`test_set_class.py` 27.6 s to 23.2 s. The same cost is paid by the command line and any server path that opens a unit of work.

## Build
1. `tl_core/projection/defaults.py`: `default_registry()` keeps returning a FRESH `InMemoryRegistry` object (callers may register
   more), filled from projector instances built once per tuple of loaded modules. Key: the `ModuleSpec` objects themselves, held
   (never `id()` alone: a freed id is reused). `use_modules(...)` in tests must get its own set; keep at most a few sets.
2. Proof that sharing is safe: check all projectors (85 files) for state written after `__init__`. Statement caches that depend
   only on the class or table are fine; anything that depends on an event, a connection, a ledger or a dialect is not: make it
   local. List each one looked at in the report, by group. Two threads may use one instance at once (the API server).
3. `InMemoryRegistry.for_event` scans all projectors for each event: if a dictionary by event type is measurably faster, add it
   behind the same order rule (`handles_all` merged in registration order). Otherwise leave it.

## Tests
Same projectors, same order as a fresh build; registering in one returned registry does not show in the next; `use_modules` inside
and after the block; a ledger written then rebuilt through shared instances equals one built with fresh instances, both adapters;
two threads on two databases; a lint test that fails when a projector method other than `__init__` assigns to `self`, with the
allowed caches listed by name and reason.

## Limits
No behaviour, event or schema change. Mutants: sentinel plus 4. Gate: `just check`; `just gate packages/tl-core/tests
packages/tl-adapters/tests tests/kit packages/tl-modules/techreg/tests`; `just gate-pg packages/tl-adapters/tests
packages/tl-modules/techreg/tests`. Before and after times for one SQLite directory, measured one after the other.
