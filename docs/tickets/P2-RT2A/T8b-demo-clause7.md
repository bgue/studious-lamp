# T8b demo clause 7: preview, reconfigure with the hash, stale hash, location

kind: ticket | tier: haiku | review: full | Status: ready (base: the W6b branch, which holds the whole round) | Branch `p2/register-rt2a-t8b`
Size about 170 lines of driver, 20 of shell

## Goal
`dev/demos/P2-RT2A.sh` runs clause 7 on SQLite and Postgres.

## Clause (driver `dev/demos/p2_rt2a_demo_c.py reconfigure`, every act through the API or web form as a user would)
1. `lhartmann` creates a concrete scope item and its IWP link, then a traveler on `co.acme.routes@1.0.0` v1 (as the RT-1 driver).
2. Publish 1.1.0 (`ipetrov` drafts, analyses, submits; `mokafor` approves, publishes, `AdoptSchemaPackage` for P200; if refused,
   adopt with the impact digest, as `p2_register_world.publish_and_adopt` does).
3. GET the web preview as `mokafor`: added `slump`, changed `rebar`; keep its hidden `delta_hash`.
4. `lhartmann` offers `rebar` to `user:odoyle`, window `TODAY` to `TODAY + 1` (`p2_rt1_world.TODAY`, the site day; never
   `date.today()`).
5. POST the kept hash: refused, `the traveler changed; preview again`, ledger event count unchanged.
6. `lhartmann` POSTs a fresh hash: refused (no word). `mokafor` previews again (`rebar` kept, why assignment) and applies: the
   traveler shows version 2 and the `slump` step.
7. Set the location on the web; the page shows it.
Last line `RESULT <one sentence>`. The clause may run once on a ledger.

## Interfaces
`World`, `check`, `ok`, `run_clause`, `PROJECT`, `SCOPE`, `TODAY`: import as `p2_rt2a_demo_b.py` does (copy nothing).
In the `.sh`: `CLAUSES` accepts 7 (`1..7` default), a `want 7` block like clause 6's, header comment lines for clause 7.

## Context
`dev/demos/P2-RT2A.sh`, `p2_rt2a_demo_b.py` (imports, `offer`/`act` helpers), `p2_register_world.py` (publish_and_adopt),
`p2_rt1_demo.py` (`create`).
## Allowed paths
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo_c.py` (create), report.
## Acceptance
`just demo P2-RT2A` passes all seven clauses on both backends; `CLAUSES=7 just demo P2-RT2A` passes alone; `just check`.
## Stop
A clause needs a database write or a new route.
