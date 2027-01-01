# S11 — Fixes of the closing security review (kind: piece, review: full)

Base `p2/register`; branch `p2/register-rt2a-s11`. S8b (package by name) is parked on its own branch: do not build on it.
Do not touch the model or drawing viewers, `tests/confidentiality`, `packages/tl-web/tests/test_web_imports.py`, or any baseline.

## F1 (MD) A step is recorded against the definition the caller saw
Today `RecordStep` pins the attempt only. A reconfigure redefines an untouched step at the same attempt, so an old proposal or an old
page records "12 m3" as "12 t".
- `RecordStep.route_hash: str | None` (optional, 64 hex characters): the hash of the traveler the caller saw. When it is given and is not
  the traveler's, refuse with a new `RouteStateError` text, "the route of this traveler changed; look at it again". Check it where the
  attempt is checked, after the traveler is loaded as the actor. It goes into no event.
- `propose_step_record` stamps it from the traveler it read. The web record form posts both the attempt and the hash the page showed; a
  form without either, or with another value, is refused with the same text and nothing is written. The hash is enough for a kept step
  too: refusing one whose own definition did not move is accepted.
- Scripts and the command line that name neither keep working.

## F2 (MD) Who accepts a proposal always sees what the program says it does
Today the agent's `summary` replaces the program's line, so a proposal for traveler B can read "traveler A".
- One helper in `tl_core/services/proposals.py`: the program's line first, always whole, then the agent's text marked as the agent's
  (`<line> · agent says: <text>`), cut at the end to `MAX_SUMMARY`. An agent text cannot pass as the program's line: what it writes always
  stands after the mark. Without an agent text it is the line alone. If the line alone is longer than the limit, cut a free text inside
  it, never the keys.
- The four tools of route and assign use it, and their lines say what will be done: `propose_traveler` the subject, route, version and, when
  given, inputs, place and activity; `propose_step_record` as today; `propose_traveler_location` the place; `propose_assignment_offer`
  the assignee (a crew by its key), the window, the traveler key with its step keys, and how many lines are work in words.
- Every value in a line is what the agent sent or may read. No name or key it could not read may appear.
- The other tools of `tl-mcp` follow in S12 and stay as they are here.

## F3 (LO) The preview says everything the command changes
Additive fields of `ReconfigurationPreview`: the planned quantities that move (step, before, after, unit) and, for each changed step, which parts
of its definition differ (name, instruction, unit, evidence, inspection, signature, order, credit). Shown by the web page and
`tl traveler preview`. The hash must cover all of it: if a planned quantity can move without another `delta_hash`, fix that.

## F5 (LO) The web guards with the closed actions
`tl_web/reads.py` (`preview_reconfiguration`, `list_reconfiguration_due`, `my_work_today`) and the matching pages guard on `route.view` or
`assign.view`, which agents hold since S7a. Use the closed actions and readers the API routes use.

## Tests
- F1: both doors (proposal filed, reconfigured, accepted; page opened, reconfigured, posted), a kept step, no hash given, the event unchanged.
- F2: each tool with a misleading text; a text that imitates the mark; the length limit; `tl proposal ls` and the web queue show the line.
- F3: a quantity that moves with nothing else; a step that loses its form and photos. F5: an agent on each of the three reads.
- Both databases for F1 and F3. One sentinel and at most 5 mutants on F1 and F2.
- `docs/reference/openapi.json` regenerated (`uv run python -m tl_api.openapi`); the change must be additions only. No baseline refresh.

## Allowed paths
`packages/tl-modules/{route,assign}/**`, `packages/tl-core/src/tl_core/services/proposals.py` with its test, `packages/tl-web/**` (route and
assignment pages, reads, tests), `packages/tl-cli/**` (`tl traveler preview`), `packages/tl-mcp/tests/**`, `docs/reference/openapi.json`,
`docs/runbooks/route-and-assign.md`, `dev/demos/p2_rt2a_*` when a text changed, `docs/reports/P2-RT2A/S11.md` (at most 60 lines).

## Gates
`just check` under `flock /tmp/claude-0/tl-pyright.lock`; `just gate` on route, assign, tl-core proposals tests, tl-mcp, tl-web, tl-cli tests that name
travelers (tl-mcp and tl-api in separate runs); `just gate-pg` on the F1 and F3 tests; `just demo P2-RT2A` on both databases.
