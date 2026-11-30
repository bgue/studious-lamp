# P2-TOOLS-CF1 · a confidentiality filter SQLite 3.54 accepts
kind: piece · review: full + security · branch `p2/tools-cf1-filter` · base `p2/tools`. Process:
`docs/build-spec/process-v3.md` section 2. Found by T2c (`docs/reports/P2-TOOLS/T2c.md` item 2).

## Problem
`confidentiality._chain_sql` (`packages/tl-core/src/tl_core/confidentiality.py:240-274`) emits
`WITH _cf_chain AS (SELECT ... COALESCE(_cf_q10.for_record_id, _cf_q11...) ... ~30 LEFT JOINs)` and callers embed it inside
subqueries (`t.id NOT IN (WITH _cf_chain AS ...)`). SQLite 3.54.1 (CPython 3.12.16) refuses it with
`OperationalError: VIEWs and/or subqueries nested too deep`; 3.53.1 accepts it. Any deployment whose Python ships SQLite
3.54 fails every confidential list route (tl-web lists, tl-api 500s, tl-cli reports, tl-mcp, tl-tui, lake). The repo is
pinned to 3.12.13 (`.python-version`, CI `UV_PYTHON`) as a stopgap only.

## Goal
The filter returns exactly the same rows on both adapters and on SQLite 3.53 and 3.54, with nesting low enough for 3.54 —
measure the depth limit and keep a margin. No change to what any viewer sees (hidden still looks like missing), to
`hidden_sql`/`filter_events`/`hidden_row_ids` signatures, or to the speed budget (`just perf-ux`, the 1 s budget gate).

## Build
1. Reproduce: a test env on 3.12.16 (uv `--python 3.12.16` in its own venv) running `tl-web test_web_TW1` and
   `tl-api test_api_insp` fails today; keep that as the proof command.
2. Flatten: options in order of preference — (a) hoist `_cf_chain` to one top-level CTE per statement instead of a
   `WITH` inside a subquery; (b) replace the chain of LEFT JOINs by a UNION ALL of per-class/per-hop parts; (c) a
   per-connection temp table filled once per read. Pick the simplest that passes 3.54 with margin; say why.
3. Postgres: same SQL shape must stay valid and use indexes (EXPLAIN on the list reads before/after; report).
4. A CI/local check that runs the confidentiality walks and the two proof tests under SQLite 3.54 (a second interpreter
   job or a test that loads the newer SQLite if available); then the pin may be lifted in a later step (owner decides).

## Tests and gate
The five-reader walks (`tests/confidentiality/**`, package walk files) green on sqlite 3.53, sqlite 3.54 and postgres;
the proof tests green on 3.54; byte-equal results before/after on the demo world for every list read the walks cover.
`just gate tests/confidentiality packages/tl-core/tests packages/tl-api/tests packages/tl-web/tests`, `gate-pg
tests/confidentiality`, `just perf-ux` (no regression beyond 10%), `just check`. Mutation: sentinel plus 3 targeted
(drop one hop, drop the draft part, invert the class check). Report `docs/reports/P2-TOOLS/CF1.md` ≤20 lines. Prefix
`P2-TOOLS-CF1:`.
