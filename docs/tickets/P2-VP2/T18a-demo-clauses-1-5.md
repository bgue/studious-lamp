# P2-VP2-T18a — demo script, clauses 1 to 5 (kit, off by default, on and collapsed, bridge, personal off)

Status: staged (r7). Dispatch last: after every other item is merged. T18b follows it (same file).
Tier: haiku
review: full
Labels: demo, tests
Depends on: all other items merged (S1 to S9, T01a to T01d, T06a, T06b, T07 to T07c, T08, T10, T10b, T11, T14, T19 to T21)
Branch: `p2/vp2-t18a-demo-1-5`
Approver: none

## Goal
`dev/demos/P2-VP2.sh` exists with clauses 1 to 5 of the plan's demo (README "Demo"), each ending in a PASS line, once on SQLite and once on Postgres, real server, curl, a cookie jar, `set -euo pipefail`, `DEMO FAILED` on any miss; `just demo P2-VP2` runs it. Clauses 6 to 8 are T18b (they add the Models and the photo drivers).

## Brief references (pasted, abridged; the plan's demo text is the spec: `docs/tickets/P2-VP2/README.md` "Demo", clauses 1 to 5)
1. **Kit.** The six kit artefacts exist (`docs/reference/viewer-contract/`: grammar, `bridge.md`, constraints sheet, schema, samples; `dev/viewer-kit/fake-host.html`); every vector of `fragment-vectors.json` agrees with the parser (counts printed); every sample packet and message validates against the schema; no kit file or repo file names xeokit or web-ifc code.
2. **Off by default.** No viewer origin set: a record page has no rail, no slot element, no bridge script; `GET /web/p/<project>/pane` is empty. A same-site viewer origin is refused (the settings write fails).
3. **On, collapsed, on demand.** Origin set, `viewer.pane.allowed` for the company, `viewer.pane.enabled` for the project: pages show the rail only, no frame and no `/pane` request until opened; `/pane` returns the frame with the exact sandbox `allow-scripts allow-same-origin allow-downloads` and empty `allow`; the CSP `frame-src` is the origin and is byte-equal with the pane on and off.
4. **Bridge.** `just test-js` (node 22, glob in the recipe) passes: print its pass and fail counts and the hostile-case count line (the S2 report names the counts: 49 dropped, 8 accepted flows).
5. **Personal off.** A person turns the pane off on `/web/me/preferences` (CSRF): their pages lose the rail, `/pane` is empty and byte-equal to the flag-off answer, another person is unchanged; a company lock fixes the switch; an agent token cannot set it. A new person has `data-navigation="off"`; turning the second switch on changes only that attribute.
- Setting a value from a script: how `dev/demos/P2-QR.sh` or `P2-X1.sh` sets a setting (a `tl` command or the settings driver `dev/demos/settings_admin.py`); the viewer origin must be a different registrable domain from the server; in dev and test an IP or `localhost` is allowed (`tl_core/viewer/origin.py`, the 53-row table in `packages/tl-core/tests/test_viewer_origin.py`): pick an origin that is allowed and different from the server's, and write which in the script header.

## Context (read these, nothing else)
`dev/demos/P2-VP1.sh` (copy its skeleton: workdir, server in its own process group, `quiet`, sign-in helper, backends loop); `dev/demos/P2-QR.sh` (settings, a second person, an agent token if it has one); `docs/tickets/P2-VP2/README.md` (the Demo section); `docs/reports/P2-VP2/S2.md`; `docs/reports/P2-VP2/S3.md`; `docs/reports/P2-VP2/T08.md`
may explore: `dev/demos/settings_admin.py`

## Allowed paths
- `dev/demos/P2-VP2.sh` (create, about 250 lines); `docs/reports/P2-VP2/T18a.md` (create)
- one small helper under `dev/demos/` only if the script needs Python (name it `p2_vp2_demo.py`; T18b extends it)
Not allowed: any source, test or doc outside these.

## Acceptance
```
bash -n dev/demos/P2-VP2.sh
TL_DEMO_BACKENDS=sqlite just demo P2-VP2
just gate-pg packages/tl-web/tests/test_pane.py   # only if the script touches no Postgres itself
```
Expected: `bash -n` clean; the demo prints `[sqlite] clauses 1-5 passed` and `P2-VP2 demo OK on: sqlite`. The Postgres run is the orchestrator's (the box has one cluster): say in the report that you ran sqlite only. Run the demo once; paste the PASS lines.

## Tests to add
None beyond the script; each clause prints counts, not just "ok".

## Escalation triggers
Stop and write *Blocked* if: the server cannot be given a separate viewer origin in this environment; a clause needs a route or page that is not merged; the demo takes over 4 minutes.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: the plan's demo has 8 clauses and about 330 lines in the P2-VP1 shape; split by the section 6 check into T18a (clauses 1 to 5, no Python driver needed except settings) and T18b (clauses 6 to 8 and the late-delivery driver).
