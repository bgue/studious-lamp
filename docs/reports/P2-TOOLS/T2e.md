# P2-TOOLS-T2e report: chunked snapshots, playwright in CI
1. gate.sh passes `--snapshot-warn-unused` (syrupy's flag) to chunked parts only (part_chunk set); the `paths` run and unchunked parts still fail on unused snapshots.
2. CI suite job: shards whose parts include tl-web get setup-node 22.12.0, an actions/cache of ~/.cache/ms-playwright + node-tools keyed on PLAYWRIGHT_VERSION (1.63.0, pinned), `npm install playwright`, `playwright install --with-deps chromium`, NODE_PATH exported (the tests read it). No skip convention exists for the screenshot tests (only test_web_forms_dom skips), so they now run.
3. Tests: dev/tests/test_gate_parts.py (chunk has the flag, unchunked part and paths run do not; mutant removing the flag killed), dev/tests/test_ci_shards.py (pinned, cached, before the gate step, a tl-web shard exists): 38 passed.
4. `just check`: exit 0. NOT RUN ON GITHUB; the install steps are unverified until a run.
