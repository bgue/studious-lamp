# T8a route package 1.1.0: `concrete-pour` version 2

kind: piece | tier: builder | review: full | labels: schema | Approver: owner (G5) | Branch `p2/register-rt2a-t8a`
Size about 110 lines of YAML plus 60 of test. May run beside S6b, S7, W6. Record no approval.

## Goal
`schema/fixtures/packages/co.acme.routes@1.1.0.yaml`: a second edition a traveler can be reconfigured to.

## Content
Copy of 1.0.0 (same `package`, `kind`; `version: 1.1.0`; header comment says what changed). It carries **both** routes entries:
`concrete-pour` version 1 byte-equal in content, and version 2 = version 1 with:
- `rebar` `credit.weight` 20 -> 15;
- new step after `cure`: `{key: slump, name: Slump test, instruction: "Test the slump of the delivered concrete and record the
  result.", after: [client-hold], credit: {weight: 5}}` (no `when`, no evidence, so the demo needs no property or form).
Weights of version 2 sum to what version 1 sums to.

## Test (`packages/tl-schema/tests/test_route_fixture_v2.py`)
| Rule | Fails if |
|---|---|
| loads and lints clean (as `test_route_format.py::test_the_shipped_package_loads_and_lints_clean`) | lint |
| v1 of 1.1.0 equals the v1 of 1.0.0 (`route_hash` equal) | old travelers' hash moves |
| v2 adds only `slump`, changes only `rebar`'s weight; weights sum unchanged | drift |
| classify 1.0.0 -> 1.1.0 and print the class in the report | adoption may need the impact digest |

## Allowed paths
The new YAML, the new test, `docs/reports/P2-RT2A/T8a.md`. Not: 1.0.0, the demo schema directory (no scope adopts it unasked),
the schema loader. Stop if the package format refuses two versions of one route id.
