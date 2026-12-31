# S8 the adoption break, in two pieces (ADR-0070 d6; replaces the list in README "S8")

kind: piece | tier: builder | review: full. S8a then S8b. Both after S7b; S8a after T8b. Record no approval.

## What breaks
`POST` of `CreateTraveler` today takes `route_package: "name@version"` (openapi `CreateTravelerBody.route_package`, string, max 80).
After S8b it takes the name; `name@version` is refused, and a scope item in a project that has not adopted the package is refused.
The schema of the body does not change, so `openapi.json` may stay byte-equal and the compat gate stays green: the break is
behaviour. Gate G6 (owner) covers it all the same. `CreateTravelers`, `RaiseIssue`, `GenerateItrs` send no version and keep working.
Stored events and travelers keep `name@version`.

## S8a adopt first (additive, merges without the owner), about 90 lines, stop at 150
- `route_source.adopted_package(scope, name) -> "name@version"` (`MSG_ROUTE_NOT_IN_FORCE` when not adopted); `reconfigure._target_package`
  stays as it is (falls back to the pinned one, Q24).
- Seed and demos adopt `co.acme.routes` for P200 before they create a traveler: `dev/seed/demo_project/route.py:198` (nothing adopts
  today), `dev/demos/p2_rt1_demo.py:169`. Test worlds (`assign/testing.py:207`) adopt too.
- No command, API or openapi change. Every sender below keeps `name@version` and keeps working.
Not an option: accepting both forms for a while. ADR-0034 forbids a second readable shape before first deployment.

## S8b the flip, about 80 production lines plus callers (about 200), stop at 350; parked until G6
`CreateTraveler.route_package` = name (`commands.py:60`); `handlers/create.py:192-197,275` resolve once through `adopted_package`,
for scope items too; the event keeps `name@version`. Senders to change (file:line at `affb3a434`):
| Group | Senders |
|---|---|
| modules | completions `handlers/create.py:130`, `members.py:161`; quality `handlers/issue.py:278`; techreg `handlers/travelers.py:173` |
| seed, demos | `dev/seed/demo_project/route.py:198`; `dev/demos/p2_rt1_demo.py:169`; `p2_register_demo.py:266,538`; `p2_register_demo_c.py:275,403` (the second a raw body); `p2_rt2a_demo_c.py` (T8b) |
| agents | `tl_mcp/route_tools.py` `propose_traveler` (S7b): parameter description |
| tests | `assign/testing.py:207`; route `test_create_traveler.py:208-314`, `test_reinspection.py:100`, `test_traveler_subjects.py:347,360`, `test_reconfigure.py` (worlds); techreg `test_travelers.py:87,413`, `test_void_refusal.py:174`, `test_sections.py:196`; quality `test_issue_commands.py:269`, `test_issue_signs.py:296`; completions `test_create_system.py:204`, `test_generate_itrs.py:146`; web `test_web_step_confirm_register.py:159`; `tests/confidentiality/test_rt1_walk.py:419,771`, `test_issue_depth.py:161`, `test_techreg_sections.py:106` (owner edits) |
Stays: `dev/accept/P2-RT1/S2.py:179` and `test_projector.py:103` (event payloads).
The list is a grep, not proof: re-run `git grep -n route_package` and `git grep -n CreateTraveler` on the base first.

## Rules (route `tests/test_adoption.py`)
| Rule | Fails if |
|---|---|
| name creates on the adopted version; event holds `name@version` | unresolved |
| `name@version` refused with a fixed text | old form kept |
| unadopted package refused for a scope item and a module subject | scope item skips |
| running travelers of an older or unadopted version still record, confirm, reconfigure | pin lost |
Mutants (sentinel plus 3): scope item skips the check; `@` form accepted; event stores the bare name.

## Allowed paths
S8a: `route_source.py`, the seed and demo files of its bullet, `assign/testing.py`, report. S8b: the table, route `commands.py`,
`handlers/create.py`, `errors.py`, `test_adoption.py`, report. Not: `handlers/confirm.py`, viewers, `openapi.baseline.json`.
