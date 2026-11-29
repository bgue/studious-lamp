# V3-CE report

- Change: `schema/modules/quality/events.yaml:441` Inspection.Verified example `verified_on` "2026-12-07T09:00:00Z" -> "2026-12-07" (slot is `range: date`).
- `just gen` touched only derived files from that example: `generated/catalog/asyncapi.json`, `generated/catalog/samples/Inspection.Verified.v1.json`, `generated/docs/event-catalog.md` (1 line each in the asyncapi/catalog, 2 in the sample JSON). No unrelated changes.
- Other copies of the old string: none in schema or packages beyond those three generated files. `docs/reports/P2-FORMS/T14.md:28` (hand-written historical report) still quotes the old value; left unedited.
- Gate: `uv run pytest -q -p no:cacheprovider --basetemp /tmp/pt-gate-ce packages/tl-schema/tests/test_catalog.py` -> 10 passed.
- `just check`: ruff, format, pyright (0 errors), gen --check (1097 files up to date), compat (additive), openapi check/compat, licences ok; exit 0.
