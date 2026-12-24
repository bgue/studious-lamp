# PV1 the payload check covers module events   kind: piece   review: full   base: p2/qual   branch: p2/tools-pv1

The test session checks each appended payload against its generated class (`tl_adapters/_payload_check.py`, mode `collect`) and writes `.gate/payload-violations.txt`. Only core events have a class in `tl_schema.generated.models`,
so every module event (`Inspection.Planned`, `PunchItem.Raised`, `Traveler.Created` ...) is reported "no payload class" and checked for nothing. That is how `Inspection.Planned` lost its required `record_id` (P2-QUAL t1).

## Do
1. When there is no class, check the payload against the event's own generated schema: `tl_schema/generated/catalog/schemas/<Event>.v<n>.json`, the part `properties.data.properties.detail` (`$defs`, when the part refers to
   them, resolved from the same file; no network). Compiled once for each event type and version. `NO_CLASS` stays for a type the catalog does not know. Core events keep their class. Production is unchanged: the mode is `off` there,
   and `off` still costs nothing (no import of the schema files).
2. Reasons stay short words, never a value of the payload: the failed JSON Schema keyword and the key (`record_id`, `required`).
3. Run the module and service suites once in `collect` and list what it finds in the report, by event and key, with the writer (`file:line`) and one of: the payload is wrong, the schema is wrong, a test fixture is raw. Fix nothing in
   a module or a schema in this piece. If the hand-written catalog text and the payload differ only in something the merged docs settle, say which side.
4. A ratchet test: the violations known at the end stand in one list in the test tree (event, key, reason; with the reason it is there), and a violation outside it fails the session's test, on the suites that ran. Choose the place where
   the merged `.gate/payload-violations.txt` is complete enough to judge, and say in the report what it cannot see (a part run alone). If no such place exists without a new CI step, write the list and a `just` recipe that compares, and stop there.

## Rules
Allowed paths: `packages/tl-adapters/src/tl_adapters/_payload_check.py`, its tests, `conftest.py` (the payload part only), one list file and its test under `tests/tools/`, the `justfile` recipe if 4 needs it, the report. No schema, module, baseline or
pin file. Test time: the suites may not get slower by more than 3 per cent (measure `packages/tl-modules/quality` and one tl-core part before and after).
Gate: `just check`, `just pins`; `just gate` tl-adapters, quality, route, techreg (own run), tests/services, tests/tools (never `-n 2`), dev/tests if a file under dev/ changes. Mutants: sentinel plus 2 (fallback never called; `required` ignored).
Report `docs/reports/P2-TOOLS/PV1.md`, <= 60 lines, findings table first.
